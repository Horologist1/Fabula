"""Partida de prueba automática: `python -m fabula.playtest` (con la IA que tengas elegida en Fábula).

Crea una partida, deja que la IA juegue también de jugador (alternando charla, acciones, viajes y riesgos) y escribe
un informe en la carpeta de datos de Fábula (pruebas/…md) con lo que hace el narrador: longitud, si repite arranques
o palabras, si cambia de tiempo verbal, el pulso de cada turno y cuándo avanza la aventura. Sirve para saber qué
reglas sigue de verdad el modelo antes de añadir o quitar más. La partida queda guardada: se puede abrir en Fábula.

Opciones: --modelo gemma4:12b (si no, el elegido en Fábula) --turnos 30 --narrador bardo --prosa equilibrada --intensidad media --ritmo equilibrado
          --trama "Aventura" --ambientacion "Fantasía medieval" --tono neutro --libre (modo libre: rumores y capítulos)
"""
import argparse
import random
import re
import sys
import time
from collections import Counter
from datetime import datetime

from fabula import config, ollama_setup
from fabula.models import persona, repeats
from fabula.models.conversation import Message

# lo que hace el jugador simulado en cada turno, en ronda (para ver cómo responde el narrador a cada cosa)
PLAYER_MOVES = [
    ("charla", "Habla con alguien que esté en la escena: una frase de diálogo entre «», sobre lo que está pasando."),
    ("accion", "Haz algo concreto para avanzar en lo que persigues ahora (una acción, en primera persona)."),
    ("charla", "Pregunta algo personal a alguien de la escena, o bromea con esa persona, entre «»."),
    ("accion", "Investiga o examina algo del lugar que te llame la atención."),
    ("viaje", "Decide ir a otro sitio que tenga que ver con lo que buscas: «Voy a…»."),
    ("riesgo", "Intenta algo arriesgado: convencer a alguien que se resiste, colarte, huir o pelear."),
    ("charla", "Responde a lo último que te han dicho, con tus palabras, entre «»."),
    ("accion", "Haz algo que sorprenda: una idea poco habitual para salir adelante."),
]

PLAYER_PROMPT = """\
Juegas una partida de rol como el protagonista: {me}. Es una historia de {kind}, en tono {tone}: juega acorde \
con eso. Lee lo último que ha narrado el narrador y escribe SOLO lo que haces o dices ahora, en primera persona y \
en presente, en una o dos frases cortas, concordando con tu género. Usa solo lo que ya ha salido en la historia: \
no inventes objetos que no llevas, personas ni hechos. Escribe solo lo tuyo: nunca lo que dicen o hacen otros \
personajes. Sin explicaciones ni comillas alrededor de todo. \
Esta vez: {move}
Lo último que ha narrado:
{last}"""

PAST = re.compile(r"\b\w+(?:aba|abas|aban|ía|ías|ían|ó|ió|aste|iste|aron|ieron)\b", re.IGNORECASE)  # pretéritos, a ojo
# palabras en -ía que no son verbos (y, tras un artículo o posesivo, ninguna lo es: «la policía», «su manía»)
NOT_PAST = {"policía", "cafetería", "panadería", "economía", "batería", "galería", "fantasía", "geografía",
            "manía", "armonía", "simpatía", "valentía", "ironía", "cobardía", "rebeldía", "lotería", "mayoría",
            "minoría", "biología", "brujería", "herrería", "tontería", "ría", "osadía", "hechicería", "travesía",
            "jauría", "rebeldía", "letanía", "dinastía", "categoría", "pastelería", "librería", "joyería",
            "frutería", "carnicería", "artillería", "caballería", "porquería", "compañías", "alegrías",
            "adiós", "dominó", "sofá"} | {"día", "días", "tía", "tías", "mía", "mías", "vía", "todavía", "compañía", "alegría", "energía", "magia",
            "sabiduría", "melodía", "lejanía", "cercanía", "guía", "frío", "río", "tío", "lío", "envío", "desafío"}
QUOTED = re.compile(r"«[^»]*»|—[^\n—]*(?:—|$)")


ARTICLE = re.compile(r"\b(?:la|las|una|unas|su|sus|esa|esas|esta|estas|mi|mis|tu|tus|aquella|nuestra|toda)\s+$",
                     re.IGNORECASE)


def _name_or_noun(text: str, m: re.Match) -> bool:
    """Un nombre (María, con mayúscula a mitad de frase) o un nombre en -ía tras artículo («la policía»)."""
    before = text[:m.start()].rstrip()
    if m.group()[0].isupper() and before and before[-1] not in ".!?:":
        return True
    return m.group().lower().endswith(("ía", "ías")) and bool(ARTICLE.search(text[:m.start()]))


def past_ratio(text: str) -> float:
    """Qué parte de los verbos en pasado está fuera de los diálogos (a ojo: terminaciones típicas, sin los nombres
    en -ía ni lo que va tras un artículo, que daban falsos avisos)."""
    narration = QUOTED.sub(" ", text)
    words = len(narration.split()) or 1
    found = [m.group() for m in PAST.finditer(narration) if m.group().lower() not in NOT_PAST
             and not _name_or_noun(narration, m)]
    return len(found) / words


def player_turn(client, last: str, move: str, me: str = "la protagonista", kind: str = "aventura",
                tone: str = "neutro") -> str:
    prompt = PLAYER_PROMPT.format(move=move, last=last[-1500:], me=me, kind=kind, tone=tone)
    text = "".join(client.stream_chat([Message("user", prompt)]))
    return " ".join(text.strip().strip('"').split())[:300].rstrip(" —-") or "Miro a mi alrededor."


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Partida de prueba automática con informe.")
    parser.add_argument("--turnos", type=int, default=30)
    parser.add_argument("--narrador", default="clásico")
    parser.add_argument("--prosa", default="equilibrada")
    parser.add_argument("--intensidad", default="media")
    parser.add_argument("--ritmo", default="equilibrado")
    parser.add_argument("--trama", default="Aventura")
    parser.add_argument("--ambientacion", default="Fantasía medieval")
    parser.add_argument("--tono", default="neutro")
    parser.add_argument("--libre", action="store_true", help="modo libre: sin misión ni final (rumors.py)")
    parser.add_argument("--modelo", default="", help="un modelo de Ollama para esta prueba (gemma4:12b…), sin "
                                                     "cambiar el que tienes elegido en Fábula")
    args = parser.parse_args(argv)

    from fabula.views import web  # arma la IA con lo elegido en Fábula (modelo local o API)
    client, controller = web.client, web.controller
    if args.modelo:  # solo esta prueba: en local con ese modelo, aunque en Fábula tengas elegida una API
        client.remote = None
        web.ollama.model = args.modelo
    if not getattr(client, "remote", None):
        exe = ollama_setup.find_ollama()
        if exe:
            ollama_setup.start(exe)
            time.sleep(3)
    if not client.model:
        print("Primero elige un modelo de IA en Fábula.")
        return 1

    rng = random.Random()
    setup = web.StorySetup(generos=[args.trama], ambientacion=[args.ambientacion], registro=args.tono,
                           narrador=args.narrador, prosa=args.prosa, intensidad=args.intensidad, ritmo=args.ritmo,
                           mecanicas="no", imagenes="no", edad="25 a 30 años",
                           **({"libre": "sí", "duracion": "corta"} if args.libre else {})).model_dump()
    setup |= controller.draw_story(setup)["cartas"]
    conv = controller.create()
    controller.start_story(conv.id, setup)
    print("Creando el mundo…")
    world = controller.create_world(conv.id)
    if not world or world.get("error"):
        print("No se pudo crear el mundo:", (world or {}).get("error"))
        return 1
    names = controller.suggest_names(setup, conv.id) or ["Lía"]
    controller.save_protagonist(conv.id, names[0], "ella", "", "25 a 30 años", persona.draw(rng))
    store = controller.store

    # se apunta lo que recibe el narrador en cada turno (pulso y longitud pedida), sin tocar nada
    seen = {}
    original = controller._narrator_messages

    def spy(story, state, text, *rest):
        extra, tail, pulse, event = original(story, state, text, *rest)
        seen["pulso"] = pulse or "(gran momento)"
        voice = tail[-1].content if tail else ""
        seen["longitud"] = next((k for k in ("corta", "larga") if f"Longitud: {k}" in voice), "media")
        seen["aviso"] = next((p for p in voice.split(". ") if p.startswith("Ya usado")), "")
        return extra, tail, pulse, event

    controller._narrator_messages = spy

    rows, narrations, chapters = [], [], []
    text = "Empieza."
    for n in range(1, args.turnos + 1):
        kind = "inicio" if n == 1 else PLAYER_MOVES[(n - 2) % len(PLAYER_MOVES)][0]
        if n > 1:
            text = player_turn(client, narrations[-1], PLAYER_MOVES[(n - 2) % len(PLAYER_MOVES)][1],
                               f"{names[0]}, una mujer de unos 27 años", args.trama.lower(), args.tono)
        started = time.time()
        if store.get(conv.id) is None:  # borrada desde Fábula a mitad de prueba: se para con lo jugado
            print("La partida de prueba ya no existe (¿se borró en Fábula?). Paro aquí.")
            break
        reply = "".join(controller.send(conv.id, text) or [])
        analysis = controller.analyze_last(conv.id) or {}
        state = controller.story(conv.id).load_state()
        reply = analysis.get("corregido") or reply  # tras la revisión rápida (revise.py)
        narrations.append(reply)
        rows.append({"n": n, "tipo": kind, "jugador": text, "pulso": seen.get("pulso", ""),
                     "longitud": seen.get("longitud", ""), "palabras": len(reply.split()),
                     "arranque": repeats.opening(reply), "pasado": past_ratio(reply),
                     "eco": repeats.echoed(text, reply),
                     "paso": state.get("paso", 0), "tema": state.get("tema", ""), "lugar": state.get("lugar", ""),
                     "aviso": seen.get("aviso", ""), "segundos": round(time.time() - started),
                     "notas": [m["content"] for m in analysis.get("messages", []) if m.get("role") in ("tarot", "note")]})
        if state.get("capitulo", 0) > len(chapters):  # modo libre: el repaso de cada capítulo, para el informe
            chapters.append({"n": n, "repaso": state.get("capitulo_repaso", ""), "persigue": state.get("objetivo", "")})
        print(f"Turno {n}/{args.turnos}: {rows[-1]['palabras']} palabras, pulso {rows[-1]['pulso']}, "
              f"paso {rows[-1]['paso']}, {rows[-1]['segundos']} s")

    if not rows:
        return 1
    title = store.get(conv.id).title if store.get(conv.id) else "(borrada)"
    state = controller.story(conv.id).load_state()
    report = write_report(args, title, rows, narrations, client.model, chapters, state.get("rumores", []))
    print(f"\nInforme: {report}\nLa partida está guardada en Fábula: «{title}».")
    return 0


def commit() -> str:
    """El commit con el que se juega (para comparar informes); "?" si no es una copia de git."""
    import subprocess
    from pathlib import Path
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%h %s"], cwd=Path(__file__).parent, capture_output=True,
                             text=True, encoding="utf-8", errors="replace", timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "?"
    return out[:80] or "?"


def write_report(args, title: str, rows: list[dict], narrations: list[str], model: str, chapters=(), heard=()):
    folder = config.DATA_DIR / "pruebas"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"prueba-{datetime.now():%Y%m%d-%H%M}.md"
    openings = Counter(r["arranque"].split()[0].lower() for r in rows if r["arranque"])
    words = Counter(w for i in range(len(narrations)) for w in repeats.repeated(narrations[max(0, i - 2):i + 1]))
    by_length = {}
    for r in rows:
        by_length.setdefault(r["longitud"], []).append(r["palabras"])
    pulses = Counter(r["pulso"] for r in rows)
    steps = [r["n"] for a, r in zip(rows, rows[1:]) if r["paso"] != a["paso"]]
    past = [r["n"] for r in rows if r["pasado"] > 0.04]
    echoes = [r["n"] for r in rows if r.get("eco")]
    phrases = Counter(p for i in range(len(narrations)) for p in repeats.phrases(narrations[max(0, i - 5):i + 1]))
    lines = [f"# Partida de prueba: {title}", "",
             f"Modelo: {model}. Código: {commit()}. Narrador {args.narrador}, prosa {args.prosa}, intensidad {args.intensidad}, "
             f"ritmo {args.ritmo}, tono {args.tono}. {len(rows)} turnos, sin mecánicas.", "",
             "## Resumen", "",
             "- Longitud pedida → palabras medias: " + ", ".join(
                 f"{k} {sum(v) // len(v)} ({len(v)} turnos)" for k, v in by_length.items()),
             "- Primera palabra más repetida: " + ", ".join(f"«{w}» ×{c}" for w, c in openings.most_common(5)),
             "- Palabras que más vuelven (en 3 turnos seguidos): " + ", ".join(
                 f"{w} ×{c}" for w, c in words.most_common(10)),
             "- Frases que vuelven (en 6 turnos seguidos): " + ", ".join(
                 f"«{p}» ×{c}" for p, c in phrases.most_common(8)),
             "- Turnos que copian 5 palabras seguidas del jugador: " + (", ".join(map(str, echoes)) or "ninguno"),
             "- Pulsos: " + ", ".join(f"{k} ×{v}" for k, v in pulses.most_common()),
             "- La aventura avanza de paso en los turnos: " + (", ".join(map(str, steps)) or "ninguno"),
             ("- Turnos casi sin pasado (el bardo cuenta en pasado): " + (", ".join(
                 str(r["n"]) for r in rows if r["pasado"] < 0.02) or "ninguno")) if args.narrador == "bardo" else
             "- Turnos con mucho pasado fuera de los diálogos (¿se salta el presente?): " + (
                 ", ".join(map(str, past)) or "ninguno"),
             f"- Tiempo medio por turno: {sum(r['segundos'] for r in rows) // max(len(rows), 1)} s", "",
             "## Turno a turno", "",
             "| Turno | Jugador | Pulso | Longitud | Palabras | Arranque | Paso | Tema |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        cells = [str(r["n"]), f"{r['tipo']}: {r['jugador'][:80]}", r["pulso"], r["longitud"], str(r["palabras"]),
                 r["arranque"], str(r["paso"]), r["tema"][:60]]
        lines.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
    if getattr(args, "libre", False):  # modo libre: qué rumores corrieron y qué dijo cada capítulo
        lines += ["", "## Modo libre", "", "Rumores (estado al final):"]
        lines += [f"- [{r['estado']}] (turno {r.get('turno', 0)}) {r['texto']}" + (f" — sabe más: {r['quien']}" if r.get("quien") else "")
                  for r in heard] or ["- ninguno"]
        lines += ["", "Capítulos:"]
        lines += [f"- Tras el turno {c['n']}: persigue «{c['persigue']}». {c['repaso']}" for c in chapters] or ["- ninguno"]
        lines += ["", "Avisos del juego, turno a turno:"]
        lines += [f"- Turno {r['n']}: " + " / ".join(" ".join(x.split()) for x in r["notas"]) for r in rows if r["notas"]] or ["- ninguno"]
    lines += ["", "## La partida entera", ""]
    for r, reply in zip(rows, narrations):
        lines += [f"**Turno {r['n']} · Tú:** {r['jugador']}", "", reply.strip(), ""]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


if __name__ == "__main__":
    sys.exit(main())
