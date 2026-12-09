"""Criaturas (Miguel, 8 dic): vampiros, hombres lobo, zombis… como tercer grupo de «lo que quieres sí o sí», junto
a personajes y giros. Se combinan con cualquier trama y ambientación (romance con vampiros, supervivencia zombi,
investigación de hombres lobo) y no ocupan el hueco de una carta: son parte del mundo, no de una misión.

El mundo las crea con sus reglas (qué pueden y qué no, sus debilidades, cómo se contagia o se hereda, quién sabe que
existen) y sus bandos, y lo guarda en world["criaturas"], que el narrador recibe cada turno. Los rostros que lo sean
llevan en su aspecto lo que lo delata, y el retrato lo pinta (CREATURE_LOOKS). Si el jugador las nombra en su idea
(«una historia de vampiros»), cuentan aunque no las marque.
Todo es inspiración: cada mundo da su versión.

Miguel, 9 dic: sin controles de criaturas en el formulario. Si existen lo decide la fantasía (world.FANTASY) y lo que
escriba el jugador (su idea, «¿Qué más quieres ver?», su elemento), que cuenta aquí como «sí o sí». En «Tu personaje»,
«Qué eres» se escribe (clean)."""
import re
import unicodedata

# clave: (nombre en el formulario, palabras que la delatan en lo que escribe el jugador, ideas de reglas, aspecto en
# inglés para el retrato)
CREATURES = {
    "vampiros": ("Vampiros", ("vampir",),
                 "beben sangre; el sol, la plata, la fe o una invitación les ponen límites; viejos linajes y recién convertidos",
                 "pale skin, subtly sharp canines and an unsettling, ageless stillness"),
    "lobos": ("Hombres lobo", ("hombre lobo", "hombres lobo", "lobisom", "licántrop", "licantrop", "mujer lobo", "mujeres lobo"),
              "la luna manda; manadas con jerarquía; la mordedura contagia; la plata hiere",
              "amber eyes, a wild, restless look and a hint of something feral"),
    "zombis": ("Zombis", ("zombi", "zombie", "muertos vivientes", "no muertos"),
               "el contagio (mordisco, aire o agua) y cuánto tarda; qué los atrae y qué los frena; los vivos se pelean entre sí",
               "gaunt, weathered survivor look"),
    "fantasmas": ("Fantasmas", ("fantasma", "espectro", "aparecid"),
                  "atados a un lugar, a un objeto o a algo sin cerrar; quién puede verlos u oírlos; qué los calma o los ancla",
                  "translucent, faintly luminous, with a cold, misty glow"),
    "brujas": ("Brujas y brujos", ("bruja", "brujo", "hechicer", "aquelarre"),
               "su magia tiene un precio; aquelarres y linajes; quién las persigue y quién acude a ellas a escondidas",
               "small charms and herbs about them, ink-stained fingers"),
    "hadas": ("Hadas", ("hada", "duende", "feérico", "feerico", "pueblo de las colinas"),
              "no mienten pero engañan; los tratos y los nombres atan; el hierro les quema; su tiempo corre distinto",
              "otherworldly, delicately pointed ears and eyes with an unusual sheen"),
    "demonios": ("Demonios", ("demonio", "diablo", "endemoniad", "poseíd"),
                 "pactos con letra pequeña; posesión; qué los invoca y qué los expulsa",
                 "eyes with a faint ember glow, an elegant, unsettling charm"),
    "cambiaformas": ("Cambiaformas", ("cambiaformas", "cambia de forma", "selkie", "nahual", "kitsune"),
                     "un animal o una forma prestada; qué les obliga a cambiar; quién conoce su secreto",
                     "something of an animal in their eyes and posture"),
}
NAMES = {key: value[0] for key, value in CREATURES.items()}  # para el formulario (lo inyecta web.index)

RULE = ("CRIATURAS que el jugador quiere sí o sí: {names}. Existen en este mundo, sea cual sea la fantasía elegida, y "
        "pesan en la trama, en las amenazas y en al menos uno de los rostros (que puede serlo, o cazarlas, o "
        "protegerlas). En criaturas, sus reglas aquí, en 2 o 3 frases: qué pueden y qué no, su debilidad, cómo se "
        "contagia o se hereda, quién sabe que existen y qué bandos hay. Ideas, solo de inspiración: {ideas}. Si un "
        "rostro lo es, que su aspecto lo deje ver sin decirlo (un detalle).")


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn")


def wanted(setup: dict) -> list[str]:
    """Las criaturas de la partida: las marcadas y las que el jugador nombra en su idea, concepto o mundo."""
    chosen = [k for k in setup.get("criaturas") or [] if k in CREATURES]
    text = _fold(" ".join(str(setup.get(k, "")) for k in ("concepto", "ideas", "situacion", "amenaza_vigente",
                                                           "interes", "elemento_propio", "concepto_jugador",
                                                           "ideas_jugador", "situacion_jugador")))
    for key, (_, words, _, _) in CREATURES.items():
        if key not in chosen and any(re.search(r"\b" + re.escape(_fold(w)), text) for w in words):
            chosen.append(key)
    return chosen


def rule(setup: dict) -> str:
    """La regla para el creador del mundo; "" sin criaturas."""
    keys = wanted(setup)
    if not keys:
        return ""
    return RULE.format(names=", ".join(CREATURES[k][0].lower() for k in keys),
                       ideas="; ".join(f"{CREATURES[k][0].lower()}: {CREATURES[k][2]}" for k in keys)) + "\n"


def line(setup: dict) -> str:
    """Para la idea central (premise.py): qué criaturas pidió el jugador."""
    keys = wanted(setup)
    return ("Criaturas que quiere sí o sí: " + ", ".join(CREATURES[k][0].lower() for k in keys) + ".") if keys else ""


PLAYER_RULE = ("El protagonista es {what} ({ideas}; en este mundo, con sus reglas). Lo vive desde dentro: sus "
               "poderes, sus límites y sus debilidades pesan en lo que puede hacer. Los demás no lo saben salvo que se lo "
               "cuente, lo diga su ficha o lo descubran; cada bando le trata según lo que sepa.")
SINGULAR = {"vampiros": "un vampiro", "lobos": "un hombre lobo", "zombis": "un infectado que aún conserva la "
            "conciencia", "fantasmas": "un fantasma", "brujas": "brujo o bruja", "hadas": "un hada",
            "demonios": "un demonio", "cambiaformas": "un cambiaformas"}


OWN_IDEAS = "lo que sea en este mundo: sus poderes, sus límites y lo que la delata"  # una escrita por el jugador


def clean(text: str) -> str:
    """Lo que eres, tal cual se guarda: la clave de una de la lista o lo escrito en «Otra», en una línea."""
    text = " ".join(str(text or "").split())[:60]
    if _fold(text) in ("", "humano", "humana", "otra"):
        return ""
    # el nombre de una de la lista («Vampiros», «un vampiro»): su clave, con sus ideas y su aspecto en el retrato
    for key in CREATURES:
        if _fold(text) in (key, _fold(NAMES[key]), _fold(SINGULAR[key])):
            return key
    return text


def player(setup: dict) -> str:
    """La criatura que es el protagonista («criatura» en «Tu personaje»): una clave de CREATURES o lo que escribió
    (Miguel, 9 dic: «un hueco para escribir»); "" si es humano."""
    return clean(setup.get("criatura", ""))


def player_rule(setup: dict) -> str:
    """Para el narrador y el creador del mundo: qué es el protagonista; "" si es humano."""
    key = player(setup)
    if key in CREATURES:
        return PLAYER_RULE.format(what=SINGULAR[key], ideas=CREATURES[key][2])
    return PLAYER_RULE.format(what=key, ideas=OWN_IDEAS) if key else ""


def look(setup: dict, text: str, key: str = "") -> str:
    """El aspecto de criatura para el retrato: la de `key` (el protagonista) o, si quien se pinta lo es (lo dice su
    ficha), la que diga; "" si no."""
    if key in CREATURES:
        return f"They are one of the {name_en(key)} of this world: {CREATURES[key][3]}, still attractive and clearly a person."
    if key := clean(key):  # una escrita por el jugador: tal cual, que el modelo de imagen la entienda como pueda
        return f"They are not human but {key}: one subtle detail in their look hints at it, still clearly a person."
    low = _fold(text)
    for key in wanted(setup):
        name, words, _, en = CREATURES[key]
        if any(re.search(r"\b" + re.escape(_fold(w)), low) for w in words):
            return f"They are one of the {name_en(key)} of this world: {en}, still attractive and clearly a person."
    return ""


NAMES_EN = {"vampiros": "vampires", "lobos": "werewolves", "zombis": "infected", "fantasmas": "ghosts",
            "brujas": "witches", "hadas": "fae", "demonios": "demons", "cambiaformas": "shapeshifters"}


def name_en(key: str) -> str:
    return NAMES_EN.get(key, key)
