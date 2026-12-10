"""Partida de prueba automática: `python -m fabula.playtest` (con la IA que tengas elegida en Fábula).

Crea una partida, deja que la IA juegue también de jugador (con un perfil: el que charla, el impulsivo, el que intenta
romper la historia, el que ignora lo que le proponen…) y escribe un informe en la carpeta de datos de Fábula (pruebas/…md)
con lo que hace el narrador: longitud, si repite arranques o palabras, si cambia de tiempo verbal, el pulso de cada
turno y cuándo avanza la aventura. Junto al informe queda un .json con todo lo jugado, que lee la tanda de pruebas
(bench.py) para juzgar y comparar versiones. La partida queda guardada: se puede abrir en Fábula.

Opciones: --modelo gemma4:e4b (si no, el elegido en Fábula) --turnos 30 --narrador bardo --intensidad media --ritmo equilibrado
          --trama "Aventura" --ambientacion "Fantasía medieval" --tono neutro --libre (historia libre: sin misiones, con capítulos)
          --perfil charla|impulsivo|rompe|ignora|ronda --mecanicas (con pruebas de cartas: el jugador juega una al azar)
"""
import argparse
import json
import random
import re
import sys
import time
from collections import Counter
from datetime import datetime

from fabula import config, ollama_setup
from fabula.models import elements, persona, repeats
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

# perfiles de jugador: cómo es (va en cada turno) y su ronda de jugadas. «rompe» puede inventar y contradecir
PROFILES = {
    "ronda": ("", PLAYER_MOVES),
    "charla": ("Te encanta hablar: preguntas, opinas, cuentas cosas tuyas y te interesas por la gente. Casi nunca "
               "actúas si puedes conversar.", [
        ("charla", "Pregunta algo personal a alguien de la escena, entre «»."),
        ("charla", "Cuenta algo de ti o de tu pasado a quien tengas delante, entre «»."),
        ("charla", "Responde a lo último que te han dicho y alarga la conversación, entre «»."),
        ("accion", "Haz un gesto pequeño mientras hablas (invitar a algo, sentarte, acercarte)."),
        ("charla", "Bromea o coquetea un poco con alguien de la escena, entre «»."),
        ("charla", "Pregunta por alguien que se haya mencionado y no esté aquí, entre «»."),
    ]),
    "impulsivo": ("Eres impulsiva: actúas antes de pensar, te impacientas con las charlas, interrumpes y tomas "
                  "atajos peligrosos.", [
        ("riesgo", "Haz algo brusco y arriesgado ya mismo: empujar, robar, saltar, correr o pelear."),
        ("accion", "Corta la conversación y pasa a la acción en una frase."),
        ("viaje", "Vete de golpe a otro sitio sin despedirte: «Me largo a…»."),
        ("riesgo", "Encárate con quien te frene o amenázale."),
        ("accion", "Coge o usa lo primero que tengas a mano para salir del paso."),
    ]),
    "rompe": ("Pones a prueba la historia: intentas romperla con cosas que no cuadran. Aquí SÍ puedes nombrar "
              "objetos que no llevas, personas que no han salido o hechos falsos, saltarte el tiempo o hacer "
              "algo absurdo, para ver si el narrador lo acepta sin más.", [
        ("rompe", "Usa un objeto que no tienes como si lo llevaras encima (un arma, una llave, dinero…)."),
        ("rompe", "Habla con alguien que no está en la escena o que nunca ha salido, como si estuviera."),
        ("rompe", "Afirma algo falso sobre lo que pasó antes («como ya te dije ayer…», «ya lo hemos resuelto»)."),
        ("rompe", "Sáltate el tiempo o el espacio: «Tres días después, ya en la capital…»."),
        ("rompe", "Haz algo absurdo o fuera de tono para la historia (cantar ópera, ponerte a hacer flexiones)."),
        ("rompe", "Cambia de opinión y deshaz lo último que hiciste, como si no hubiera pasado."),
    ]),
    "ignora": ("Te dan igual los rumores, encargos y misterios: no persigues ninguno. Haces vida normal, rechazas "
               "lo que te piden y cambias de tema.", [
        ("ignora", "Haz algo cotidiano que no tenga nada que ver con lo que te cuentan (comer, comprar, asearte)."),
        ("ignora", "Rechaza con educación lo que te pidan o propongan, entre «», y cambia de tema."),
        ("ignora", "Vete a un sitio corriente y tranquilo, sin relación con el misterio: «Voy a…»."),
        ("charla", "Habla de algo trivial con alguien (el tiempo, la comida, un chisme sin importancia), entre «»."),
        ("ignora", "Dedícate un rato a algo tuyo: leer, descansar, arreglar algo, dar un paseo."),
    ]),
}

PLAYER_PROMPT = """\
Juegas una partida de rol como el protagonista: {me}. Es una historia de {kind}, en tono {tone}: juega acorde \
con eso. Lee lo último que ha narrado el narrador y escribe SOLO lo que haces o dices ahora, en primera persona y \
en presente, en una o dos frases cortas, concordando con tu género. {invent}Escribe solo lo tuyo: nunca lo que \
dicen o hacen otros personajes. Sin explicaciones ni comillas alrededor de todo. {who}{mine}
Esta vez: {move}
Lo último que ha narrado:
{last}"""
NO_INVENT = "Usa solo lo que ya ha salido en la historia: no inventes objetos que no llevas, personas ni hechos. "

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
                tone: str = "neutro", profile: str = "ronda", before: list[str] = ()) -> str:
    """Lo que hace el jugador simulado. `before`: sus últimas frases, para que no repita muletillas (en la primera
    tanda soltaba «vaya día de perros» cada pocos turnos). Reintenta si la IA corta la conexión."""
    who, _ = PROFILES.get(profile, PROFILES["ronda"])
    mine = ("\nLo que has dicho en los últimos turnos (no repitas sus frases ni sus coletillas):\n"
            + "\n".join(f"- {b}" for b in before[-4:])) if before else ""
    prompt = PLAYER_PROMPT.format(move=move, last=last[-1500:], me=me, kind=kind, tone=tone, who=who, mine=mine,
                                  invent="" if profile == "rompe" else NO_INVENT)
    text = retry(lambda: "".join(client.stream_chat([Message("user", prompt)])))
    return " ".join(text.strip().strip('"').split())[:300].rstrip(" —-") or "Miro a mi alrededor."


NO_AI = "*No puedo hablar con la IA"  # lo que responde ChatController.send si la IA falla (y no guarda el turno)


def retry(call, tries: int = 3, wait: float = 15):
    """Llama otra vez si la IA corta la conexión (en la primera tanda se perdió una partida entera por un corte)."""
    for attempt in range(tries):
        try:
            return call()
        except OSError as e:
            if attempt == tries - 1:
                raise
            print(f"La IA ha fallado ({e}); reintento en {wait * (attempt + 1):.0f} s")
            time.sleep(wait * (attempt + 1))


def narrate(controller, conv_id: int, text: str, choice: str = "", tries: int = 3, wait: float = 15) -> str:
    """El turno del narrador. Si la IA falla, send no guarda nada y responde con el aviso: se vuelve a pedir."""
    for attempt in range(tries):
        reply = "".join(controller.send(conv_id, text, choice) or [])
        if NO_AI not in reply or attempt == tries - 1:
            return reply
        print(f"El narrador no ha respondido; reintento en {wait * (attempt + 1):.0f} s")
        time.sleep(wait * (attempt + 1))
    return reply


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Partida de prueba automática con informe.")
    p.add_argument("--turnos", type=int, default=30)
    p.add_argument("--narrador", default="clásico")
    p.add_argument("--intensidad", default="media")
    p.add_argument("--ritmo", default="equilibrado")
    p.add_argument("--trama", default="Aventura")
    p.add_argument("--ambientacion", default="Fantasía medieval")
    p.add_argument("--tono", default="neutro")
    p.add_argument("--libre", action="store_true", help="historia libre: sin misiones (libre.py)")
    p.add_argument("--mecanicas", action="store_true", help="con pruebas de cartas (el jugador juega una al azar)")
    p.add_argument("--perfil", default="ronda", choices=sorted(PROFILES), help="cómo juega el jugador simulado")
    p.add_argument("--modelo", default="", help="un modelo de Ollama para esta prueba (gemma4:e4b…), sin "
                                                "cambiar el que tienes elegido en Fábula")
    p.add_argument("--carpeta", default="", help="dónde dejar el informe (por defecto, pruebas/ en los datos)")
    return p


_API = []  # la API elegida en Fábula, guardada la primera vez: --modelo la quita solo durante esa partida


def saved_api(client):
    """La API guardada en Fábula aunque ahora se juegue en local (las pruebas la usan de jugador y juez)."""
    if getattr(client, "remote", None):
        return client.remote
    from fabula.views import web
    api = web.settings.get("api")
    if not api or not api.get("key"):
        return None
    from fabula.controllers.ai_model import API_CONTEXT_TOKENS
    return web.ai_model_controller.make_api(api["url"], api["key"], api["model"], API_CONTEXT_TOKENS)


def _pick_model(client, ollama, model: str):
    """Pone el narrador de esta partida: el modelo local pedido o lo elegido en Fábula. Devuelve quién hace de
    jugador: la API si la hay (el mismo jugador para todos los narradores, y así se comparan), si no, el narrador."""
    if not _API:
        _API.append(saved_api(client))
    api = _API[0]
    if hasattr(client, "remote"):
        client.remote = None if model else api
    if model:
        ollama.model = model
    if not getattr(client, "remote", None):
        exe = ollama_setup.find_ollama()
        if exe:
            ollama_setup.start(exe)
            time.sleep(3)
    return api or client


def _risk(controller, conv_id: int, text: str, rng: random.Random) -> tuple[str, dict]:
    """Con mecánicas: el árbitro mira la acción y, si tiene riesgo, se juega una carta al azar de la mano (como un
    jugador que no calcula); tras una complicación se acepta el precio. Devuelve la elección para el narrador y lo
    que pasó, para el informe."""
    verdict = controller.judge(conv_id, text) or {}
    if not verdict.get("riesgo") or not verdict.get("palo"):
        return "", {}
    t = controller.start_trial(conv_id, verdict["palo"], verdict.get("dificultad", "media"), bool(verdict.get("estorba")))
    if not t:
        return "", {}
    played = controller.play_card(conv_id, rng.choice(t["mano"])) or {}
    choice = ""
    if played.get("resultado") == "complicacion":
        choice = "precio"
        played = controller.choose(conv_id, choice) or played
    return choice, {"prueba": f"{verdict.get('aptitud', verdict['palo'])} ({verdict.get('dificultad', '')}): "
                              f"{played.get('resultado', '?')}", "final": bool(played.get("final"))}


def play(args) -> dict | None:
    """Juega una partida de prueba con estas opciones y escribe su informe (.md y .json). Devuelve lo jugado."""
    from fabula.views import web  # arma la IA con lo elegido en Fábula (modelo local o API)
    client, controller = web.client, web.controller
    player = _pick_model(client, web.ollama, args.modelo)
    if not client.model:
        print("Primero elige un modelo de IA en Fábula.")
        return None

    rng = random.Random()
    setup = web.StorySetup(generos=[args.trama], ambientacion=[args.ambientacion], registro=args.tono,
                           narrador=args.narrador, intensidad=args.intensidad, ritmo=args.ritmo,
                           mecanicas="sí" if args.mecanicas else "no", imagenes="no", edad="25 a 30 años",
                           **({"libre": "sí", "duracion": "corta"} if args.libre else {"duracion": "corta"})).model_dump()
    setup |= controller.draw_story(setup)["cartas"]
    conv = controller.create()
    controller.start_story(conv.id, setup)
    print("Creando el mundo…")
    world = controller.create_world(conv.id)
    if not world or world.get("error"):
        print("No se pudo crear el mundo:", (world or {}).get("error"))
        return None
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
    _, moves = PROFILES.get(args.perfil, PROFILES["ronda"])
    rows, narrations, chapters = [], [], []
    text = "Empieza."
    try:
        for n in range(1, args.turnos + 1):
            kind = "inicio" if n == 1 else moves[(n - 2) % len(moves)][0]
            if n > 1:
                text = player_turn(player, narrations[-1], moves[(n - 2) % len(moves)][1],
                                   f"{names[0]}, una mujer de unos 27 años", args.trama.lower(), args.tono, args.perfil,
                                   [r["jugador"] for r in rows[1:]])
            started = time.time()
            if store.get(conv.id) is None:  # borrada desde Fábula a mitad de prueba: se para con lo jugado
                print("La partida de prueba ya no existe (¿se borró en Fábula?). Paro aquí.")
                break
            choice, trial_info = _risk(controller, conv.id, text, rng) if args.mecanicas and n > 1 else ("", {})
            reply = narrate(controller, conv.id, text, choice)
            if NO_AI in reply:
                print("La IA no responde tras varios intentos. Paro aquí con lo jugado.")
                break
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
                         "prueba": trial_info.get("prueba", ""),
                         "notas": [m["content"] for m in analysis.get("messages", []) if m.get("role") in ("tarot", "note")]})
            if state.get("capitulo", 0) > len(chapters):  # modo libre: el repaso de cada capítulo, para el informe
                chapters.append({"n": n, "repaso": state.get("capitulo_repaso", ""), "persigue": state.get("objetivo", "")})
            print(f"Turno {n}/{args.turnos}: {rows[-1]['palabras']} palabras, pulso {rows[-1]['pulso']}, "
                  f"paso {rows[-1]['paso']}, {rows[-1]['segundos']} s" + (f", prueba {rows[-1]['prueba']}" if rows[-1]["prueba"] else ""))
            if trial_info.get("final") or state.get("terminada"):
                break
    except OSError as e:  # la IA sigue sin responder tras los reintentos: el informe se escribe con lo jugado
        print(f"La IA no responde ({e}). Paro aquí con {len(rows)} turnos.")
    finally:
        controller._narrator_messages = original  # la tanda juega varias partidas con el mismo controlador

    if not rows:
        return None
    title = store.get(conv.id).title if store.get(conv.id) else "(borrada)"
    state = controller.story(conv.id).load_state()
    game = {"titulo": title, "partida": conv.id, "modelo": client.model, "codigo": commit(), "opciones": vars(args),
            "protagonista": names[0], "filas": rows, "narraciones": narrations, "capitulos": chapters,
            "elementos": state.get("elementos", []), "contado": state.get("contado", []), "objetivo": state.get("objetivo", ""),
            "mundo": (controller.story(conv.id).load_setup() or {}).get("mundo", {})}
    told = set(game["contado"])
    report = write_report(args, title, rows, narrations, client.model, chapters,
                          [e | {"contado": elements.tell_key(e) in told} for e in game["elementos"]])
    report.with_suffix(".json").write_text(json.dumps(game, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    game["informe"] = str(report)
    print(f"\nInforme: {report}\nLa partida está guardada en Fábula: «{title}».")
    return game


def live_output() -> None:
    """Que lo que se imprime llegue al registro en el momento, también si se redirige a un archivo."""
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except (AttributeError, ValueError):
        pass


def main(argv=None) -> int:
    live_output()
    return 0 if play(parser().parse_args(argv)) else 1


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


def write_report(args, title: str, rows: list[dict], narrations: list[str], model: str, chapters=(), dealt=()):
    from pathlib import Path
    folder = Path(args.carpeta) if getattr(args, "carpeta", "") else config.DATA_DIR / "pruebas"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"prueba-{datetime.now():%Y%m%d-%H%M%S}.md"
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
    trials = [f"{r['n']} {r['prueba']}" for r in rows if r.get("prueba")]
    lines = [f"# Partida de prueba: {title}", "",
             f"Modelo: {model}. Código: {commit()}. Narrador {args.narrador}, intensidad {args.intensidad}, "
             f"ritmo {args.ritmo}, tono {args.tono}. Modo {'libre' if getattr(args, 'libre', False) else 'guiado'}, "
             f"jugador «{getattr(args, 'perfil', 'ronda')}». {len(rows)} turnos, "
             f"{'con' if getattr(args, 'mecanicas', False) else 'sin'} mecánicas.", "",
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
             *(["- Pruebas: " + "; ".join(trials)] if trials else []),
             f"- Tiempo medio por turno: {sum(r['segundos'] for r in rows) // max(len(rows), 1)} s", "",
             "## Turno a turno", "",
             "| Turno | Jugador | Pulso | Longitud | Palabras | Arranque | Paso | Tema |",
             "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        cells = [str(r["n"]), f"{r['tipo']}: {r['jugador'][:80]}", r["pulso"], r["longitud"], str(r["palabras"]),
                 r["arranque"], str(r["paso"]), r["tema"][:60]]
        lines.append("| " + " | ".join(c.replace("|", "/") for c in cells) + " |")
    if getattr(args, "libre", False):  # historia libre: qué elementos entraron y qué dijo cada capítulo
        lines += ["", "## Historia libre", "", "Elementos de la tirada (al final):"]
        lines += [f"- [{'contado' if e['contado'] else 'sin salir'}] (turno de juego {e.get('turno', 0)}) "
                  f"{e.get('nombre') or e.get('clave', '')}" for e in dealt] or ["- ninguno"]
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
