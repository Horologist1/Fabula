"""Criaturas (Miguel, 8 dic): vampiros, hombres lobo, zombis… como tercer grupo de «lo que quieres sí o sí», junto
a personajes y giros. Se combinan con cualquier trama y ambientación (romance con vampiros, supervivencia zombi,
investigación de hombres lobo) y no ocupan el hueco de una carta: son parte del mundo, no de una misión.

El mundo las crea con sus reglas (qué pueden y qué no, sus debilidades, cómo se contagia o se hereda, quién sabe que
existen) y sus bandos, y lo guarda en world["criaturas"], que el narrador recibe cada turno. Los rostros que lo sean
llevan en su aspecto lo que lo delata, y el retrato lo pinta (CREATURE_LOOKS). Si el jugador las nombra en su idea
(«una historia de vampiros»), cuentan aunque no las marque.
Todo es inspiración: cada mundo da su versión."""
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

# «Criaturas sobrenaturales» en las reglas del juego (Miguel, 9 dic): una casilla y, si está marcada, cuáles pueden
# existir (la casilla, desmarcada por defecto; al marcarla, todas). Es un permiso, no un «sí o sí»: lo desmarcado no sale ni como amenaza ni como rostro.
# Son las de arriba más tres grupos amplios, para que la regla cubra todo lo sobrenatural. Lo escrito por el jugador
# (su idea, su elemento) manda, como en el resto del formulario. La fantasía «ninguna» ya lo prohíbe todo.
KINDS = NAMES | {"monstruos": "Monstruos y bestias", "espiritus": "Dioses y espíritus", "pueblos": "Otros pueblos"}
KIND_TEXT = {"monstruos": "monstruos, dragones y bestias mágicas", "espiritus": "dioses, espíritus y ángeles",
             "pueblos": "pueblos no humanos (elfos, enanos, orcos…)"}
NONE_RULE = ("Sin criaturas sobrenaturales: ni monstruos, fantasmas, no muertos, espíritus, dioses ni pueblos no "
             "humanos.")  # corta: ahora va en casi todas las partidas, cada turno (por defecto, desmarcada)
SOME_RULE = "No existen en este mundo (regla del jugador): {names}. Nadie lo es, tampoco una amenaza."


def allowed(setup: dict) -> list[str]:
    """Las criaturas sobrenaturales que pueden existir. Partidas de antes de la casilla («sobrenatural» vacío): todas."""
    if setup.get("sobrenatural") == "no":
        return []
    if setup.get("sobrenatural") != "sí":
        return list(KINDS)
    return [k for k in setup.get("sobrenatural_tipos") or [] if k in KINDS]


def _kind_text(key: str) -> str:
    return KIND_TEXT.get(key) or KINDS[key].lower()


def limit(setup: dict) -> str:
    """La regla de las criaturas que no existen, para el mundo y cada turno; "" si no se ha quitado ninguna (o la
    fantasía «ninguna» ya lo dice). Las que el jugador pidió (wanted) siguen: lo escrito manda."""
    if setup.get("fantasia") == "ninguna":
        return ""
    keep = set(allowed(setup)) | set(wanted(setup)) | {player(setup)}
    gone = [k for k in KINDS if k not in keep]
    if not gone:
        return ""
    if len(gone) == len(KINDS):
        return NONE_RULE
    return SOME_RULE.format(names=", ".join(_kind_text(k) for k in gone))


def other_peoples(setup: dict) -> bool:
    """Si caben otros pueblos (elfos, enanos…) entre los personajes cuando el jugador los pida (world.race_rule)."""
    return "pueblos" in allowed(setup)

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
    # las marcadas «sí o sí», solo si las reglas las permiten (el formulario ya lo impide); las escritas, siempre
    marked, ok = set(setup.get("criaturas") or []), set(allowed(setup))
    return [k for k in chosen if k in ok or k not in marked]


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
    return "" if _fold(text) in ("", "humano", "humana", "otra") else text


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
