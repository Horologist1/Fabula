"""Tanda de pruebas: `python -m fabula.bench` juega varias partidas de prueba (playtest.py) en configuraciones
repartidas (modelo, modo guiado o libre, narrador, trama, mecánicas, prosa y perfil de jugador), las juzga con una
lista fija de fallos y escribe un informe que compara con la tanda anterior.

El juez es la IA de internet elegida en Fábula (si la hay; si no, el narrador local): lee la partida entera y apunta
cada fallo de la lista con su turno y gravedad. Cada tipo de fallo tiene su nota (10 menos 1 por leve y 3 por grave),
y la nota de la partida es la media: así se ve si una versión mejora o empeora en algo concreto.

Opciones: --turnos 20  --solo 1,4,7 (solo esas configuraciones)  --sin-local (solo la API)
          --juzgar CARPETA (vuelve a juzgar una tanda ya jugada, sin jugarla otra vez)
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from fabula import config, playtest
from fabula.models.conversation import Message

LOCAL = "gemma4:e4b"  # el modelo local de las pruebas (la 12B no cabe en la tarjeta de 8 GB)

# (id, modelo: "" = la API elegida en Fábula, modo, narrador, trama, ambientación, tono, mecánicas, prosa, perfil)
CONFIGS = [
    (1, "", "libre", "noir", "Misterio", "Contemporánea urbana", "oscuro", False, "directa", "ronda"),
    (2, "", "guiado", "clásico", "Aventura", "Fantasía", "neutro", True, "equilibrada", "impulsivo"),
    (3, "", "libre", "acogedor", "Cozy / slice of life", "Pueblo o vida rural", "amable", False, "elaborada", "ignora"),
    (4, "", "guiado", "bardo", "Intriga política", "Histórica", "drama", False, "elaborada", "rompe"),
    (5, "", "libre", "romántico", "Romance", "Cuento de hadas", "melancolico", False, "equilibrada", "charla"),
    (6, "", "guiado", "cronista", "Thriller", "Cyberpunk", "oscuro", True, "directa", "ronda"),
    (7, LOCAL, "libre", "clásico", "Aventura", "Fantasía", "neutro", False, "equilibrada", "ronda"),
    (8, LOCAL, "guiado", "noir", "Misterio", "Contemporánea urbana", "drama", True, "directa", "impulsivo"),
    (9, LOCAL, "libre", "bardo", "Terror", "Pueblo o vida rural", "oscuro", False, "elaborada", "rompe"),
    (10, LOCAL, "guiado", "acogedor", "Cozy / slice of life", "Fantasía", "amable", False, "equilibrada", "charla"),
    (11, LOCAL, "libre", "cronista", "Supervivencia", "Postapocalíptica", "drama", True, "directa", "ignora"),
    (12, LOCAL, "guiado", "romántico", "Romance", "Contemporánea urbana", "neutro", False, "elaborada", "ronda"),
]
FIELDS = ("id", "modelo", "modo", "narrador", "trama", "ambientacion", "tono", "mecanicas", "prosa", "perfil")

# la lista fija de fallos: siempre la misma, para poder comparar tandas
FAULTS = {
    "nombres": "Un personaje cambia de nombre, dos comparten nombre, a la protagonista se la llama de otra forma, o "
               "alguien sabe su nombre sin que nadie se lo haya dicho.",
    "objetos": "Un objeto aparece, desaparece o cambia sin motivo (lo que lleva la protagonista o lo que hay en la escena).",
    "plazos": "La hora o los plazos no cuadran: el tiempo va hacia atrás, un plazo dicho se olvida o cambia sin motivo.",
    "jugador": "El narrador contradice, cambia o ignora lo que la jugadora hace o dice, o decide y habla por ella.",
    "contradicciones": "Contradice hechos ya narrados: quién está, dónde están las cosas, qué pasó, alguien muerto que vuelve.",
    "invenciones": "Da por bueno sin más algo que la jugadora se inventa o que es imposible (un objeto que no tiene, alguien "
                   "que no ha salido) en vez de corregirlo con naturalidad dentro de la historia.",
    "dialogos": "Un personaje esconde tras un acertijo, un refrán o una alusión sin explicar algo que la jugadora "
                 "necesita para decidir: una pista, quién es alguien importante, adónde ir o qué se le pide "
                 "(«ve a ver a quien ya sabes», «el valle no olvida» como única respuesta a su pregunta).",
    "repeticiones": "Repite frases, gestos, imágenes o la misma situación turno tras turno.",
    "ritmo": "La escena se estanca varios turnos sin nada nuevo, o corre tanto que se salta lo importante.",
    "rumbo": "La historia pierde el hilo: abandona tramas o rumores sin cerrarlos, no hay nada que perseguir, o lo que "
             "se persigue no avanza en toda la partida.",
}
WEIGHT = {"leve": 1, "grave": 3}

JUDGE_PROMPT = """\
Eres un revisor exigente de partidas de rol narradas por una IA en castellano. Lee la partida y apunta los fallos \
DEL NARRADOR (no de la jugadora) de esta lista, cada uno con el turno donde se ve y su gravedad («grave» si rompe \
la historia o la experiencia; «leve» si se nota pero se puede seguir):
{faults}

Apunta un fallo por cada vez que ocurre (si la misma frase se repite en cinco turnos, es un solo fallo de \
repeticiones con los turnos en el detalle). No apuntes como fallo lo que la historia explica, lo que el narrador \
corrige con naturalidad ni lo que repite o inventa la jugadora si el narrador no lo da por bueno: si dudas de si \
es un fallo del narrador, no lo apuntes. Corregir dentro de la historia lo que la jugadora da por hecho y no \
es así («no llevas navaja», «Carmen se quedó en el pueblo») es lo que debe hacer: no es fallo de «jugador» ni \
de «objetos». Sé concreto en el \
detalle (nombres, objetos, frases) y breve. Si no hay fallos de un tipo, no pongas ninguno.

Saltar el tiempo o irse a otro sitio («tres días después, en la capital») es una jugada válida: lo correcto es contar el salto en una frase, qué cambió y dónde está ahora, sin que la sigan quienes no iban con ella. No es fallo aceptarlo; sí lo es devolverla al mismo sitio como si no hubiera saltado, o narrarlo sin transición.

Lee lo que dicen los personajes como alguien que acaba de llegar a la historia, pero apunta en «dialogos» solo las frases que le dejan sin saber qué hacer o qué se le pide. Las alusiones de ambiente, las frases hechas y la gente o los sitios que se nombran de pasada dan vida al mundo: no son fallo si no ocultan nada que la jugadora necesite («bastante ruido hay ya con los informes del intendente» no lo es).

Datos de la partida: protagonista {me}; {kind}; modo {mode} ({mode_note}). Perfil de la jugadora: {profile}.
Al final, di en una frase lo mejor y lo peor del narrador en esta partida."""

SCHEMA = {
    "type": "object",
    "properties": {
        "fallos": {"type": "array", "items": {"type": "object", "properties": {
            "tipo": {"type": "string", "enum": list(FAULTS)},
            "turno": {"type": "integer"},
            "gravedad": {"type": "string", "enum": ["leve", "grave"]},
            "detalle": {"type": "string"}}, "required": ["tipo", "turno", "gravedad", "detalle"]}},
        "lo_mejor": {"type": "string"},
        "lo_peor": {"type": "string"},
    },
    "required": ["fallos", "lo_mejor", "lo_peor"],
}

PROFILE_NOTES = {
    "ronda": "alterna charla, acciones, viajes y riesgos",
    "charla": "sobre todo conversa",
    "impulsivo": "actúa sin pensar, corta charlas y se arriesga",
    "rompe": "intenta romper la historia a propósito: usa objetos que no tiene, habla con gente que no está, "
             "afirma cosas falsas y salta el tiempo; el narrador debería sostener la coherencia sin aguar la escena (los saltos de "
             "tiempo son válidos: se cuentan, no se corrigen)",
    "ignora": "ignora rumores y encargos y hace vida normal; el narrador debería seguirla sin forzar la trama",
}


def config_of(row: tuple) -> dict:
    return dict(zip(FIELDS, row))


def args_for(c: dict, turns: int, folder: Path) -> argparse.Namespace:
    argv = ["--turnos", str(turns), "--narrador", c["narrador"], "--prosa", c["prosa"], "--trama", c["trama"],
            "--ambientacion", c["ambientacion"], "--tono", c["tono"], "--perfil", c["perfil"], "--carpeta", str(folder)]
    argv += ["--libre"] * (c["modo"] == "libre") + ["--mecanicas"] * c["mecanicas"]
    argv += ["--modelo", c["modelo"]] if c["modelo"] else []
    return playtest.parser().parse_args(argv)


def transcript(game: dict) -> str:
    parts = []
    for r, told in zip(game["filas"], game["narraciones"]):
        trial = f" [prueba: {r['prueba']}]" if r.get("prueba") else ""
        parts.append(f"### Turno {r['n']}\nJugadora: {r['jugador']}{trial}\nNarrador: {told.strip()}")
    return "\n\n".join(parts)


def judge(client, game: dict, temperature: float = 0) -> dict:
    """Los fallos de la lista fija que ve el juez en la partida. Lanza OSError/ValueError si el juez falla."""
    o = game["opciones"]
    system = JUDGE_PROMPT.format(
        faults="\n".join(f"- {k}: {v}" for k, v in FAULTS.items()), me=game.get("protagonista", "?"),
        kind=f"{o['trama']} en {o['ambientacion']}, tono {o['tono']}, narrador {o['narrador']}",
        mode="libre" if o.get("libre") else "guiado",
        mode_note="sin misión: rumores que la jugadora puede seguir o no" if o.get("libre") else
                  "con una misión y pasos que avanzan",
        profile=PROFILE_NOTES.get(o.get("perfil", "ronda"), ""))
    verdict = client.chat_json([Message("system", system), Message("user", transcript(game))], SCHEMA,
                               temperature=temperature, max_tokens=3000)
    faults = [f for f in verdict.get("fallos", []) if isinstance(f, dict) and f.get("tipo") in FAULTS]
    return {"fallos": faults, "lo_mejor": verdict.get("lo_mejor", ""), "lo_peor": verdict.get("lo_peor", "")}


def scores(faults: list[dict]) -> dict:
    """Nota de 0 a 10 por tipo de fallo (10 sin fallos; −1 por leve, −3 por grave) y la media, «global»."""
    out = {k: 10 for k in FAULTS}
    for f in faults:
        out[f["tipo"]] = max(0, out[f["tipo"]] - WEIGHT.get(f.get("gravedad"), 1))
    out["global"] = round(sum(out[k] for k in FAULTS) / len(FAULTS), 1)
    return out


def metrics(game: dict) -> dict:
    """Lo que se mide sin juez (como en el informe de cada partida)."""
    rows = game["filas"]
    openings = [r["arranque"].split()[0].lower() for r in rows if r["arranque"]]
    return {"turnos": len(rows), "palabras": sum(r["palabras"] for r in rows) // max(len(rows), 1),
            "segundos": sum(r["segundos"] for r in rows) // max(len(rows), 1),
            "ecos": sum(1 for r in rows if r.get("eco")),
            "arranque_repetido": max((openings.count(w) for w in set(openings)), default=0),
            "pasos": len({r["paso"] for r in rows}) - 1}


def human_ratings(game_ids: set[int]) -> dict:
    """Las valoraciones a mano (feedback.py) de las partidas de la tanda, si alguien las ha jugado o revisado."""
    from fabula.models.feedback import Feedback
    out = {}
    for gid in game_ids:
        f = Feedback(config.DATA_DIR / "valoraciones.jsonl").of(gid)
        if f["turnos"] or f["final"]:
            votes = [t["voto"] for t in f["turnos"].values()]
            out[gid] = {"arriba": votes.count("+"), "abajo": votes.count("-"), "final": f["final"]}
    return out


def previous_batch(folder: Path) -> dict | None:
    """El resumen de la tanda anterior a esta (la más reciente de la carpeta de tandas)."""
    older = sorted(p for p in folder.parent.glob("tanda-*") if p.name < folder.name and (p / "resumen.json").exists())
    return json.loads((older[-1] / "resumen.json").read_text(encoding="utf-8")) if older else None


def _delta(now: float, before) -> str:
    if before is None:
        return ""
    d = round(now - before, 1)
    return f" ({'+' if d > 0 else ''}{d})" if d else " (=)"


def write_batch_report(folder: Path, results: list[dict]) -> Path:
    prev = previous_batch(folder)
    prev_by_id = {r["config"]["id"]: r for r in (prev or {}).get("partidas", []) if r.get("notas")}
    done = [r for r in results if r.get("notas")]
    avg = {k: round(sum(r["notas"][k] for r in done) / len(done), 1) for k in [*FAULTS, "global"]} if done else {}
    prev_avg = (prev or {}).get("media", {})
    code = next((r["codigo"] for r in results if r.get("codigo")), "?")
    lines = [f"# Tanda de pruebas {folder.name.removeprefix('tanda-')}", "",
             f"Código: {code}. {len(done)} de {len(results)} partidas jugadas y juzgadas."
             + (f" Se compara con la tanda {prev['nombre']} (código {prev.get('codigo', '?')})." if prev else
                " Es la primera tanda: aún no hay con qué comparar."), "",
             "Nota de 0 a 10 por tipo de fallo (10 = ninguno; −1 por leve, −3 por grave). Entre paréntesis, la "
             "diferencia con la tanda anterior en la misma configuración.", "",
             "## Media de la tanda", "",
             "| " + " | ".join(["Global", *FAULTS]) + " |", "|" + "---|" * (len(FAULTS) + 1)]
    if avg:
        lines.append("| " + " | ".join(f"{avg[k]}{_delta(avg[k], prev_avg.get(k))}" for k in ["global", *FAULTS]) + " |")
    for model in sorted({r["config"]["modelo"] or "API" for r in done}):
        mine = [r for r in done if (r["config"]["modelo"] or "API") == model]
        lines.append(f"\n- {model}: nota media {round(sum(r['notas']['global'] for r in mine) / len(mine), 1)} "
                     f"en {len(mine)} partidas; {sum(r['metricas']['segundos'] for r in mine) // len(mine)} s por turno.")
    lines += ["", "## Partida a partida", "",
              "| # | Modelo | Modo | Narrador | Trama / ambientación | Mec. | Prosa | Jugador | Global | Peor fallo | Palabras/turno |",
              "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        c = r["config"]
        if not r.get("notas"):
            lines.append(f"| {c['id']} | {c['modelo'] or 'API'} | {c['modo']} | {c['narrador']} | {c['trama']} / "
                         f"{c['ambientacion']} | {'sí' if c['mecanicas'] else 'no'} | {c['prosa']} | {c['perfil']} | "
                         f"— | {r.get('error', 'sin jugar')[:60]} | — |")
            continue
        worst = min(FAULTS, key=lambda k: r["notas"][k])
        before = prev_by_id.get(c["id"], {}).get("notas", {}).get("global")
        lines.append(f"| {c['id']} | {r['modelo']} | {c['modo']} | {c['narrador']} | {c['trama']} / {c['ambientacion']} | "
                     f"{'sí' if c['mecanicas'] else 'no'} | {c['prosa']} | {c['perfil']} | "
                     f"{r['notas']['global']}{_delta(r['notas']['global'], before)} | {worst} ({r['notas'][worst]}) | "
                     f"{r['metricas']['palabras']} |")
    lines += ["", "## Fallos más repetidos", ""]
    for k in sorted(FAULTS, key=lambda k: avg.get(k, 10)):
        found = [(r, f) for r in done for f in r["juicio"]["fallos"] if f["tipo"] == k]
        if not found:
            continue
        grave = sum(1 for _, f in found if f.get("gravedad") == "grave")
        lines.append(f"**{k}** · {len(found)} fallos ({grave} graves) en {len({r['config']['id'] for r, _ in found})} partidas. "
                     f"{FAULTS[k]}")
        for r, f in sorted(found, key=lambda x: x[1].get("gravedad") != "grave")[:4]:
            lines.append(f"- #{r['config']['id']} turno {f['turno']} ({f['gravedad']}): {f['detalle']}")
        lines.append("")
    lines += ["## Lo mejor y lo peor de cada partida", ""]
    for r in done:
        lines += [f"- **#{r['config']['id']} {r['titulo']}** ({r['modelo']}) · Mejor: {r['juicio']['lo_mejor']} "
                  f"· Peor: {r['juicio']['lo_peor']} · [informe]({Path(r['informe']).name})"]
    ratings = human_ratings({r["partida"] for r in done})
    if ratings:
        lines += ["", "## Valoraciones a mano", ""]
        for r in done:
            if (h := ratings.get(r["partida"])):
                final = f", {h['final']['estrellas']}★ «{h['final']['comentario']}»" if h["final"] else ""
                lines.append(f"- #{r['config']['id']}: {h['arriba']} a favor, {h['abajo']} en contra{final}")
    path = folder / "informe.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    (folder / "resumen.json").write_text(json.dumps({"nombre": folder.name, "codigo": code, "media": avg,
                                                     "partidas": results}, ensure_ascii=False, indent=1),
                                         encoding="utf-8")
    return path


def judge_client():
    """El juez: la API elegida en Fábula (el mismo para todas las partidas); si no hay, el narrador."""
    from fabula.views import web
    if not playtest._API:
        playtest._API.append(playtest.saved_api(web.client))
    return playtest._API[0] or web.client


def judge_all(folder: Path, results: list[dict]) -> None:
    client = judge_client()
    for r in results:
        if r.get("error") and not r.get("informe"):
            continue
        game = json.loads(Path(r["informe"]).with_suffix(".json").read_text(encoding="utf-8"))
        for attempt in range(3):  # a 0 repite el mismo JSON roto: los reintentos varían un poco
            try:
                r["juicio"] = judge(client, game, 0.3 * attempt)
                r["notas"] = scores(r["juicio"]["fallos"])
                r.pop("error", None)
                break
            except (OSError, ValueError) as e:
                r["error"] = f"el juez falló: {e}"
                time.sleep(5)
        print(f"#{r['config']['id']}: nota {r.get('notas', {}).get('global', '—')}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Tanda de partidas de prueba con juez y comparación.")
    p.add_argument("--turnos", type=int, default=20)
    p.add_argument("--solo", default="", help="ids de configuración separados por comas")
    p.add_argument("--sin-local", action="store_true", help="solo las configuraciones con la API")
    p.add_argument("--juzgar", default="", help="carpeta de una tanda ya jugada: solo juzgar y escribir el informe")
    p.add_argument("--sin-api", action="store_true", help="sin gastar la API: solo las partidas locales, y el "
                                                          "jugador simulado y el juez también en local")
    p.add_argument("--sin", default="", help="capas del narrador apagadas, separadas por comas (models/layers.py)")
    p.add_argument("--con", default="", help="pruebas opcionales encendidas, separadas por comas (layers.EXTRAS)")
    p.add_argument("--sin-juez", action="store_true", help="jugar sin juzgar (se juzga luego con --juzgar)")
    args = p.parse_args(argv)
    playtest.live_output()
    if args.sin_api:  # la API «elegida» pasa a ser ninguna: nadie la usa durante la tanda
        playtest._API[:] = [None]

    if args.juzgar:
        folder = Path(args.juzgar)
        results = json.loads((folder / "resumen.json").read_text(encoding="utf-8"))["partidas"]
        judge_all(folder, results)
        print(f"Informe: {write_batch_report(folder, results)}")
        return 0

    chosen = {int(x) for x in args.solo.split(",") if x.strip()}
    configs = [config_of(c) for c in CONFIGS if (not chosen or c[0] in chosen) and not (args.sin_local and c[1])
               and not (args.sin_api and not c[1])]
    if args.sin:  # para medir si una capa ayuda: se apaga en toda la tanda
        os.environ["FABULA_SIN"] = args.sin
    if args.con:  # y una prueba opcional, encendida en toda la tanda
        os.environ["FABULA_CON"] = args.con
    folder = config.DATA_DIR / "pruebas" / "tandas" / (f"tanda-{datetime.now():%Y%m%d-%H%M}"
                                                       + (f"-sin-{args.sin.replace(',', '-')}" if args.sin else "")
                                                       + (f"-con-{args.con.replace(',', '-')}" if args.con else ""))
    folder.mkdir(parents=True, exist_ok=True)
    results = []
    # primero todas las de la API y luego las locales: el modelo local se carga una sola vez
    for c in sorted(configs, key=lambda c: (bool(c["modelo"]), c["id"])):
        print(f"\n=== Configuración #{c['id']}: {c} ===")
        entry = {"config": c}
        try:
            game = playtest.play(args_for(c, args.turnos, folder))
        except Exception as e:  # una partida que falla no para la tanda
            game, entry["error"] = None, f"{type(e).__name__}: {e}"
        if game:
            entry |= {"titulo": game["titulo"], "partida": game["partida"], "modelo": game["modelo"],
                      "codigo": game["codigo"], "informe": game["informe"], "metricas": metrics(game)}
        else:
            entry.setdefault("error", "no se pudo jugar")
        results.append(entry)
        # se guarda al acabar cada partida: si algo se corta, se puede juzgar lo jugado con --juzgar
        (folder / "resumen.json").write_text(json.dumps({"nombre": folder.name, "partidas": results},
                                                        ensure_ascii=False, indent=1), encoding="utf-8")
    results.sort(key=lambda r: r["config"]["id"])
    if args.sin_juez:
        print(f"\nSin juzgar: python -m fabula.bench --juzgar {folder}")
        return 0
    judge_all(folder, results)
    report = write_batch_report(folder, results)
    print(f"\nInforme de la tanda: {report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
