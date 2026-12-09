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
import json
from pathlib import Path

from fabula.models import files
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
    from fabula.models.world import nuance_lines, WRITTEN_RULE
    lines += nuance_lines(setup)
    from fabula.models.condense import full  # lo escrito, entero aunque se haya resumido: aquí cabe y no se pierde nada
    if full(setup, "tono") or setup.get("registro"):
        lines.append(f"Tono: {' · '.join(x for x in (setup.get('registro', ''), full(setup, 'tono')) if x)}.")
    for key, name in (("concepto", "Idea del jugador"), ("situacion", "Cómo quiere el mundo"),
                      ("amenaza_vigente", "El problema que quiere"), ("ideas", "Lo que quiere ver"),
                      ("elemento_propio", "Su elemento propio")):
        if full(setup, key):
            lines.append(f"{name}: {full(setup, key)}")
    if wants_romance(setup):
        kind = romance.TYPES.get(setup.get("romance_tipo", ""), {}).get("nombre", "")
        lines.append(("Romance" + (f" ({kind})" if kind else "") + (": " + romance_wish(setup) if romance_wish(setup) else "")).rstrip(".") + ".")
    from fabula.models import creatures
    if beings := creatures.line(setup):
        lines.append(beings)
    named = [elements.ELEMENTS[k][0] for k in seeded if k in elements.ELEMENTS]
    if named:
        lines.append("Elementos de la historia: " + ", ".join(named) + ".")
    if spread:
        lines.append("Cartas de la tirada: " + "; ".join(
            f"{c['posicion']}{omens.story_hint(c['posicion'], setup)}: {label(c['carta'], c['invertida'])}"
            for c in spread) + ".")
    if setup.get("comienzo_tipo"):
        lines.append(f"Cómo empieza: {starts.name(setup['comienzo_tipo'])}.")
    lines.append(WRITTEN_RULE)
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


# El primer repaso (Miguel, 9 dic: «input del mundo, check, nombres, input del PJ, hacemos la historia»): la idea
# central se escribe ANTES de «Tu personaje», sin él, y de paso el nombre del mundo y su estilo de nombres. Así los
# nombres que te sugiere «Tu personaje» ya suenan al mundo, y el mundo entero se crea después, con tu personaje
BASE_FILE = "base.json"
BASE_WORDS = 35
BASE_TOKENS = 600

BASE_PROMPT = """Antes de crear el mundo de una historia interactiva, junta lo que eligió el jugador en una sola idea central coherente.
{choices}
El protagonista lo crea el jugador después: no digas quién es, a qué se dedica ni de dónde viene.
- idea: 2 o 3 frases sencillas y concretas (como mucho {words} palabras): de qué va la historia, qué está en juego y cómo encajan en ella los elementos y las cartas. Todo tiene que tener que ver con todo: si algo choca con lo demás, di cómo encaja o déjalo en segundo plano. Respeta lo que pidió el jugador por encima de las cartas. Sin nombres de personas, sin metáforas ni frases hechas.
- nombre: {world_name}
- estilo_nombres: {names_style}
- para_ti: la idea para quien la va a jugar, en 1 frase (como mucho {hook} palabras), sin secretos, traiciones ni giros.
No uses estos nombres: {banned}.
Devuelve solo JSON.
{language}"""

BASE_SCHEMA = {"type": "object", "properties": {k: {"type": "string"} for k in ("idea", "nombre", "estilo_nombres", "para_ti")},
               "required": ["idea", "nombre", "estilo_nombres", "para_ti"]}


def base(client, setup: dict, spread: list[dict] = (), seeded: list[str] = (), used: list[str] = ()) -> dict:
    """{"idea", "nombre", "estilo_nombres", "para_ti"} antes de «Tu personaje». Lanza OSError si la IA falla y
    ValueError si no responde JSON (sin base no se sigue: es el primer paso del mundo)."""
    from fabula.models.world import BANNED_NAMES, names_fields
    names = names_fields(setup)
    prompt = BASE_PROMPT.format(choices=choices(setup, list(spread), list(seeded)), words=WORDS, hook=BASE_WORDS,
                                world_name=names["world_name"], names_style=names["names_style"],
                                banned=", ".join([*BANNED_NAMES, *used]), language=LANGUAGE)
    data = client.chat_json([Message("user", prompt)], BASE_SCHEMA, temperature=0.7, max_tokens=BASE_TOKENS)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    cut = lambda key, n: " ".join(" ".join(str(data.get(key) or "").split()).split(" ")[:n]).strip()
    return {"idea": cut("idea", WORDS + 20), "nombre": cut("nombre", 4).rstrip("."),
            "estilo_nombres": cut("estilo_nombres", 30), "para_ti": cut("para_ti", BASE_WORDS + 15)}


def save_base(folder: Path, found: dict) -> None:
    """Guarda la base en la carpeta de la partida; vacía, la borra (la historia ha cambiado)."""
    path = Path(folder) / BASE_FILE
    if not found:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    files.write_text(path, json.dumps(found, indent=2, ensure_ascii=False))


def load_base(folder: Path) -> dict:
    try:
        data = json.loads((Path(folder) / BASE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) and data.get("idea") else {}


def view(found: dict) -> dict:
    """Lo que el jugador ve de la base, sin la idea central (puede adelantar giros): el nombre y para ti."""
    return {"nombre": found.get("nombre", ""), "para_ti": found.get("para_ti", "")}


def base_rule(found: dict) -> str:
    """Para el creador del mundo: el nombre y el estilo ya decididos en la base."""
    if not found or not found.get("nombre"):
        return ""
    return (f"El mundo ya tiene nombre: «{found['nombre']}» (úsalo en nombre). Estilo de nombres: "
            f"{found.get('estilo_nombres', '')} (cópialo en estilo_nombres y síguelo en todos los nombres).\n")


def rule(idea: str) -> str:
    return RULE.format(idea=idea) if idea else ""


# Después del mundo (Miguel, 8 dic, partida de Halei): la idea central iba en el prompt, pero el mundo salía a su aire
# (la idea era proteger a alguien con tu enemigo como única opción; el mundo, otra cosa). Una llamada corta mira si el
# mundo la sigue; si no, reescribe lo que la cuenta (situación, amenazas, arranque, misión, meta y resumen) en torno a
# ella. De paso escribe el «gancho»: la idea para el jugador, sin secretos, que se ve como «De qué va tu historia».
CHECK_KEYS = ("situacion", "amenaza_vigente", "amenaza_acecho", "arranque", "mision", "objetivo_final", "resumen")
HOOK_WORDS = 45
CHECK_TOKENS = 1400

CHECK_PROMPT = """Este es el mundo recién creado de una historia interactiva. Tiene que seguir esta IDEA CENTRAL: «{idea}»
El protagonista lo creó el jugador y manda: {player}
El mundo:
{world}
1. gancho: en 1 o 2 frases (como mucho {words} palabras), de qué va la historia para quien la va a jugar, hablándole \
de tú: qué está en juego y por qué le toca. Sin desvelar el secreto, lo que acecha ni ningún giro.
2. encaja: ¿la situación, las amenazas, la misión y la meta cuentan esa idea? true si sí; false si la idea se ha quedado \
fuera o de decorado.
3. Solo si encaja es false, reescribe en torno a la idea: situacion (2 frases: cómo está el mundo y qué está en juego), \
amenaza_vigente (1 frase), amenaza_acecho (1 frase), arranque (objetivo, motivo, ubicacion y partida), mision (descripcion y \
rostro), objetivo_final y resumen (2 frases), sin darle al protagonista otro oficio, otro pasado ni otra relación \
con el lugar. Conserva los nombres de los rostros y de los lugares y el secreto; usa \
solo nombres que ya existen. Si encaja es true, no los escribas.
Devuelve solo JSON.
{language}"""


def check(client, data: dict, idea: str, player: str = "") -> tuple[dict, str]:
    """(mundo, gancho): el mundo reescrito en torno a la idea central si no la sigue, y la idea para el jugador.
    Sin idea, o si la llamada falla, el mundo como estaba y sin gancho."""
    if client is None or not idea:
        return data, ""
    from fabula.models.world import ROLES, schema
    props = schema(False)["properties"]
    world = {k: data.get(k) for k in ("nombre", "secreto", *CHECK_KEYS) if data.get(k)}
    world["rostros"] = [f"{p.get('nombre', '')} ({p.get('oficio', '')})" for k in ROLES if isinstance(p := data.get(k), dict)]
    places = data.get("localizaciones") if isinstance(data.get("localizaciones"), list) else []
    world["lugares"] = [p.get("nombre", "") for p in places if isinstance(p, dict)]
    prompt = CHECK_PROMPT.format(idea=idea, player=player or "sin describir", world=json.dumps(world, ensure_ascii=False), words=HOOK_WORDS,
                                 language=LANGUAGE)
    answer = {"type": "object", "properties": {"gancho": {"type": "string"}, "encaja": {"type": "boolean"},
                                               **{k: props[k] for k in CHECK_KEYS}},
              "required": ["gancho", "encaja"]}
    try:
        new = client.chat_json([Message("user", prompt)], answer, temperature=0.5, max_tokens=CHECK_TOKENS)
    except (OSError, ValueError):
        return data, ""
    if not isinstance(new, dict):
        return data, ""
    hook = new.get("gancho") if isinstance(new.get("gancho"), str) else ""
    hook = " ".join(" ".join(hook.split()).split(" ")[:HOOK_WORDS + 15]).strip()
    if new.get("encaja") is False:
        fixed = {k: v for k, v in new.items() if k in CHECK_KEYS and v and type(v) is type(data.get(k, v))}
        data = data | fixed
    return data, hook
