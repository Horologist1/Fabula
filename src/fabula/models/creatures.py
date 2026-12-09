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

# «Criaturas sobrenaturales» en las reglas del juego (Miguel, 9 dic): una casilla, desmarcada por defecto, y al
# marcarla un hueco «¿Cuáles?». Vacío: caben todas. Escrito: solo esas, y salen sí o sí (rule). Desmarcada: ninguna.
# Lo que el jugador nombre en su idea o su elemento cuenta igual (manda lo escrito). La fantasía «ninguna» ya lo
# prohíbe todo. Las partidas del primer día guardaron una lista de tipos (sobrenatural_tipos): siguen valiendo.
KINDS = NAMES | {"monstruos": "Monstruos y bestias", "espiritus": "Dioses y espíritus", "pueblos": "Otros pueblos"}
KIND_TEXT = {"monstruos": "monstruos, dragones y bestias mágicas", "espiritus": "dioses, espíritus y ángeles",
             "pueblos": "pueblos no humanos (elfos, enanos, orcos…)"}
NONE_RULE = ("Sin criaturas sobrenaturales: ni monstruos, fantasmas, no muertos, espíritus, dioses ni pueblos no "
             "humanos.")  # corta: va en casi todas las partidas, cada turno (por defecto, desmarcada)
ONLY_RULE = "Criaturas sobrenaturales: solo {names}; ninguna otra."
SOME_RULE = "No existen en este mundo (regla del jugador): {names}. Nadie lo es, tampoco una amenaza."  # las de tipos


def which(setup: dict) -> str:
    """Lo escrito en «¿Cuáles?», con la casilla marcada; "" si nada (caben todas)."""
    return " ".join(str(setup.get("sobrenatural_cuales", "")).split())[:120] if setup.get("sobrenatural") == "sí" else ""


def allowed(setup: dict) -> list[str]:
    """Los tipos de criatura que pueden existir: todos, salvo con la casilla desmarcada (ninguno) o en las partidas
    que guardaron una lista de tipos. Lo escrito en «¿Cuáles?» lo limita limit(), en palabras."""
    if setup.get("sobrenatural") == "no":
        return []
    if setup.get("sobrenatural") != "sí" or not setup.get("sobrenatural_tipos"):
        return list(KINDS)
    return [k for k in setup["sobrenatural_tipos"] if k in KINDS]


def _kind_text(key: str) -> str:
    return KIND_TEXT.get(key) or KINDS[key].lower()


def _named(setup: dict) -> list[str]:
    """Lo que el jugador pidió por su cuenta (en su idea, su elemento o como su personaje), en palabras."""
    own = [CREATURES[k][0].lower() for k in wanted(setup) if k not in _which_keys(setup)]
    you = player(setup)
    return own + ([SINGULAR.get(you, you)] if you else [])


def limit(setup: dict) -> str:
    """La regla de lo sobrenatural que no existe, para el mundo y cada turno; "" si cabe todo (o la fantasía
    «ninguna» ya lo dice). Lo que pidió el jugador por su cuenta (wanted, su personaje) sigue: manda lo escrito."""
    if setup.get("fantasia") == "ninguna":
        return ""
    if own := which(setup):
        return ONLY_RULE.format(names=", ".join([own, *_named(setup)]))
    if setup.get("sobrenatural") == "no":
        named = _named(setup)
        return ONLY_RULE.format(names=", ".join(named)) if named else NONE_RULE
    keep = set(allowed(setup)) | set(wanted(setup)) | {player(setup)}
    gone = [k for k in KINDS if k not in keep]
    return SOME_RULE.format(names=", ".join(_kind_text(k) for k in gone)) if gone else ""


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
    text = _fold(which(setup) + " " + " ".join(str(setup.get(k, "")) for k in ("concepto", "ideas", "situacion", "amenaza_vigente",
                                                           "interes", "elemento_propio", "concepto_jugador",
                                                           "ideas_jugador", "situacion_jugador")))
    for key, (_, words, _, _) in CREATURES.items():
        if key not in chosen and any(re.search(r"\b" + re.escape(_fold(w)), text) for w in words):
            chosen.append(key)
    # las marcadas «sí o sí», solo si las reglas las permiten (el formulario ya lo impide); las escritas, siempre
    marked, ok = set(setup.get("criaturas") or []), set(allowed(setup))
    return [k for k in chosen if k in ok or k not in marked]


def _which_keys(setup: dict) -> list[str]:
    """Las de la lista que salen en lo escrito en «¿Cuáles?»."""
    text = _fold(which(setup))
    return [k for k, (_, words, _, _) in CREATURES.items()
            if text and any(re.search(r"\b" + re.escape(_fold(w)), text) for w in words)]


def rule(setup: dict) -> str:
    """La regla para el creador del mundo; "" sin criaturas pedidas. Lo escrito en «¿Cuáles?» va tal cual (también lo
    que no está en la lista: dragones, sirenas…), con las ideas de las que sí están."""
    keys, own = wanted(setup), which(setup)
    if not keys and not own:
        return ""
    names = ([own] if own else []) + [CREATURES[k][0].lower() for k in keys if k not in _which_keys(setup)]
    ideas = "; ".join(f"{CREATURES[k][0].lower()}: {CREATURES[k][2]}" for k in keys) or "invéntalas para este mundo"
    return RULE.format(names=", ".join(names), ideas=ideas) + "\n"


def line(setup: dict) -> str:
    """Para la idea central (premise.py): qué criaturas pidió el jugador."""
    own, keys = which(setup), [k for k in wanted(setup) if k not in _which_keys(setup)]
    names = ([own] if own else []) + [CREATURES[k][0].lower() for k in keys]
    return ("Criaturas que quiere sí o sí: " + ", ".join(names) + ".") if names else ""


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
