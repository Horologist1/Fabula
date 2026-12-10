"""La historia libre (Miguel, 10 dic, mirando Old Greg's Tavern): la misma partida de siempre (tirada con sus
elementos, idea central, prólogo con el punto de partida y el conflicto), pero sin misiones ni objetivos que
cumplir. El jugador la juega como quiera y la cierra cuando quiera.

- **Elementos:** los de la tirada son los mismos que en una partida guiada, pero no debutan en la misión N: van
  entrando en la historia uno a uno, cada ELEMENT_EVERY turnos de juego (el «turno» de cada elemento, contado desde el
  final del prólogo), sin empujar al protagonista hacia ninguno. Lo lleva la cola de lo que hay que contar
  (TurnPrompt._tell_queue), la misma de las misiones.
- **Capítulos:** cada CHAPTER_TURNS turnos, una pausa como la de entre partes («La historia se está tejiendo…»): la
  IA lee TODA la memoria y escribe el repaso (qué persigue el protagonista, qué pesa, contradicciones y la versión
  que vale) y «Lo que es cierto». Fuera de escena, lo que acecha se acerca al ritmo de la trama y un rostro mueve
  ficha; cuando lo que acecha llega al tope, estalla (un suceso que el jugador no elige) y vuelve a empezar.
- **Cerrar la historia:** dos turnos, el desenlace con lo que más pesa y el clímax de la trama con tu última carta
  (El desenlace); luego el epílogo.

En state.json: "capitulo" (capítulos hechos), "capitulo_turno" (turno del último), "capitulo_repaso" (lo que recibe
el narrador), "cierto" (Lo que es cierto), "estalla" (lo que acecha ha llegado al tope) y "cierre" (0 desenlace, 1
clímax).
"""
from fabula.models import threads
from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE

ELEMENT_EVERY = 4    # turnos de juego entre un elemento de la tirada y el siguiente
CHAPTER_TURNS = 8    # turnos entre un capítulo y el siguiente
REVIEW_WORDS = 150   # largo del repaso del capítulo
CANON_MAX = 14       # «Lo que es cierto»: hechos que el narrador no puede contradecir
# el capítulo espera a que lo que persigues cambie (lo consigues o pasas a otra cosa), hasta CHAPTER_WAIT turnos más:
# en la partida de Ilya cortaba justo delante del conserje, a mitad de la matrícula
CHAPTER_WAIT = 4
GENDER = {"ella": "en femenino (ella)", "él": "en masculino (él)", "elle": "en neutro (elle)"}

GUIDE = ("Historia libre: no hay misión ni objetivo que cumplir. El conflicto de esta historia sigue vivo ({conflict}) "
         "y el mundo reacciona a lo que hace el jugador, con consecuencias; pero la historia va donde él la lleve: no "
         "le empujes hacia nada.")

# para el creador del mundo, en lugar de STORY_CARDS_RULE (world.cards_block): sin «misión N»
CARDS_RULE = ("La tirada de la historia: esta historia es libre, sin misiones ni objetivos; el jugador la juega como "
              "quiera. De toda la tirada sale el mundo: saca de estas cartas cómo está el mundo, el conflicto (las dos "
              "amenazas) y a los rostros (su carácter y su conflicto), sobre todo de las primeras. ")
ELEMENTS_RULE = ("Además, cada carta se convierte en un elemento concreto de ESTA historia, que irá entrando en ella "
                 "por el camino, en orden. En elementos, para cada carta: tipo (persona, lugar, objeto, suceso o "
                 "dilema), nombre (corto y propio de este mundo; si es una persona, mejor uno de los rostros, con su "
                 "nombre exacto; si una carta trae lo mismo que otra anterior, repite su nombre) y que_es (una frase de "
                 "menos de 18 palabras: qué es y qué papel tiene). El hueco dice su papel; la carta, cómo es "
                 "(interprétala de forma concreta y humana, nunca mística, sin nombrarla); cómo juega para el "
                 "protagonista lo dice cada línea. Nada suelto: cada elemento tiene que ver con la idea central y el "
                 "conflicto.\n")

CHAPTER_PROMPT = """Eres el director de una partida de rol narrada en modo libre{player}: no hay misión ni final, la \
historia va donde la lleva el jugador. Termina el capítulo {n}. Lee TODA la memoria de la partida y responde:
- repaso: en un máximo de {words} palabras, en frases claras: qué parece perseguir ahora el protagonista (por lo que \
hace, no por lo que le pidan), dónde está ahora y con quién (lo dice el apartado «Ahora mismo»: no lo deduzcas de \
turnos anteriores), qué hilos, promesas o decisiones pesan más, dónde está y qué quiere cada rostro, y si \
algo se contradice en la memoria (un nombre, un lugar, un hecho), cuál es la versión que vale: la más antigua, \
salvo que el jugador la haya corregido en lo que tiene siempre presente. Cuenta solo lo que pasó en la crónica: lo \
que el mundo tenía preparado y no ha salido aún no ha pasado. Si algo choca de verdad, nómbralo.
- persigue: lo que persigue ahora el protagonista, en una frase de menos de 15 palabras.
- cierto: hasta {canon} hechos ya establecidos en la historia que no pueden contradecirse (quién es quién, cómo se llaman los lugares, relaciones, lo que ya ha pasado), cada uno en menos de 15 palabras. Estos ya eran ciertos: {known_canon}. No los repitas; añade solo los nuevos que importen.
No inventes hechos que no estén en la memoria. {language}

Responde en JSON: {{"repaso": "...", "persigue": "...", "cierto": ["..."]}}"""

IDEAS_PROMPT = """Eres el director de una partida de rol en modo libre (sin misión: el jugador decide adónde va la historia). El jugador pregunta qué podría hacer. Propón tres ideas distintas, como las escribiría él (primera persona, presente, una frase concreta, con el sitio o la persona que hace falta):
- sigue: seguir algo de lo que ha quedado abierto o del conflicto.
- travesura: algo atrevido o divertido que agite la escena.
- pasado: algo que tire de quién es el protagonista o de su pasado.
Que encajen con lo que ya ha pasado, sin desvelar secretos.
Lo que persigue ahora: {goal}
Asuntos abiertos: {open}
Quién es: {player}
Dónde está: {place}. En escena: {present}
Lo último que ha pasado:
{last}
{language}
Responde en JSON: {{"sigue": "...", "travesura": "...", "pasado": "..."}}"""

CLOSE_LINES = (
    "El jugador ha pedido cerrar la historia. Este turno empieza el desenlace: que converja lo que más pesa ({weights}) "
    "y quede planteado el momento decisivo de esta historia ({climax}), sin resolverlo aún.",
    "Clímax del cierre: {climax}. Lo decisivo se resuelve según lo que haga el jugador, con sus consecuencias; que no "
    "quede abierto lo que más pesaba ({weights}).",
)
BURST_LINE = ("Suceso de este turno: lo que acechaba estalla ({threat}). Que pase en escena o llegue la noticia, y que "
              "cambie la situación del protagonista; cómo responde lo decide él.")

_TEXT = {"type": "string"}
_SCHEMA = {"type": "object", "properties": {
    "repaso": _TEXT, "persigue": _TEXT, "cierto": {"type": "array", "items": _TEXT}},
    "required": ["repaso", "persigue", "cierto"]}


def free(setup: dict | None) -> bool:
    """¿Es una partida libre?"""
    return (setup or {}).get("libre") == "sí"


def _cut(text, words: int) -> str:
    parts = " ".join(str(text).split()).strip(" «»\"'").split()
    return " ".join(parts[:words]).rstrip(",;") + ("…" if len(parts) > words else "")


def guide(world: dict) -> str:
    """La guía del paso «Historia libre» (steps.py), con el conflicto de este mundo."""
    conflict = "; ".join(x.rstrip(". ") for x in (world.get("amenaza_vigente", ""), world.get("amenaza_acecho", "")) if x)
    return GUIDE.format(conflict=conflict or "lo que amenaza este mundo")


def schedule(dealt: list[dict], free_step: int = 1) -> list[dict]:
    """Los elementos repartidos como si cada uno tuviera su misión (elements.deal_spread, paso 1, 2…) → todos en el
    paso libre, cada uno con su «turno» de juego: el primero al empezar, y luego uno cada ELEMENT_EVERY."""
    return [e | {"paso": free_step, "turno": (e["paso"] - 1) * ELEMENT_EVERY} for e in dealt]


def chapter_due(state: dict) -> bool:
    """¿Toca cerrar capítulo? Cada CHAPTER_TURNS turnos desde el anterior (o desde el principio), en cuanto lo que
    persigue cambia (state "objetivo_turnos" a 0); si no cambia, a los CHAPTER_TURNS + CHAPTER_WAIT."""
    since = state.get("turno", 0) - state.get("capitulo_turno", 0)
    return since >= CHAPTER_TURNS + CHAPTER_WAIT or (since >= CHAPTER_TURNS and not state.get("objetivo_turnos"))


def chapter(client, text: str, n: int, player: str = "", canon: list[str] = (), pronouns: str = "") -> dict:
    """El repaso del capítulo `n` sobre toda la memoria (`text`, ya ajustada con review.fit). {"repaso", "persigue",
    "cierto"}. Lanza OSError o ValueError si la IA falla."""
    # con su género (partida de Ilya: «El nuevo que se matricula…» de una protagonista)
    who = f"{player}, {GENDER[pronouns]}" if player and pronouns in GENDER else player
    system = CHAPTER_PROMPT.format(player=f" (protagonista: {who})" if who else "", n=n, words=REVIEW_WORDS,
                                   language=LANGUAGE, canon=max(3, CANON_MAX - len(canon)),
                                   known_canon="; ".join(canon) or "ninguno")
    data = client.chat_json([Message("system", system), Message("user", text)], _SCHEMA, temperature=0.4,
                            max_tokens=600)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return {"repaso": _cut(data.get("repaso", ""), REVIEW_WORDS + 20),
            "persigue": _cut(data.get("persigue", ""), 18).rstrip("."),
            "cierto": [_cut(c, 18) for c in data.get("cierto") or [] if isinstance(c, str) and c.strip()]
            if isinstance(data.get("cierto"), list) else []}


def merge_canon(old: list[str], new: list[str]) -> list[str]:
    """Lo que ya era cierto se queda (si algo choca, vale lo más antiguo); lo nuevo se añade sin repetir."""
    seen = {c.lower().rstrip(".…") for c in old}
    out = list(old)
    for c in new:
        key = c.lower().rstrip(".…")
        if key and key not in seen:
            out.append(c)
            seen.add(key)
    return out[:CANON_MAX]


def close_line(state: dict, hilos: dict[str, list[str]], climax: str, ending: str = "") -> str:
    """Lo que recibe el narrador en cada turno de «Cerrar la historia» (state "cierre": 0 desenlace, 1 clímax).
    `climax`: el de la trama principal; `ending`: cómo puede acabar, según tu última carta (El desenlace)."""
    weights = [f"lo que persigue: {state['objetivo'].rstrip('.')}"] if state.get("objetivo") else []
    weights += [threads.text_of(t).rstrip(".") for t in hilos[threads.OPEN]][:3]
    line = CLOSE_LINES[min(state.get("cierre", 0), 1)].format(weights="; ".join(weights[:4]) or "lo vivido",
                                                                 climax=climax.rstrip(". ") or "lo que está en juego")
    return line + (f" Cómo puede acabar: {ending.rstrip('. ')}." if ending else "")


def ideas(client, goal: str, open_items: list[str], player: str, place: str, present: list[str], last: str) -> list[str]:
    """«¿Qué podría hacer?»: tres ideas (seguir algo abierto, una travesura, tirar del pasado). Lanza OSError/ValueError."""
    prompt = IDEAS_PROMPT.format(goal=goal or "aún nada concreto", open="; ".join(open_items) or "ninguno",
                                 player=player or "-", place=place or "-", present=", ".join(present) or "nadie",
                                 last=last or "-", language=LANGUAGE)
    schema = {"type": "object", "properties": {k: _TEXT for k in ("sigue", "travesura", "pasado")},
              "required": ["sigue", "travesura", "pasado"]}
    data = client.chat_json([Message("user", prompt)], schema, temperature=0.7, max_tokens=300)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return [t for t in (_cut(data.get(k, ""), 30).strip('"«» ') for k in ("sigue", "travesura", "pasado")) if t]


def narrator_line(state: dict) -> str:
    """El rumbo en la historia libre: lo que persigue el protagonista, lo que ya es cierto y el repaso del capítulo."""
    parts = []
    if state.get("cierto"):
        parts.append("Ya es cierto en esta historia (no lo contradigas): " + " ".join(
            c if c[-1] in ".!?…" else c + "." for c in state["cierto"]))
    if state.get("objetivo"):
        parts.append(f"Lo que persigue ahora el protagonista (por lo que hace): {state['objetivo'].rstrip('.')}.")
    if state.get("capitulo_repaso"):
        parts.append(f"Repaso del capítulo anterior (lo que vale si algo choca): {state['capitulo_repaso']}")
    return " ".join(parts)


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.libre
    dealt = schedule([{"clave": "carta", "n": 1, "paso": 1}, {"clave": "carta", "n": 2, "paso": 2}])
    assert [(e["paso"], e["turno"]) for e in dealt] == [(1, 0), (1, ELEMENT_EVERY)]
    assert "El puerto se hunde" in guide({"amenaza_vigente": "El puerto se hunde."})
    assert not chapter_due({"turno": CHAPTER_TURNS - 1}) and chapter_due({"turno": CHAPTER_TURNS})
    assert chapter_due({"turno": CHAPTER_TURNS + CHAPTER_WAIT, "objetivo_turnos": 3})
    line = close_line({"cierre": 1, "objetivo": "Salvar a Nela."}, {threads.OPEN: [], threads.CLOSED: []}, "El duelo.", "puede acabar mal")
    assert line.startswith("Clímax del cierre: El duelo") and "Salvar a Nela" in line and "puede acabar mal" in line
    assert merge_canon(["A"], ["a", "B"]) == ["A", "B"]
    print("ok")
