"""Retratos de los personajes (PLAN.md, apartado 10). Python construye el prompt a partir de la ficha y de la
historia; el motor de imágenes (sd-server, ver image_setup.py) solo pinta.

- El prompt va en inglés (el modelo lo entiende mucho mejor); el aspecto y el carácter, en castellano, como los
  escribe la IA.
- La técnica la elige el jugador (si no elige, óleo). La ambientación decide cómo se ve el mundo (ropa, luz, fondo
  borroso detrás): no es lo mismo cyberpunk que cozy. El tipo de historia y el tono, el ánimo de la luz y el color.
- Todos con rasgos armoniosos; tu personaje y el interés romántico, guapos de verdad (si tu personaje es adulto).
  Tu retrato lleva la edad del formulario.
- Semilla al azar cada vez que se pinta: de ella salen encuadre, pose, luz, color, expresión y rasgos de la cara
  (forma, ojos, nariz, pelo y piel, solo los que no diga el aspecto: el aspecto va antes y manda). La expresión sigue a su carácter.
- El género va explícito, según sus pronombres: si el aspecto no lo dejaba claro, una mujer podía salir pintada
  como un hombre.
- Sin el nombre del personaje ni palabras como «carta» o «libro»: el modelo las dibuja. El marco y el nombre los
  pone la página. Con este modelo (CFG 1) las indicaciones negativas no sirven: se describe solo lo que se quiere.
"""
import base64
import json
import random
import re
import sys
import urllib.request

from fabula.models.characters import LOOKS, PRONOUNS, ROLE, SEEMS, Character, same_person
from fabula.models import creatures
from fabula.models.world import COZY_WORDS, DARK_WORDS, is_minor, realistic, story_text

# El prompt va en INGLÉS: el modelo (Z-Image Turbo, con Qwen como lector del texto) entiende mucho mejor el inglés, y
# con un texto largo en castellano se quedaba con lo genérico y todos salían parecidos. Solo el aspecto y el carácter
# del personaje van en castellano, tal como los escribe la IA de la partida (el lector de texto lo entiende).
# Con CFG 1 no hay negativos: se describe solo lo que se quiere.

# El estilo lo elige el jugador (todos salían con el mismo óleo, y hay quien los prefiere en manga o en dibujos
# animados). Cada estilo es solo la técnica. «{f}»: «fantasy », salvo en las historias realistas
ART_STYLES = {
    # sin «terciopelo, bordados, joyas»: vestía a todos de noble medieval, también en cyberpunk (Miguel, 9 dic). La ropa
    # la pone la ambientación
    "óleo": "A {f}character portrait as a traditional oil painting: visible, confident brushstrokes and impasto on "
            "the clothes and background, a carefully modeled semi-realistic face with luminous skin and expressive "
            "eyes, warm glazes of light on the skin and rich, harmonious color.",
    "acuarela": "A {f}character portrait in watercolor: transparent layered washes, colors bleeding softly toward the "
                "edges, the white of the paper left as highlights, visible paper grain, fine ink lines on the features "
                "and a delicate, carefully drawn face.",
    "manga": "A {f}character portrait as a modern anime illustration: clean, confident line art, large detailed eyes "
             "with bright highlights, hair in well-defined locks with soft sheen, smooth gradient shading and a "
             "vibrant, polished finish.",
    # «TV series, not anime»: sin esto salía casi igual que el manga. Ya no está en el formulario (Miguel, 9 dic); se
    # queda para las partidas que lo eligieron
    "dibujos animados": "A {f}character portrait in western TV cartoon style, not anime: big head, simple eyes, "
                        "playful exaggerated proportions, thick outlines and bright flat colors.",
    "cómic": "A {f}character portrait in modern comic book style: bold ink lines of varied weight, hatching and "
             "halftone dots in the shadows, strong contrast between light and shadow, saturated colors, like a "
             "graphic novel panel.",
    # foto de cine en exteriores, no de estudio: el estudio chocaba con el fondo de su mundo
    "fotorrealista": "A {f}character portrait, photorealistic, like a cinematic film still shot on location with an "
                     "85mm lens: natural skin texture, sharp eyes, soft natural light, shallow depth of field and "
                     "subtle film grain.",
    # libro ilustrado clásico, hecho a mano sobre papel (Miguel, 10 dic: «que no tenga NADA de Pixar»; antes decía
    # «like a warm animated film» y «tender, expressive face» y salía en 3D). Solo técnicas, sin nombrar a nadie: con
    # nombres, el modelo copia
    "libro infantil": "A {f}character portrait as a hand-painted page from an old illustrated picture book: loose, "
                      "transparent watercolor washes over fine, slightly irregular pen-and-ink lines, on cream paper "
                      "whose grain and texture show through, soft muted natural colors, simple naturalistic "
                      "proportions and a small, gentle face drawn with a few delicate lines.",
    # para terror, noir o histórico (Miguel, 9 dic). En blanco y negro: sin la paleta de la historia (MONOCHROME)
    "tinta y grabado": "A {f}character portrait as a black and white ink engraving: fine cross-hatching and "
                       "stippling build the shadows, crisp etched lines, strong contrast, aged paper tone, a carefully "
                       "engraved face with expressive eyes. Black ink only, no color.",
}
MONOCHROME = ("tinta y grabado",)  # estilos sin color: la paleta de la historia (MOODS) los pintaba en color
DEFAULT_ART = "óleo"
# Lo que hace atractivo a cualquiera (también a los malos y a los viejos): rasgos armoniosos, buena luz en la cara.
# Antes nada lo pedía y salían caras toscas o desdibujadas
APPEAL = ("Good-looking in their own way, with harmonious, well-proportioned features, expressive eyes and a "
          "carefully rendered face.")
# Tu personaje y el interés romántico, guapos de verdad (adultos: con un protagonista menor, solo APPEAL)
BEAUTY = {"ella": "She is strikingly beautiful, with an elegant face and captivating eyes.",
          "él": "He is strikingly handsome, with a well-defined face and captivating eyes.",
          "elle": "They are strikingly attractive, with an elegant androgynous face and captivating eyes."}
BEAUTY_DEFAULT = "Strikingly attractive, with an elegant face and captivating eyes."
# Con CFG 1 el motor no tiene canal negativo: lo que no se quiere va escrito en el propio prompt, al final
FINISH = {"libro infantil": "Flat two-dimensional artwork made by hand with brush, pen and ink on paper: matte "
                            "pigment, visible brush marks, uneven edges. Not a 3D render, not CGI, no glossy "
                            "highlights, no smooth digital shading, no plastic skin, no oversized eyes."}
# el fondo borroso es desenfoque de cámara (foto o 3D): en el libro infantil, pintado suelto sobre el papel
BACKGROUNDS = {"libro infantil": "Background: {}, sketched loosely in pale watercolor washes on the paper, so the "
                                 "character stands out."}
# lo que en APPEAL y BEAUTY suena a render (caras pulidas, ojos enormes), dicho como dibujo
DRAWN = {"libro infantil": (("carefully rendered face", "face drawn with care"),
                            ("captivating eyes", "gentle, lively eyes"), ("expressive eyes", "lively eyes"),
                            # el brillo mágico y los destellos del cuento de hadas también tiraban al 3D
                            ("soft magical glow", "quiet touches of magic"), (" with soft sparkles", ""))}
HANDS = "Their hands are empty or hold only what their appearance mentions. Just the illustration, without frame or lettering."

# --- la ambientación manda en el aspecto: no es lo mismo cyberpunk que cozy ---
# (palabras de la ambientación o del tipo de historia, cómo se ve ese mundo, qué se ve detrás, borroso)
# El primero que encaje con cada ambientación elegida; como mucho, dos
SETTING_LOOKS = [
    (("cyberpunk",), "Cyberpunk world: neon magenta and cyan light on the face, techwear, synthetic fabrics, "
                     "glowing accents and subtle cybernetic details.", "a rainy neon-lit city street at night"),
    (("ciencia ficc", "espacial", "futur", "galax", "robot"),
     "Science fiction world: sleek technical fabrics, uniforms and flight suits, clean metallic details, cool light.",
     "the interior of a spaceship or a futuristic city"),
    (("postapocal",), "Post-apocalyptic world: patched and layered worn clothes, scavenged gear, dust and scratches, "
                      "harsh sunlight.", "ruins under a hazy sky"),
    (("cuento", "hadas"), "Fairy-tale world: storybook charm, soft magical glow, whimsical details, "
                          "embroidered cloaks and dresses.", "an enchanted forest with soft sparkles"),
    (("fantas", "medieval", "épic"), "Fantasy world: medieval and magical attire, leather, wool, cloaks, embroidered "
                                     "tunics or robes; armor only if they fight.", "an ancient stone hall or a misty forest"),
    (("histór",), "Historical setting: period clothing with fabrics and embroidery of the era.",
     "a period interior with candlelight"),
    (("guerra",), "Wartime setting: military uniforms or practical worn civilian clothes, grit and fatigue.",
     "a smoky battlefield or a field camp"),
    (("instituto", "universidad"), "Modern school or university life: casual contemporary clothes, a youthful "
                                   "everyday look.", "a school corridor or a campus in daylight"),
    (("rural", "pueblo"), "Village and countryside life: practical rustic clothes, wool, linen, sun-kissed skin.",
     "fields and stone houses in golden light"),
    (("urbana", "contempor", "ciudad"), "Contemporary city: modern everyday clothes with personal style.",
     "a city street with soft bokeh lights"),
]
SETTING_DEFAULT = ("Clothes that fit their trade and their world, with cared-for fabrics and details.",
                   "a softly lit room")
# el ánimo de la historia (tipo y tono): solo luz y color
MOODS = {
    "oscuro": "Moody, low-key lighting, deep shadows, muted desaturated colors with a touch of old gold.",
    "cozy": "Warm, gentle, inviting light, soft pastel and honey tones, a cozy feeling.",
    "scifi": "Cool blue, turquoise and silver tones with a subtle metallic sheen.",
    "neutro": "Balanced, harmonious natural colors.",
}
SCIFI_WORDS = ("ciencia ficc", "cyberpunk", "espacial", "futur", "robot", "galax")
COZY_LOOK = ("cozy", "slice of life", "acogedor", "costumbrista")


# las ambientaciones del formulario; cualquier otra la escribió el jugador («Japón feudal fantástico»)
KNOWN_SETTINGS = ("fantasía", "ciencia ficción", "cuento de hadas", "postapocalíptica", "cyberpunk", "histórica",
                  "contemporánea urbana", "pueblo o vida rural", "instituto o universidad", "guerra")
OWN_WORLD_MAX = 220


def own_world(setup: dict) -> str:
    """Lo que el jugador escribió de su mundo: sus ambientaciones propias y «Tu idea del mundo». Partida de Sanae
    (7 dic): «Japón feudal fantástico» se perdía (solo contaban las dos primeras, Fantasía e Histórica) y sin aspecto
    en la ficha salió una pelirroja de capa medieval."""
    parts = [s.strip() for s in setup.get("ambientacion") or [] if s.strip() and s.strip().lower() not in KNOWN_SETTINGS]
    idea = str(setup.get("situacion") or "").strip()
    if idea:
        parts.append(idea)
    parts = [p for i, p in enumerate(parts)  # sin repetir: la ambientación suele estar dentro de la idea
             if not any(p.lower() in q.lower() for j, q in enumerate(parts) if j != i and (len(q) > len(p) or j < i))]
    return _cut("; ".join(p.rstrip(". ") for p in parts), OWN_WORLD_MAX)


def setting_looks(setup: dict) -> list[tuple[str, str]]:
    """[(cómo se ve ese mundo, qué hay detrás)] de cada ambientación elegida (como mucho dos); si no hay ninguna que
    se reconozca, del tipo de historia (una historia cozy, aunque no tenga ambientación)."""
    found = []
    texts = [s.lower() for s in (setup.get("ambientacion") or [])][:2] or [story_text(setup)]
    for text in texts:
        look = next(((look, bg) for words, look, bg in SETTING_LOOKS if any(w in text for w in words)), None)
        if look and look not in found:
            found.append(look)
    if any(w in story_text(setup) for w in COZY_LOOK):
        found.append(("Cozy slice-of-life feel: comfortable knitwear, linen, aprons and scarves in soft colors.",
                      "a warm cottage interior with plants and lamplight"))
    return found[:2] or [SETTING_DEFAULT]


# --- variedad: lo que distingue a cada personaje además de su ficha (el modelo rápido repite cara y composición si
# no se le pide otra). Python elige uno de cada lista con la semilla de esa pintada ---
SHOTS = ["Waist-up portrait", "Chest-up portrait", "Waist-up portrait, slightly off-center",
         "Close chest-up portrait"]
POSES = ["facing the viewer", "turned three-quarters to the left", "turned three-quarters to the right",
         "in profile, looking to the side", "head slightly tilted", "seen slightly from below",
         "looking over the shoulder", "leaning slightly forward"]
LIGHTS = ["warm side light", "rim backlight outlining the hair", "cool light from above", "golden light from below",
          "soft window light", "soft diffuse light", "dramatic chiaroscuro light", "dappled light"]
COLORS = ["crimson", "sage green", "cobalt blue", "golden ochre", "violet", "turquoise", "rust orange", "ash pink",
          "pastel blue", "garnet and gold", "emerald", "plum", "teal and copper", "ivory and black"]
# la expresión: la que pida su carácter; si no dice nada, una al azar (antes, todos «intensos y contenidos»)
EXPRESSIONS = ["a faint confident smile", "a warm open smile", "a thoughtful faraway gaze", "a sly half-smile",
               "a calm, serene look", "a curious look with a raised eyebrow", "a wistful, melancholic look",
               "a playful grin", "a determined, focused look", "a gentle, kind look", "a proud, defiant look",
               "an amused look"]
# rasgos de la cara, solo si el aspecto no los dice (si dice «pelo», «piel»…, manda él)
FACES = ["an oval face", "a heart-shaped face", "a square jaw", "high cheekbones", "a round, soft face",
         "a long, angular face", "a strong chin", "a delicate face"]
# a una mujer, sin mandíbula cuadrada ni mentón fuerte: con eso y sin pelo descrito salía un chico (Halei, 8 dic)
MALE_FACES = ("a square jaw", "a strong chin", "a long, angular face")
FEMALE_FACES = [f for f in FACES if f not in MALE_FACES]
EYES = ["almond-shaped eyes", "large round eyes", "hooded eyes", "upturned eyes", "deep-set eyes",
        "narrow, sharp eyes", "wide-set eyes"]
NOSES = ["a straight nose", "an aquiline nose", "a small upturned nose", "a broad nose", "a freckled nose",
         "a Roman nose"]
HAIRS = ["cut short and wavy", "worn long and straight", "in tight curls", "in a braid", "in a messy undercut",
         "at shoulder length", "tied back in a ponytail", "cropped short", "worn long and wavy", "in a bun"]
HAIR_COLORS = ["black", "dark brown", "chestnut", "auburn", "copper red", "honey blonde", "ash blonde",
               "silver-grey", "platinum"]
SKINS = ["fair skin", "olive skin", "light brown skin", "deep brown skin", "pale freckled skin", "tanned skin",
         "warm golden skin"]
HAIR_WORDS = ("pelo", "cabell", "calv", "rapad", "trenza", "melena", "rizos", "coleta", "moño", "rubi", "pelirroj",
              "moren", "canos", "flequillo")
FACE_WORDS = ("cara", "rostro", "mandíbula", "mentón", "barbilla", "pómulo", "facciones")
EYE_WORDS = ("ojo", "mirada")
NOSE_WORDS = ("nariz",)
SKIN_WORDS = ("piel", "tez", "pecas", "bronce", "pálid", "tostad")


def _pick(items: list, n: int, salt: int) -> str:
    """Un elemento de la lista según la semilla `n` (cada lista con su sal, para que no vayan a la par)."""
    return items[(n // salt) % len(items)] if salt else items[n % len(items)]


# con carácter, la postura la pone él: del sorteo, solo el ángulo de la cámara (una pose «desafiante, por encima del
# hombro» contradecía a un tímido)
ANGLES = POSES[:4]


def variation(n: int, looks: str = "", native: bool = False, pron: str = "", posed: bool = False,
              colored: bool = True) -> str:
    """Encuadre, pose, luz, color y rasgos de la cara según la semilla `n` (los rasgos, solo los que no diga el
    aspecto). `native`: el jugador describió su mundo; el color de pelo y la piel, los de su gente (no al azar).
    `posed`: su carácter ya dice el gesto y la postura; solo se sortea el ángulo."""
    low = looks.lower()
    faces = FEMALE_FACES if pron == "ella" else FACES
    face = [pick for words, pick in ((FACE_WORDS, _pick(faces, n, 3)), (EYE_WORDS, _pick(EYES, n, 11)),
                                     (NOSE_WORDS, _pick(NOSES, n, 17))) if not any(w in low for w in words)]
    if not any(w in low for w in HAIR_WORDS):
        color = "hair in a color common among the people of that world," if native else f"{_pick(HAIR_COLORS, n, 29)} hair"
        face.append(f"{color} {_pick(HAIRS, n, 37)}")
    if native and not any(w in low for w in SKIN_WORDS):
        face.append("skin and features like the people of that world")
    elif not any(w in low for w in SKIN_WORDS):
        face.append(_pick(SKINS, n, 41))
    features = f" Facial features: {', '.join(face)}." if face else ""
    color = f"; dominant color of the clothes: {_pick(COLORS, n, 53)}" if colored else ""  # sin color en blanco y negro
    return f"{_pick(SHOTS, n, 5)}, {_pick(ANGLES if posed else POSES, n, 0)}, {_pick(LIGHTS, n, 7)}{color}.{features}"


def tint(setup: dict) -> str:
    """El ánimo de los retratos de una partida, según su tipo de historia, su tono y su intensidad."""
    text = story_text(setup)
    if any(w in text for w in SCIFI_WORDS):
        return "scifi"
    if any(w in text for w in DARK_WORDS) or setup.get("intensidad") == "intensa":
        return "oscuro"
    return "cozy" if any(w in text for w in COZY_WORDS) else "neutro"


# cuánto puede insinuar la ropa. El modelo pinta a los chicos jóvenes con el pecho al aire y a las chicas con escote:
# «torso cubierto» no bastaba; nombrar las prendas, sí. Nada de palabras del cuerpo (las pinta)
COVERED = ("Dressed in several layers: a shirt, blouse or tunic closed up to the neck, and over it a jacket, vest, "
           "cloak or coat, all fastened.")
INTENSITY_LOOK = {"suave": f"Modest clothing. {COVERED}", "media": COVERED, "intensa": COVERED}
ROMANTIC_LOOK = COVERED + " Confident posture and an intense gaze."
GENDER = {"ella": "a woman", "él": "a man", "elle": "an androgynous non-binary person"}
GENDER_EN = {"ella": "A woman.", "él": "A man.", "elle": "An androgynous non-binary person."}
# lo que la IA escribe a veces en el aspecto y el motor pinta al pie de la letra (con CFG 1 no se puede negar)
BARE = re.compile(r",?\s*\b(sin camisa|con el (pecho|torso) (descubierto|desnudo|al aire)|(pecho|torso) "
                  r"(descubierto|desnudo|al aire)|semidesnud[oa]s?)\b", re.IGNORECASE)
OPEN = re.compile(r"\b(camisa|blusa|chaqueta|túnica|camisola)\s+(abierta|desabrochada|entreabierta)\b", re.IGNORECASE)


# «chaqueta de cuero y vaqueros», sin nada debajo: el modelo pintaba la chaqueta abierta sobre la piel. Si el aspecto
# nombra una prenda de encima y ninguna de debajo, se añade una camisa cerrada (probado con la misma semilla)
OUTER = ("chaqueta", "cazadora", "abrigo", "chaleco", "gabardina", "capa", "levita", "americana", "chupa", "mono ",
         "peto", "manto", "bata")
INNER = ("camisa", "camiseta", "blusa", "jersey", "sudadera", "suéter", "túnica", "jubón", "vestido", "corsé", "polo",
         "top", "armadura", "cota", "uniforme", "hábito", "toga", "body", "cuello alto", "jubón", "kimono", "sari")


# lo que el analista escribe cuando la narración no lo dice («pelo no descrito, ropa no descrita»): fuera, o contaba
# como pelo y ropa dichos y no se sorteaba ninguno (Halei, 8 dic)
UNSAID = re.compile(r"(^|[,;.])\s*[^,;.]*?\b(no descrit[oa]s?|sin describir|no especificad[oa]s?|sin especificar|"
                    r"no se (dice|sabe|menciona))\b[^,;.]*", re.IGNORECASE)


def unsaid(looks: str) -> str:
    """El aspecto sin «pelo no descrito», «ropa no especificada» y parecidos."""
    text = " ".join(UNSAID.sub(r"\1", looks or "").split())
    return re.sub(r"\s*[,;]+\s*(?=[,;.]|$)", "", text).strip(" ,;")


def dressed(looks: str) -> str:
    """El aspecto sin lo que deja el torso al aire: «camisa abierta» → «camisa cerrada»; «sin camisa», fuera; y si
    solo dice una prenda de encima, con una camisa cerrada debajo."""
    looks = " ".join(OPEN.sub(r"\1 cerrada", BARE.sub("", unsaid(looks))).split())
    low = looks.lower() + " "
    if any(w in low for w in OUTER) and not any(w in low for w in INNER):
        looks = looks.rstrip(". ") + ". Debajo, una camisa cerrada hasta el cuello."
    return looks


SIZE, STEPS = (704, 1056), 8  # 2:3 vertical. Z-Image Turbo: 8 pasos y CFG 1 bastan

# si el aspecto ya dice cómo viste, manda él: la regla general del vestuario lo pisaba (al campanero de túnica de
# lana le ponía armadura). La intensidad solo matiza
CLOTHING_WORDS = ("viste", "lleva", "ropa", "túnica", "traje", "abrigo", "chaqueta", "capa", "vestido", "camisa",
                  "sudadera", "uniforme", "mono", "armadura", "cota", "toga", "hábito", "delantal", "chal", "manto",
                  "jubón", "corsé", "pantal", "falda", "botas", "capucha", "bata", "gabardina", "chaleco")


# con un mundo propio, sin prendas de aquí: «camisa, chaqueta o capa» vestía a una dama de Edo de aventurera medieval
COVERED_NATIVE = "Dressed in several layers of the clothing typical of that world, closed up to the neck."


def wardrobe(setup: dict, looks: str = "", romantic: bool = False) -> str:
    """La regla del vestuario: la de la ambientación (si el aspecto no dice cómo viste) y la intensidad."""
    intensity = INTENSITY_LOOK.get(setup.get("intensidad"), COVERED)
    if romantic and setup.get("intensidad") == "intensa":
        intensity = ROMANTIC_LOOK
    if own_world(setup):
        intensity = intensity.replace(COVERED, COVERED_NATIVE)
    if any(w in looks.lower() for w in CLOTHING_WORDS):  # lo que no diga el aspecto lo rellenaba con sus clichés
        return f"Clothes as their appearance says. {intensity}"
    return intensity


def age_words(age: str) -> str:
    """La edad del formulario («18 a 25 años», «más de 65 años», «40») en inglés, para el retrato."""
    nums = [int(x) for x in re.findall(r"\d+", age or "")]
    if not nums:
        return ""
    if "más" in age.lower() or "mas " in age.lower():
        return f"over {nums[0]} years old, elderly"
    low = nums[0]
    span = f"{nums[0]} to {nums[1]}" if len(nums) > 1 else str(nums[0])
    stage = ("a teenager" if low < 18 else "a young adult" if low < 25 else "an adult" if low < 50
             else "a mature adult")
    return f"{stage}, about {span} years old"


def subject(character: Character, setup: dict) -> str:
    """«The character is a woman, a young adult, about 18 to 25 years old. She is strikingly beautiful…»."""
    pron = character.sections.get(PRONOUNS, "")
    hero = bool(setup.get("nombre")) and same_person(character.name, setup["nombre"])
    romantic = "interés romántico" in character.sections.get(ROLE, "")
    who = GENDER.get(pron, "")
    if hero:  # tu edad, la del formulario: la ficha a veces no la decía y salías con otra
        who = ", ".join(filter(None, [who, age_words(str(setup.get("edad", "")))]))
    parts = [f"The character is {who}." if who else ""]
    if (hero or romantic) and not is_minor(setup):
        parts.append(BEAUTY.get(pron, BEAUTY_DEFAULT))
    else:
        parts.append(APPEAL)
    return " ".join(filter(None, parts))


PERSONALITY_MAX = 220


def personality(character: Character, looks: str = "") -> str:
    """Su carácter (la descripción de arriba de la ficha) y lo que aparenta, para la expresión y la postura del
    retrato; vacío si no hay o si la descripción es el propio aspecto."""
    who = character.description.strip().rstrip(".")
    who = "" if not who or who == looks.strip().rstrip(".") else who
    seems = character.sections.get(SEEMS, "").strip().rstrip(".")
    return _cut("; ".join(filter(None, [who, f"what they show to others: {seems}" if seems else ""])), PERSONALITY_MAX)


def prompt(character: Character, setup: dict, seed_value: int = 0) -> str:
    """El prompt del motor local, en inglés: estilo, mundo, ánimo, encuadre y rasgos, quién es y cómo viste."""
    n = seed_value
    looks = dressed(character.sections.get(LOOKS, "") or character.description)
    chosen = (setup.get("estilo_retratos") or "").strip()
    custom = chosen not in ("", *ART_STYLES) or chosen in MONOCHROME  # su estilo o sin color: sin paleta nuestra
    worlds = setting_looks(setup)
    world = own_world(setup)  # el mundo que escribió el jugador manda sobre el genérico (la fantasía medieval)
    setting = (f"Their world, described by the player in Spanish; their looks, clothes and background belong to it: "
               f"{world}." if world else " ".join(look for look, _ in worlds))
    background = "a place from that world" if world else worlds[0][1]
    # el carácter decide la expresión, el gesto y la postura (Miguel, 8 dic: «las imágenes deberían estar basadas en
    # descripciones y personalidad»); antes iba con una expresión sorteada «for instance…» que a menudo lo contradecía
    mind = personality(character, looks)
    expression = (f"Their facial expression, gesture and posture clearly show their personality (in Spanish): "
                  f"{mind}." if mind else f"Expression: {_pick(EXPRESSIONS, n, 13)}.")
    text = " ".join(filter(None, [
        # el aspecto de la ficha, antes que lo sorteado: lo que dice tu descripción es lo que tiene que salir
        art_style(setup), subject(character, setup),
        # sin aspecto en la ficha (tu personaje, si no lo escribiste), lo que es: no es su aspecto
        (f"Appearance (in Spanish), follow it closely: {looks.rstrip('. ')}." if character.sections.get(LOOKS) else
         f"Who they are (in Spanish): {looks.rstrip('. ')}." if looks else ""),
        expression, variation(n, looks, native=bool(world), pron=character.sections.get(PRONOUNS, ""), posed=bool(mind),
                  colored=chosen not in MONOCHROME),
        setting, "" if custom else MOODS[tint(setup)],
        wardrobe(setup, looks, "interés romántico" in character.sections.get(ROLE, "")),
        # una criatura (creatures.py): el detalle que la delata; tú, si lo eres, aunque tu ficha no lo diga
        creatures.look(setup, f"{looks} {mind} {character.sections.get(ROLE, '')}",
                       setup.get("criatura", "") if setup.get("nombre") and same_person(character.name, setup["nombre"]) else ""),
        BACKGROUNDS.get(chosen, "Background: {}, softly blurred and painterly, so the character stands out.").format(
            background), HANDS,
        GENDER_EN.get(character.sections.get(PRONOUNS, ""), ""),  # el género, otra vez al final: si no, se perdía
        FINISH.get(chosen, "")]))
    for said, drawn in DRAWN.get(chosen, ()):
        text = text.replace(said, drawn)
    return text


FANTASY_LOOKS = ("Fantasy world", "Fairy-tale world")


def _fantasy(setup: dict, es: bool = False) -> str:
    """«fantasy », salvo en las historias realistas (Madrid no es Eldoria) y en las ambientaciones que no son de
    fantasía (un retrato cyberpunk o de guerra no es «de fantasía»)."""
    if realistic(setup):
        return ""
    looks = [look for look, bg in setting_looks(setup) if (look, bg) != SETTING_DEFAULT and not look.startswith("Cozy")]
    if looks and not any(look.startswith(FANTASY_LOOKS) for look in looks):
        return ""
    return "fantasy "


def art_style(setup: dict) -> str:
    """La técnica del retrato: la elegida en el formulario, la escrita por el jugador o el óleo de siempre."""
    chosen = (setup.get("estilo_retratos") or "").strip()
    if not chosen or chosen in ART_STYLES:
        return ART_STYLES[chosen or DEFAULT_ART].format(f=_fantasy(setup))
    # «it rules the colors»: con «grabado en blanco y negro», la paleta de la historia lo pintaba en color
    return (f"A {_fantasy(setup)}character portrait in this style: {chosen.rstrip('.')}. The style rules the colors "
            "and the palette.")


STYLE = art_style({})  # el de siempre


def new_seed(rng=random) -> int:
    """Una semilla al azar para una pintada: de ella salen la cara y la composición."""
    return rng.randrange(2 ** 31)


IMAGE_TIMEOUT = 180  # segundos por retrato: con 600, un motor atascado dejaba la partida esperando diez minutos


class ImageClient:
    """Habla con sd-server por HTTP (su API compatible con la de Stable Diffusion WebUI)."""

    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")

    def generate(self, text: str, seed_value: int) -> bytes:
        """PNG del retrato. Lanza OSError si el motor no responde y ValueError si no devuelve una imagen."""
        body = {"prompt": text, "width": SIZE[0], "height": SIZE[1], "steps": STEPS, "cfg_scale": 1.0,
                "seed": seed_value}
        req = urllib.request.Request(self.base_url + "/sdapi/v1/txt2img", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=IMAGE_TIMEOUT) as r:
            images = json.loads(r.read()).get("images") or []
        if not images:
            raise ValueError("el motor de imágenes no ha devuelto ninguna imagen")
        return base64.b64decode(images[0])


# --- Retratos en internet (Infomaniak, FLUX) ---
# Su API solo admite 400 caracteres y FLUX entiende mejor el inglés: el mismo estilo, condensado y en inglés, y el
# aspecto del personaje lo traduce la IA de texto. Las listas van en el mismo orden que POSES, LIGHTS y COLORS:
# así cada personaje tiene la misma composición que tendría con el motor local.
API_PROMPT_MAX = 400
# sin «no text»: con FLUX, nombrar las letras las hacía salir; un fondo «limpio y vacío» funciona mejor
ART_STYLES_EN = {  # los mismos estilos, cortos y en inglés para FLUX ({f}: «fantasy », salvo en las realistas)
    "óleo": "Waist-up {f}portrait, traditional oil painting, visible brushstrokes and impasto, luminous skin, rich color",
    "acuarela": "Waist-up {f}portrait, watercolor, transparent layered washes bleeding at the edges, paper grain, fine ink lines",
    "manga": "Waist-up {f}portrait, modern anime illustration, clean line art, detailed eyes with highlights, soft gradient shading",
    "dibujos animados": "Waist-up {f}portrait, western TV cartoon style (not anime), big head, simple eyes, "
                        "exaggerated proportions, bold outlines, flat bright colors",
    "cómic": "Waist-up {f}portrait, modern comic book, bold ink of varied weight, hatching, halftone, strong contrast",
    "fotorrealista": "Waist-up {f}portrait, photorealistic cinematic film still, 85mm, natural skin, soft natural light, film grain",
    "libro infantil": "Waist-up {f}portrait, hand-painted old picture book page, loose watercolor washes over fine pen "
                      "and ink, textured cream paper, muted natural colors, flat 2D, not 3D or CGI",
    "tinta y grabado": "Waist-up {f}portrait, black and white ink engraving, fine cross-hatching, stippling, strong "
                       "contrast, aged paper",
}
BACKGROUND_EN = ", clean plain single-color background, empty and smooth."
# en el libro infantil, «smooth» lo dejaba liso de render: el papel, con un par de aguadas
BACKGROUNDS_EN = {"libro infantil": ", plain cream paper background with a few light watercolor washes."}


def art_style_en(setup: dict) -> str:
    chosen = (setup.get("estilo_retratos") or "").strip()
    if not chosen or chosen in ART_STYLES_EN:
        return (ART_STYLES_EN[chosen or DEFAULT_ART].format(f=_fantasy(setup, False))
                + BACKGROUNDS_EN.get(chosen, BACKGROUND_EN))
    # escrito por el jugador: va tal cual (FLUX entiende algo de castellano), recortado para no comerse el aspecto
    return f"Waist-up {_fantasy(setup, False)}portrait in this style: {_cut(chosen, 80)}" + BACKGROUND_EN
TINTS_EN = {"oscuro": "Muted dark palette.", "cozy": "Warm pastel palette.", "scifi": "Cool blue and silver palette.",
            "neutro": "Earthy harmonious palette."}
POSES_EN, LIGHTS_EN, COLORS_EN = POSES, LIGHTS, COLORS  # los mismos que en local: misma composición
# como con el motor local: FLUX, sin esto, ponía escotes a cualquier personaje femenino
CLOTHES_EN = "Fully clothed in layers: buttoned shirt, high neckline, jacket or coat; chest covered."
ROMANTIC_EN = CLOTHES_EN + " Confident pose."  # como en el local: sin «neckline», que lo pintaba


def short_prompt(character: Character, setup: dict, seed_value: int = 0, translate=None) -> str:
    """El prompt para la API (como mucho API_PROMPT_MAX caracteres). `translate(looks, who, ropa, sitio)` devuelve
    el aspecto en inglés; si no hay o falla, va el aspecto tal cual (en castellano, recortado)."""
    n = seed_value
    romantic = "interés romántico" in character.sections.get(ROLE, "") and setup.get("intensidad") == "intensa"
    mono = (setup.get("estilo_retratos") or "").strip() in MONOCHROME
    head = " ".join(filter(None, [art_style_en(setup), "" if mono else TINTS_EN[tint(setup)],
                     f"{POSES_EN[n % len(POSES_EN)]}, {LIGHTS_EN[n // 7 % len(LIGHTS_EN)]}"
                     + ("." if mono else f", {COLORS_EN[n // 53 % len(COLORS_EN)]} tones."),
                     (f"World: {_cut(own_world(setup), 90)}." if own_world(setup) else
                      ", ".join(look.split(":")[0] for look, _ in setting_looks(setup)) + "."),
                     (ROMANTIC_EN if romantic else CLOTHES_EN).replace(  # con mundo propio, su ropa
                         "buttoned shirt, high neckline, jacket or coat", "clothes of that world, high neckline")
                     if own_world(setup) else ROMANTIC_EN if romantic else CLOTHES_EN,
                     _cut(creatures.look(setup, f"{character.description} {character.sections.get(LOOKS, '')} "
                                         f"{character.sections.get(ROLE, '')}", setup.get("criatura", "")
                                         if setup.get("nombre") and same_person(character.name, setup["nombre"]) else ""), 160),
                     GENDER_EN.get(character.sections.get(PRONOUNS, ""), "")])).strip()
    room = API_PROMPT_MAX - len(head) - 1
    looks = dressed(character.sections.get(LOOKS, "") or character.description)
    who = personality(character, looks)
    text = looks
    if translate:
        try:
            text = translate(looks, who, wardrobe(setup, looks), room)
        except (OSError, ValueError, KeyError, TypeError):
            pass  # mejor un retrato con el aspecto en castellano que ninguno
    return f"{head} {_cut(text, room)}".strip()


def _cut(text: str, room: int) -> str:
    """El texto en `room` caracteres como mucho, sin cortar palabras."""
    text = " ".join(text.split())
    return text if len(text) <= room else text[:room + 1].rsplit(" ", 1)[0].rstrip(",;:")


ENGLISH_SCHEMA = {"type": "object", "properties": {"en": {"type": "string"}}, "required": ["en"]}


def english_looks(ai):
    """Un `translate` para short_prompt que usa la IA de texto (la de la partida)."""
    from fabula.models.conversation import Message  # aquí: este módulo no necesita nada más de la conversación

    def translate(looks: str, who: str, clothes: str, room: int) -> str:
        return ai.chat_json([
            Message("system", "Conviertes la ficha de un personaje en una descripción breve en inglés para un retrato."),
            Message("user", f"Aspecto: {looks}\nCarácter: {who}\nRopa, si el aspecto no la dice: {clothes}\n\n"
                            f"Escribe en inglés, en menos de {room} caracteres, solo su físico, su ropa, y su expresión y postura según su carácter. "
                            "Sin nombres, sin lugar ni escenario, y sin objetos salvo los que diga el aspecto.")],
            ENGLISH_SCHEMA, max_tokens=150)["en"]
    return translate


class CloudPainter:
    """Pinta retratos con la API de imágenes de Infomaniak (FLUX): no hay que descargar nada, pero cada retrato gasta
    créditos y la descripción del personaje sale a internet. Se usa como `painter` de ChatController."""
    MODEL, SIZE = "flux", "1024x1792"  # su tamaño vertical más parecido al 2:3 de la carta

    def __init__(self, text_url: str, key: str, ai):
        from fabula.models.api_client import ApiClient
        # la de texto es …/2/ai/<producto>/openai/v1; la de imágenes, …/1/ai/<producto>/openai
        self.api = ApiClient(text_url.replace("/2/ai/", "/1/ai/").removesuffix("/v1"), key, self.MODEL)
        self.translate = english_looks(ai)

    def prompt(self, character: Character, setup: dict, seed_value: int = 0) -> str:
        return short_prompt(character, setup, seed_value, self.translate)

    def generate(self, text: str, seed_value: int = 0) -> bytes:
        """La imagen (JPEG). La API no admite semilla: al repintar sale otra cara. Lanza OSError o ValueError."""
        body = {"model": self.MODEL, "prompt": text[:API_PROMPT_MAX], "n": 1, "size": self.SIZE,
                "response_format": "b64_json"}
        with self.api._request("/images/generations", body, timeout=120) as resp:
            images = json.load(resp).get("data") or []
        if not images or not images[0].get("b64_json"):
            raise ValueError("Infomaniak no ha devuelto ninguna imagen")
        return base64.b64decode(images[0]["b64_json"])

    def __call__(self, jobs: list, stop=None) -> list:
        """Como image_setup.paint: [(dónde guardarlo, prompt, semilla)] → los que ha pintado."""
        return paint_each(self.generate, jobs, stop)


def paint_each(generate, jobs: list, stop=None) -> list:
    """Pinta los retratos de una tanda uno a uno, con un reintento cada uno. Si alguno falla, sigue con los demás
    (antes, un fallo dejaba sin retrato a todos los que venían detrás) y al final avisa de cuáles no se pintaron.
    El error queda en fabula.log: sin él no había forma de saber qué había pasado.
    `stop()`: si devuelve True, la tanda se corta antes del siguiente retrato (la IA de texto lo necesita: el narrador
    va primero, y los que falten se pintan en la tanda siguiente)."""
    done, failed = [], []
    for path, text, seed_value in jobs:
        if stop and stop():
            break
        path.parent.mkdir(parents=True, exist_ok=True)
        for attempt in (1, 2):
            try:
                path.write_bytes(generate(text, seed_value))
                done.append(path)
                break
            except (OSError, ValueError) as e:
                print(f"Retrato {path.stem}, intento {attempt}: {e}", file=sys.stderr)
                if attempt == 2:
                    failed.append((path.stem, e))
    if failed:
        names = ", ".join(name for name, _ in failed)
        raise OSError(f"no se pudo pintar {names} ({failed[0][1]}); prueba con «Pintar con IA» en su ficha")
    return done


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.portraits
    nela = Character("Nela", "cazadora de ecos orgullosa", {LOOKS: "mujer joven, trenza negra, capa verde"})
    dark = {"generos": ["Fantasía oscura"], "intensidad": "intensa"}
    print(prompt(nela, dark, new_seed()))
