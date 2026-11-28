"""El analista: después de cada turno lee lo narrado y devuelve en JSON qué ha pasado.

No narra. Python usa su respuesta para crear fichas, guardar pensamientos y recuerdos.
Así el narrador solo tiene que contar la historia, sin acordarse de poner etiquetas.
"""
from dataclasses import dataclass

from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE

THOUGHT_WORDS = 25
CHRONICLE_WORDS = 20
NOT_CHARACTERS = {"tu", "tú", "yo", "jugador", "el jugador", "protagonista", "el protagonista", "narrador"}

# Ollama obliga al modelo a responder con esta forma exacta (parámetro "format")
SCHEMA = {
    "type": "object",
    "properties": {
        "presentes": {"type": "array", "items": {
            "type": "object",
            "properties": {"nombre": {"type": "string"}, "quien": {"type": "string"}, "quiere": {"type": "string"}},
            "required": ["nombre", "quien", "quiere"],
        }},
        "pensamiento": {"type": "object", "properties": {
            "tono": {"type": "string", "enum": ["+", "-", "="]}, "texto": {"type": "string"},
        }, "required": ["tono", "texto"]},
        "cronica": {"type": "string"},
        "lugar": {"type": "string"},
        "paso_cumplido": {"type": "boolean"},
    },
    "required": ["presentes", "pensamiento", "cronica", "lugar", "paso_cumplido"],
}

PROMPT = """\
Analizas un turno de una historia interactiva. El jugador es «tú»{player} y nunca cuenta como personaje.

Devuelve solo JSON:
- presentes: cada personaje con nombre propio que aparece en el turno (sin el jugador), con \
quien (quién es, menos de 12 palabras) y quiere (qué desea, si se intuye; si no, "").
- pensamiento: {thought_rule}
- cronica: si ha pasado algo que cambia la relación entre el jugador y algún personaje \
(una promesa, un regalo, una mentira, una pelea, un secreto...), cuéntalo en una frase en segunda persona \
de menos de 15 palabras, nombrando al personaje. Si no, "".
- lugar: dónde termina la escena, en pocas palabras.{places}
- paso_cumplido: {step}
{language}
"""

THOUGHT_RULE = ("lo que {name} piensa para sí sobre el jugador, como si {name} escribiera en su diario: "
                "primera persona («yo»), al jugador lo llama {player_ref}, menos de 20 palabras. "
                "tono: + si el jugador le agrada, - si le desagrada, = si ninguna de las dos.")
# sin ejemplo a propósito: los modelos pequeños lo copiaban palabra por palabra
THOUGHT_REMINDER = ("Pensamiento: escribe lo que piensa {name} de lo que acaba de pasar, "
                    "hablando {name} en primera persona y refiriéndose al jugador como {player_ref}.")
NO_THOUGHT = 'tono "=" y texto "".'


@dataclass
class Analysis:
    present: list[dict]                  # {"nombre", "quien", "quiere"}
    thought: tuple[str, str] | None      # (tono, texto)
    chronicle: str
    place: str = ""
    step_done: bool = False


def _clean_name(value) -> str:
    name = " ".join(str(value).split()).strip(" .,:;«»\"'")[:60]
    return "" if name.lower() in NOT_CHARACTERS else name


def _cut(text, words: int) -> str:
    parts = str(text).split()
    return " ".join(parts[:words]).strip(" «»\"") + ("…" if len(parts) > words else "")


def parse(data: dict, thinker: str | None) -> Analysis:
    """Convierte la respuesta en datos fiables: el modelo puede devolver campos vacíos, raros o de más."""
    present = []
    for item in (data.get("presentes") or [])[:10]:
        if isinstance(item, dict) and (name := _clean_name(item.get("nombre", ""))):
            present.append({"nombre": name, "quien": _cut(item.get("quien", ""), 20),
                            "quiere": _cut(item.get("quiere", ""), 20)})
    thought = None
    raw = data.get("pensamiento") or {}
    if thinker and isinstance(raw, dict) and (text := _cut(raw.get("texto", ""), THOUGHT_WORDS)):
        thought = (raw.get("tono") if raw.get("tono") in ("+", "-", "=") else "=", text)
    place = " ".join(str(data.get("lugar") or "").split())[:60].strip(" .")
    return Analysis(present, thought, _cut(data.get("cronica") or "", CHRONICLE_WORDS), place,
                    data.get("paso_cumplido") is True)


def analyze(client, player_text: str, narration: str, thinker: str | None,
            player_name: str = "", pronouns: str = "", places: list[str] = (), step: str = "") -> Analysis:
    """Lanza OSError si Ollama no responde y ValueError si la respuesta no es JSON."""
    pronoun = {"él": "«él»", "ella": "«ella»", "elle": "«elle»"}.get(pronouns, "«él» o «ella»")
    player_ref = f"{player_name} o {pronoun}" if player_name else pronoun
    rule = THOUGHT_RULE.format(name=thinker, player_ref=player_ref) if thinker else NO_THOUGHT
    known_places = f" Si es uno de estos, escribe su nombre exacto: {', '.join(places)}." if places else ""
    step_rule = (f"true si en este turno ya se ha cumplido este objetivo de la historia: «{step}». Si no, false."
                 if step else "false.")
    system = PROMPT.format(thought_rule=rule, player=f", {player_name}," if player_name else "", places=known_places,
                           step=step_rule, language=LANGUAGE)
    user = f"Acción del jugador:\n{player_text}\n\nNarración:\n{narration}"
    if thinker:  # repetido al final: los modelos pequeños atienden más a lo último que leen
        user += "\n\n" + THOUGHT_REMINDER.format(name=thinker, player_ref=player_ref)
    data = client.chat_json([Message("system", system), Message("user", user)], SCHEMA)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    return parse(data, thinker)


# --- resumen de turnos antiguos ---

SUMMARY_SCHEMA = {"type": "object", "properties": {"resumen": {"type": "string"}}, "required": ["resumen"]}
SUMMARY_PROMPT = """\
Resume estos turnos de una historia interactiva en 2 o 3 frases, en segunda persona («tú»{player}).
Conserva solo lo que importa para seguir la historia: qué hiciste y decidiste, nombres de personajes y lugares, \
promesas, secretos y cómo cambiaron tus relaciones. Sin adornos ni opiniones. Devuelve solo JSON.
{language}
"""
SUMMARY_WORDS = 70


def summarize(client, turns: list[Message], player_name: str = "") -> str:
    """Resume unos turnos en 2-3 frases. Lanza OSError si Ollama falla y ValueError si no responde JSON."""
    text = "\n\n".join(("Jugador: " if m.role == "user" else "Narrador: ") + m.content for m in turns)
    system = SUMMARY_PROMPT.format(player=f", {player_name}" if player_name else "", language=LANGUAGE)
    data = client.chat_json([Message("system", system), Message("user", text)], SUMMARY_SCHEMA, max_tokens=250)
    summary = _cut((data or {}).get("resumen", "") if isinstance(data, dict) else "", SUMMARY_WORDS)
    if not summary:
        raise ValueError("resumen vacío")
    return summary
