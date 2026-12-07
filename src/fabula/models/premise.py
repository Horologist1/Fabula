"""La idea central, antes de crear el mundo (Miguel, 7 dic: «antes de generar el mundo y la quest, debería coger
los elementos y darle una pasada a ver si la propuesta es coherente»).

El creador del mundo recibía todo a la vez (trama y su tipo, ambientación, tono, la idea del jugador, los elementos,
las cartas de la tirada, el romance, cómo empieza) y lo juntaba como podía: salían mundos con piezas que no tenían que
ver entre sí (una corte encantada de silencio y, al lado, «lo que os separa» copiado de la guía del romance).

Ahora, antes, una llamada corta lo junta todo en una IDEA CENTRAL de 2 o 3 frases: de qué va la historia, qué está en
juego y cómo encajan los elementos y las cartas en ella (si algo choca, cómo encaja o queda en segundo plano). Esa
idea va arriba del todo en el prompt del mundo y manda. Se guarda en el mundo («idea_central») y se ve en la
estructura de depuración. Si la llamada falla, el mundo se crea como antes.
"""
from fabula.models.conversation import Message
from fabula.models.narrator_prompt import LANGUAGE

WORDS = 70
TOKENS = 400

PROMPT = """Antes de crear el mundo de una historia interactiva, junta lo que eligió el jugador en una sola idea central coherente.
{choices}
Escribe la idea central en 2 o 3 frases sencillas y concretas (como mucho {words} palabras): de qué va la historia, qué \
está en juego y cómo encajan en ella los elementos y las cartas. Todo tiene que tener que ver con todo: si algo choca \
con lo demás, di cómo encaja o déjalo en segundo plano. Respeta lo que pidió el jugador por encima de las cartas. \
Sin nombres propios (aún no hay mundo), sin metáforas ni frases hechas.
Devuelve solo JSON: {{"idea": "…"}}
{language}"""

SCHEMA = {"type": "object", "properties": {"idea": {"type": "string"}}, "required": ["idea"]}

RULE = ("IDEA CENTRAL (manda sobre todo lo demás: la situación, las amenazas, los rostros, la misión y la meta salen de "
        "ella, y cada elemento y carta encaja en ella): {idea}\n")


def choices(setup: dict, spread: list[dict], seeded: list[str]) -> str:
    """Lo elegido, en líneas: lo que el creador del mundo tendría que juntar."""
    from fabula.models import elements, omens, plots, romance, starts
    from fabula.models.tarot import label
    from fabula.models.world import kinds, romance_wish, wants_romance
    main = plots.main(setup)
    keys = plots.of(setup)
    lines = [f"Tipo de historia: {kinds(setup)}.",
             f"Trama principal: {keys[0]}" + (f" ({main['tipo']})" if main.get("tipo") else "")
             + f", {main['motor']}." + (f" Meta: {main['meta'].replace(' a el ', ' al ')}." if main.get("meta") else "")]
    if len(keys) > 1:
        lines.append("Segunda trama (solo un toque): " + ", ".join(keys[1:]) + ".")
    if setup.get("tono") or setup.get("registro"):
        lines.append(f"Tono: {' · '.join(x for x in (setup.get('registro', ''), setup.get('tono', '')) if x)}.")
    for key, name in (("concepto", "Idea del jugador"), ("situacion", "Cómo quiere el mundo"),
                      ("amenaza_vigente", "El problema que quiere"), ("ideas", "Lo que quiere ver"),
                      ("elemento_propio", "Su elemento propio")):
        if setup.get(key):
            lines.append(f"{name}: {setup[key]}")
    if wants_romance(setup):
        kind = romance.TYPES.get(setup.get("romance_tipo", ""), {}).get("nombre", "")
        lines.append(("Romance" + (f" ({kind})" if kind else "") + (": " + romance_wish(setup) if romance_wish(setup) else "")).rstrip(".") + ".")
    named = [elements.ELEMENTS[k][0] for k in seeded if k in elements.ELEMENTS]
    if named:
        lines.append("Elementos de la historia: " + ", ".join(named) + ".")
    if spread:
        lines.append("Cartas de la tirada: " + "; ".join(
            f"{c['posicion']}{omens.story_hint(c['posicion'], setup)}: {label(c['carta'], c['invertida'])}"
            for c in spread) + ".")
    if setup.get("comienzo_tipo"):
        lines.append(f"Cómo empieza: {starts.name(setup['comienzo_tipo'])}.")
    return "\n".join(lines)


def generate(client, setup: dict, spread: list[dict] = (), seeded: list[str] = ()) -> str:
    """La idea central (texto corto); "" si la llamada falla o no sirve."""
    prompt = PROMPT.format(choices=choices(setup, list(spread), list(seeded)), words=WORDS, language=LANGUAGE)
    try:
        data = client.chat_json([Message("user", prompt)], SCHEMA, temperature=0.6, max_tokens=TOKENS)
    except (OSError, ValueError):
        return ""
    idea = data.get("idea") if isinstance(data, dict) else ""
    if not isinstance(idea, str):
        return ""
    words = " ".join(idea.split()).split(" ")
    return " ".join(words[:WORDS + 20]).strip()


def rule(idea: str) -> str:
    return RULE.format(idea=idea) if idea else ""
