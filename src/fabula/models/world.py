"""Genera el mundo inicial de una historia: una sola llamada al empezar, guardada en historia.md.

Estructura de «máquina de mundo», inspirada en la Máquina del Apocalipsis de Caucho y Cromo (Roberto Alhambra,
Devir) y adaptada a cualquier género: cómo está el mundo, una amenaza vigente y otra al acecho, tres rostros
(quién se aprovecha de la vigente, quién se beneficiaría de la que acecha, quién intenta cambiar las cosas),
el arranque, una misión y tres lugares con su objetivo. Con romance, también un interés romántico.

Para que no salga siempre lo mismo (los modelos pequeños tiran de tópicos):
- Python saca una carta de tarot para cada parte del mundo (la «tirada», ver POSITIONS y tarot.py) y la IA la interpreta;
- se prohíben los nombres y palabras más gastados por las IA (BANNED_NAMES, BANNED_WORDS).
"""
import inspect
import json
import random
import re
import unicodedata
import zlib

from fabula.models.conversation import Message
from fabula.models.feelings import BASE as BASE_FEELINGS
from fabula.models import creatures, elements, persona, omens, plots, romance, rumors, starts
from fabula.models import premise as central  # la idea central antes del mundo (world.premise es otra cosa)
from fabula.models.narrator_prompt import LANGUAGE, NARRATOR_STYLES
from fabula.models.tarot import conflict, label
from fabula.models.ideas import (DEFINER_SEEDS, DEFINER_TONES, EGO_KINDS, ENDING_SEEDS, FEELING_SEEDS, MISSION_SEEDS, OBJECTIVE_VERBS, PLACE_NAME_FORMS, PLACE_SEEDS, PLACE_WORN, SETTING_PLACE_FORMS, SETTING_SEEDS, QUIRK_SEEDS, SECRET_SEEDS, SEEDS, SPEECH_SEEDS, THREAT_SEEDS, _sample, ideas)


BANNED_NAMES = ["Eldoria", "Elara", "Aelar", "Kael", "Lyra", "Seraphina", "Thorne", "Valoria", "Aetheria",
                "Elysia", "Mystara", "Shadowfell", "Vex", "Zephyr", "Luna", "Nyx", "Orion", "Aurora", "Draven",
                # los favoritos de Gemma, que salían en casi todos los mundos
                "Vultum", "Varkas", "Vark", "Vorgas", "Jurn", "Kest", "Grendel", "Orizel", "Valerius", "Malthi",
                # sus mundos empezaban casi siempre por V
                "Vesperia", "Vespera", "Velasca", "Veldar", "Vinea", "Vultis", "Vandris", "Vandina", "Vallis", "Vandri"]

# palabras que los modelos meten en todos los nombres («Bosque de los Susurros», «Torre de las Sombras»)
BANNED_WORDS = ["Sombra", "Sombras", "Susurros", "Oscuridad", "Estrellas", "Luz", "Eterno", "Olvido", "Olvidados",
                "Perdido", "Cristal", "Dragón", "Místico", "Antiguo"]

# Los tres rostros de la «máquina de mundo» (idea inspirada en la Máquina del Apocalipsis de Caucho y Cromo)
# más el interés romántico cuando la historia lleva romance: clave del JSON → su papel en la historia
ROLES = {
    "rostro_aprovecha": "se aprovecha de la amenaza vigente",
    "rostro_acecho": "se beneficiaría de la amenaza al acecho",
    "rostro_cambia": "intenta cambiar las cosas frente a la amenaza vigente",
}
ROMANCE_ROLE = ("interes_romantico", "interés romántico")

# Los tres Definidores del protagonista (PLAN.md, 3.2): clave → etiqueta. Frases sencillas y concretas (las de «dos
# caras» salían rarísimas, Miguel).
# Contexto del protagonista (Miguel: «más general, que simplemente dé contexto a tu personaje»): a qué se dedica, de
# dónde viene y qué quiere en la vida. Las claves (eres/pesa/buscas) y lo guardado en historia.md no cambian
DEFINERS = {"eres": "Quién eres", "pesa": "Tu pasado", "buscas": "Qué quieres"}
# Aptitudes: una por palo, con nombre fijo, y 4 puntos de reparto (0 a 3 en cada una). El jugador puede añadir
# una descripción a cada una (su especialidad: «sobre todo con las manos: forzar cerraduras»)
APTITUDE_POINTS, APTITUDE_MAX = 4, 3
APTITUDE_TOP = 5  # jugando se sube hasta aquí: un punto por misión cumplida (Miguel)
APTITUDES = {"Espadas": "Ingenio", "Bastos": "Vigor", "Copas": "Empatía", "Oros": "Saber"}

# La tirada del mundo: clave del JSON → la pregunta de esa posición (PLAN.md, apartado 2)
POSITIONS = {
    "situacion": "Cómo está el mundo",
    "amenaza_vigente": "Amenaza vigente",
    "amenaza_acecho": "Amenaza al acecho",
    "rostro_aprovecha": "Tu adversario",
    "rostro_acecho": "Quien se beneficiaría de lo que acecha",
    "rostro_cambia": "Quien intenta cambiar las cosas",
    ROMANCE_ROLE[0]: "Interés romántico",
    "mision": "El objetivo de la misión",
    "arranque": "El primer paso",
}

# La aventura sigue las 9Qs (The 9Qs, motor de rol en solitario de John Fiore, CC BY-NC-SA; solo la estructura,
# con nuestras palabras): tres actos de mini-misiones separados por lo que mueve el mundo.
#   Acto I (Q1-Q2): chocas con la amenaza vigente; en la última misión pasa algo extraño.
#   Q3 «enlace»: lo extraño y la amenaza están unidos; asoma la que acecha.
#   Acto II (Q4): ganas terreno; a mitad, Q5 «revelación»: la verdadera cara del adversario.
#   Q6 «crisis»: estalla la amenaza al acecho (el giro de la trama).
#   Acto III (Q7): preparas el golpe final. Q8 clímax. Q9: «Después» y «El mundo cambia».
# Duración → mini-misiones de cada acto. Las partidas sin duración (anteriores a las 9Qs) siguen como antes.
DURATIONS = {"corta": (1, 1, 1), "media": (2, 2, 1), "larga": (3, 5, 2)}  # mundos de antes (forma 1 y 2)
# Forma 3 (Miguel, 7 dic): tantos actos como pide la duración. Corta, un acto (2 misiones, el giro, 1 misión); media,
# dos (2, el giro, 3); larga, tres (3, el enlace, 5 con una revelación, el giro, 2). Sin subtrama ni segunda revelación:
# manda el objetivo final. (misiones antes del enlace, entre el enlace y el giro, después del giro)
ACTS = {"corta": (2, 0, 1), "media": (2, 0, 3), "larga": (3, 5, 2)}


def act_sizes(duration: str, world: dict | None = None) -> tuple[int, int, int]:
    """Las misiones de cada tramo para este mundo: los de forma 3 (o sin mundo aún, al crearlo), ACTS; los de antes,
    DURATIONS (no se pueden mover a mitad de partida)."""
    if world is not None and world.get("forma") != SHAPE_VERSION:
        return DURATIONS.get(duration, (0, 0, 0))
    return ACTS.get(duration, (0, 0, 0))
# el rostro que protagoniza cada mini-misión, por turnos (la última, siempre el adversario)
FACE_ROTATION = ("rostro_cambia", "rostro_acecho", "rostro_aprovecha")


# Cada mundo sortea su forma (idea de Miguel: que haya variación): en qué orden protagonizan los rostros las
# mini-misiones, tras cuántas del acto II llega la revelación y qué se revela. Se guarda en el mundo (shape)
REVELATIONS = {
    "secreto": ("Sale a la luz", "Parte del secreto del mundo sale a la luz y cambia el sentido de lo que el "
                                 "protagonista creía: lo que ha ganado se tambalea."),
    "cercano": ("Nadie es quien parecía", "Alguien cercano al protagonista resulta no ser quien parecía (una lealtad "
                                          "oculta, una mentira, un pasado): lo que ha ganado se tambalea."),
}


# La forma depende también de lo elegido (Miguel: «que se sientan más distintivas»): la duración da los actos (ACTS) y
# la ambientación un momento propio que siempre llega con el giro. Forma 2 (6 dic) añadía subtrama y segunda
# revelación; la 3 (7 dic) las quita: manda el objetivo final. Los mundos de antes siguen con sus pasos
SHAPE_VERSION = "3"


def new_shape(duration: str, rng=random, setup: dict | None = None) -> dict[str, str]:
    """La forma de la aventura de este mundo: {"rotacion": "rostro_…,…", "revelacion_en": "1", "revelacion": clave,
    "forma": "2", y, según lo elegido, "segunda_en"/"segunda_revelacion", "subtrama", "momento_ambiente"}.
    «trama» es la revelación de la plantilla (la verdadera cara del adversario, en la mayoría)."""
    setup = setup or {}
    pick = lambda items: items[rng.randrange(len(items))]  # randrange: el sorteo de los rostros usa choice
    order = list(FACE_ROTATION)
    for i in range(len(order) - 1, 0, -1):  # barajadas
        j = rng.randrange(i + 1)
        order[i], order[j] = order[j], order[i]
    act2 = act_sizes(duration)[1]
    spots = list(range(1, act2)) if act2 >= 3 else list(range(act2 + 1))  # en las largas, ni pegada al enlace ni al giro
    shape = {"rotacion": ",".join(order), "revelacion_en": str(pick(spots)),
             "revelacion": pick(["trama", "trama", *REVELATIONS]), "forma": SHAPE_VERSION}
    plot_keys = [k for k in (setup.get("trama") or []) if isinstance(k, str)]
    if setup.get("romance_tipo") and plot_keys[:1] == ["romance"]:  # su tipo trae su propia revelación (romance.py)
        shape["revelacion"] = "trama"
    elif setup.get("trama_tipo") and shape["revelacion"] != "trama" and rng.randrange(2):  # la del tipo, más a menudo
        shape["revelacion"] = "trama"
    text = " ".join(setup.get("ambientacion") or []).lower()
    moments = [m for word, bag in SETTING_SEEDS.items() if word in text for m in bag.get("momentos", [])]
    if moments:
        shape["momento_ambiente"] = pick(moments)
    # una de las estructuras de la ambientación manda en la forma (antes solo era una idea y la IA la ignoraba),
    # salvo las que repiten la trama o su tipo (un «golpe» de cyberpunk en un thriller de golpe)
    taken = " ".join([*plot_keys[:1], setup.get("trama_tipo", "")]).replace("_", " ")
    frames = [e for word, bag in SETTING_SEEDS.items() if word in text for e in bag.get("estructuras", [])
              if not any(w in e.lower() for w in taken.split() if len(w) > 3)]
    if frames:
        shape["estructura_ambiente"] = pick(frames)
    return shape


def mission_faces(duration: str, rotation: str = "") -> list[str]:
    """La clave del rostro de cada mini-misión de la aventura, en orden (la última, siempre el adversario).
    `rotation`: el orden sorteado para este mundo («rostro_acecho,rostro_cambia,rostro_aprovecha»)."""
    order = [k for k in rotation.split(",") if k in FACE_ROTATION] if rotation else []
    order = order if len(order) == len(FACE_ROTATION) else list(FACE_ROTATION)
    total = sum(DURATIONS.get(duration, ()))
    faces = [order[i % len(order)] for i in range(total)]
    return faces[:-1] + ["rostro_aprovecha"] if faces else []


def face_name(world: dict, roles: dict[str, str], key: str) -> str:
    """El nombre del rostro con esa clave («rostro_cambia»), según su papel en la trama; "" si no está."""
    role = roles.get(key, "")
    return next((r.partition(":")[0].strip() for r in world.get("rostros", []) if role and r.endswith(role)), "")


# palabras que no cuentan al comparar nombres de lugar
PLACE_GLUE = {"el", "la", "los", "las", "lo", "de", "del", "y", "en", "a", "al", "con", "sin", "por", "sobre", "bajo"}


def _place_words(name: str) -> list[str]:
    """Las palabras con peso de un nombre de lugar («La Casa de las Piedras» → Casa, Piedras), sin números ni artículos."""
    return [w for w in re.findall(r"[^\W\d_]+", name) if w.lower() not in PLACE_GLUE and len(w) > 2]


def worn_words(used: list[str], setup: dict | None = None, limit: int = 16) -> list[str]:
    """Palabras de lugar gastadas: las de siempre (ideas.PLACE_WORN) y las que se repiten en los nombres de varias
    palabras de las últimas partidas («Barrio Atocha», «Barrio Olmo»… → Barrio). Sin IA. Si el jugador las pide en su
    idea (una taberna, por ejemplo), no cuentan."""
    counts: dict[str, int] = {}
    shown: dict[str, str] = {}
    for name in used:
        words = _place_words(name)
        if len(name.split()) < 2 or not name[:1].isupper():  # solo nombres de lugar compuestos
            continue
        for w in dict.fromkeys(x.lower() for x in words):
            counts[w] = counts.get(w, 0) + 1
        for x in words:
            shown.setdefault(x.lower(), x)
    common = sorted((w for w, c in counts.items() if c >= 2), key=lambda w: -counts[w])
    asked = " ".join(str(v) for k, v in (setup or {}).items() if k in ("concepto", "ideas", "tono", "situacion", "concepto_jugador", "ideas_jugador",
                                                                          "tono_jugador", "situacion_jugador")).lower()
    out = [w for w in dict.fromkeys([*PLACE_WORN, *(shown[w] for w in common)]) if w.lower() not in asked]
    return out[:limit + len(PLACE_WORN)]


def place_forms(setup: dict, count: int, rng=random) -> list[str]:
    """Una forma de nombre para cada lugar: la mitad, si hay, propias de la ambientación; el resto, de las generales.
    Sin repetir mientras haya."""
    text = " ".join(setup.get("ambientacion") or []).lower()
    own = [f for word, forms in SETTING_PLACE_FORMS.items() if word in text for f in forms]
    picked = rng.sample(own, min(len(own), (count + 1) // 2))
    rest = [f for f in PLACE_NAME_FORMS if f not in picked]
    picked += rng.sample(rest, min(len(rest), count - len(picked)))
    while len(picked) < count:  # una aventura muy larga: se repite alguna
        picked.append(rng.choice(PLACE_NAME_FORMS))
    rng.shuffle(picked)
    return picked


def place_names_rule(setup: dict | None = None, count: int = 3, used: list[str] = (), rng=random) -> str:
    """Cómo se llama cada lugar (Miguel, 9 dic: «suenan muy parecidos todos»): una forma sorteada para cada uno, con
    el sonido de la gente del mundo, sin palabras compartidas entre ellos y sin las gastadas."""
    setup = setup or {}
    forms = place_forms(setup, count, rng)
    style = (setup.get("mundo") or {}).get("estilo_nombres", "")
    return (" Nombres de lugar variados entre sí, cada uno con su forma, en orden: "
            + "; ".join(f"el {i + 1}.º, {f}" for i, f in enumerate(forms))
            + ". Que suenen a este mundo, " + (f"como los nombres de su gente ({style})" if style else
                                              "con el mismo estilo que los nombres de su gente")
            + "; ninguno repite una palabra de otro lugar (salvo artículos y preposiciones), ni lleva el nombre de "
              "una ciudad con un añadido (Sur, Centro, Norte). Palabras gastadas que no deben salir en ningún nombre "
              "de lugar: " + ", ".join(worn_words(used, setup)) + ".")


def places_rule(setup: dict, count: int, roles: dict[str, str], new: str = "", start: int = 0,
                plan: list[str] = (), used: list[str] = ()) -> str:
    """Qué lugares pedir: sin duración, 3 para la misión; con duración, uno por mini-misión, cada uno ligado a su rostro."""
    # «descubrir» a secas salía como objetivo (Miguel, partida de Sael: «no tiene sentido»): frase entera, no un verbo
    goals = (f"objetivo (qué hay que conseguir allí, en una frase que se entienda sola: verbo + qué + con quién o dónde, "
             f"de 5 a 14 palabras, nunca un verbo suelto: {RESULT_RULE}; verbos posibles: "
             f"{objectives(plots.main(setup)['objetivos'])})")
    text = (f"{count} lugares{new} para la misión, en orden, con nombre, descripcion (lo que se ve, menos de 15 palabras) "
            f"y {goals}. Cada objetivo es un paso hacia el objetivo final de la aventura (lo acerca, lo desbloquea o "
            "aparta un obstáculo): nada de encargos sueltos. En porque, por qué ese objetivo acerca a la misión, en "
            "menos de 12 palabras y sin desvelar secretos («sin el badajo la campana no suena»). Lugares variados y propios de la ambientación (ideas solo "
            f"como inspiración, adáptalas o inventa otros: {_sample(PLACE_SEEDS, 4)}); nada de tabernas ni posadas de "
            "relleno, salvo que la historia lo pida." + place_names_rule(setup, count, used))
    duration = setup.get("duracion")
    if duration not in DURATIONS:
        return text
    rotation = setup.get("rotacion") or (setup.get("mundo") or {}).get("rotacion", "")
    faces = mission_faces(duration, rotation)[start:start + count]
    _of = lambda slot: "del " + slot[3:] if slot.startswith("el ") else "de " + slot  # no «va de el antagonista»
    cards = omens.mission_lines(setup, start, count, plan)  # y sigue su carta de la tirada (Miguel): su elemento y su plan
    return text + " Cada lugar es una mini-misión que gira en torno a un rostro: " + "; ".join(
        f"el {i + 1}.º, a quien {roles.get(k, k)}" + (f", y va {_of(cards[i])}" if i < len(cards) else "")
        for i, k in enumerate(faces)) + "."


_TEXT = {"type": "string"}
# los pronombres de cada personaje, aparte del aspecto: si el aspecto no lo dejaba claro, el retrato podía salir
# del otro género
PRONOUN_VALUES = ["ella", "él", "elle"]
_PERSON = {"type": "object", "properties": {**{k: _TEXT for k in ("nombre", "edad", "oficio", "contigo", "quien", "habla",
                                                                  "aspecto", "aparenta", "quiere", "oculta", "brujula")},
                                            "pronombres": {"type": "string", "enum": PRONOUN_VALUES}},
           # el aspecto, obligatorio: gemma4:26b lo dejaba vacío, y sin él no hay retrato
           "required": ["nombre", "edad", "oficio", "contigo", "quien", "habla", "aspecto", "aparenta", "quiere", "oculta", "brujula", "pronombres"]}
# el elemento de una carta de la tirada (nueva estructura, elements.py). El modo libre podrá pedir campos de más
STORY_ELEMENT = {"type": "object", "properties": {"tipo": {"type": "string", "enum": list(elements.TYPES)},
                                                  "nombre": _TEXT, "que_es": _TEXT},
                 "required": ["tipo", "nombre", "que_es"]}
_FEELING = {"type": "object", "properties": {"nombre": _TEXT, "oculto": {"type": "boolean"}},
            "required": ["nombre", "oculto"]}


# Qué llevó al mundo a esta situación (Miguel, 7 dic): en Supervivencia y en lo postapocalíptico es muy relevante para
# la historia, así que el mundo lo dice claro (world "causa") y se ve en el paso Mundo y en la pestaña Mundo
CAUSE_RULE = ("- causa: qué llevó al mundo (o a vosotros) a esta situación, en una frase concreta: un desastre, una "
              "guerra, una plaga, un naufragio, un error humano… Que se note en la situación, las amenazas y los lugares.")


def needs_cause(setup: dict) -> bool:
    """¿Este mundo dice qué lo llevó a su situación? Con trama principal Supervivencia o ambientación postapocalíptica."""
    return ((setup.get("trama") or [""])[0] == "supervivencia"
            or any("postapocal" in _fold(str(a)) for a in setup.get("ambientacion") or []))


START_KEYS = ("objetivo", "motivo", "ubicacion", "partida")
# De dónde parte el protagonista (Miguel, 9 dic: «que el prólogo te dé algo más de contexto; si eres un recién llegado,
# si vives aquí, qué estabas haciendo»). El tipo de arranque (starts.py) dice qué tiene que contar sobre todo
PARTIDA_RULE = ("partida: de dónde parte el protagonista, hablándole de tú, en 1 o 2 frases (menos de 35 palabras) y "
                "sin adjetivos que marquen su género: qué relación tiene con ese lugar (vive allí, está de paso, acaba "
                "de llegar, vuelve…), qué estaba haciendo justo antes y por qué está ahí")
PARTIDA_WORDS = 45


def schema(romance: bool, positions: list[str] = (), cause: bool = False, beings: bool = False,
           story: bool = False) -> dict:
    """Forma exacta del JSON. Con romance, se pide además el interés romántico; con tirada, una lectura por carta."""
    props = {
        "nombre": _TEXT, "situacion": _TEXT, "amenaza_vigente": _TEXT, "amenaza_acecho": _TEXT,
        "estilo_nombres": _TEXT,
        **{key: _PERSON for key in ROLES},
        "arranque": {"type": "object", "properties": {k: _TEXT for k in START_KEYS},
                     "required": list(START_KEYS)},
        "mision": {"type": "object", "properties": {"descripcion": _TEXT, "rostro": _TEXT},
                   "required": ["descripcion", "rostro"]},
        "localizaciones": {"type": "array", "items": {"type": "object", "properties": {
            k: _TEXT for k in ("nombre", "descripcion", "objetivo", "porque")},
            "required": ["nombre", "descripcion", "objetivo", "porque"]}},
        "secreto": _TEXT,
        "objetivo_final": _TEXT,
        "resumen": _TEXT,
        "aptitudes": {"type": "object", "properties": {n.lower(): {"type": "integer"} for n in APTITUDES.values()},
                      "required": [n.lower() for n in APTITUDES.values()]},
        "definidores": {"type": "object", "properties": {k: _TEXT for k in DEFINERS}, "required": list(DEFINERS)},
        "sentimientos_propios": {"type": "array", "items": _FEELING},
        "nombres_libres": {"type": "array", "items": _TEXT},
    }
    if romance:
        # el interés romántico es siempre uno de los tres rostros (el que mejor encaje), no una persona aparte;
        # las partidas antiguas, con su ficha propia, se siguen leyendo en parse
        props[ROMANCE_ROLE[0]] = {"type": "string", "enum": list(ROLES)}  # siempre uno de los tres rostros
    if cause:
        props["causa"] = _TEXT
    if beings:  # las criaturas que pidió el jugador, con sus reglas en este mundo (creatures.py)
        props["criaturas"] = _TEXT
    if positions and story:  # nueva estructura: un elemento por carta (elements.py)
        props["elementos"] = {"type": "object", "properties": {k: STORY_ELEMENT for k in positions},
                              "required": list(positions)}
    elif positions:
        props["lecturas"] = {"type": "object", "properties": {k: _TEXT for k in positions}, "required": list(positions)}
    return {"type": "object", "properties": props, "required": list(props)}


# Tope de longitud de las respuestas largas. El JSON del mundo ha crecido (objetivo final, cartas de los actos,
# lecturas, rostros con edad, interés romántico, hasta 10 lugares en una aventura larga) y con 2000 se cortaba a medias:
# «No se pudo crear el mundo; la respuesta se cortó a medias». El prompt ronda los 2500 tokens: con 3500 de respuesta
# sigue cabiendo en los 8192 de contexto de Ollama
WORLD_TOKENS = 3700  # +200 por la brújula de los rostros (6 dic)
# y por cada carta de la tirada nueva, su elemento (auditoría, 9 dic: en la larga son 10 más y el JSON podía cortarse)
ELEMENT_TOKENS = 45
EVENT_TOKENS = 1500  # lugares de los actos siguientes + el gran momento + cierre de la parte (antes 900)

PROMPT = """\
Diseñas el mundo inicial de una historia interactiva. El mundo se define por dos tensiones (la que ya está \
y la que se avecina) y por las personas que se mueven a su alrededor. Original, concreto y con algo en juego desde el principio.
Tipo de historia: {genres}. {tone}
EL TIPO DE HISTORIA MARCA EL TONO Y LA ESCALA, por encima de todo lo demás. {scale}
{plot}
{fantasy}
Concreto y sin grandilocuencia: ni metáforas hechas realidad (lágrimas, esperanza, almas o recuerdos convertidos \
en cosas), {prophecy}ni elegidos. Las amenazas y los rostros tienen motivos humanos, a la escala de la historia.
{cliches}
Protagonista: {player}.
{answers}{core}{cards}
Devuelve solo JSON:
- nombre: {world_name}
- situacion: cómo está el mundo ahora y qué está en juego: qué se pierde si nadie hace nada (2 frases), sin desvelar el secreto ni lo que acecha. No menciones géneros, tono ni al protagonista. Nada de comercio, rutas, escasez, suministros ni deudas, salvo que lo pidan el jugador, la trama o una carta.
- amenaza_vigente: {vigente}, a la escala de la historia (1 frase).
- amenaza_acecho: {acecho} (1 frase).
- estilo_nombres: {names_style}
- rostro_aprovecha (su papel): {rostro_aprovecha}.
- rostro_acecho (su papel): {rostro_acecho}.
- rostro_cambia (su papel): {rostro_cambia}.
{romance}- De cada rostro: nombre de pila con el estilo de nombres y de su género (sus pronombres); edad (en años, un número: «34»); oficio (su lugar en el mundo, en menos de 6 palabras: oficio o posición, sin carácter ni manías: «farera del puerto»); contigo (qué tiene que ver con el protagonista al empezar, en menos de 8 palabras y sin desvelar su papel ni lo que oculta: «te debe un favor», «tu vecina de toda la vida»); quien (quién es y su carácter de verdad: cómo es \
y una manía; menos de 20 palabras; ideas de manías: {quirks}; ninguna repetida entre rostros); {voice_rule}; {looks_rule}; \
aparenta (lo que muestra a los demás, su fachada, que no tiene por qué coincidir con lo que siente); \
quiere; oculta (un secreto suyo o una intención que no confiesa); brujula (lo que aprueba y lo que no soporta en \
los demás, menos de 15 palabras: «aprueba la lealtad y el trabajo duro; no soporta la crueldad ni la cobardía»; \
distinta en cada rostro); pronombres (solo «ella», «él» o «elle»).
- arranque: objetivo, motivo, ubicacion y partida con los que empieza el protagonista. {partida}.{start}
- mision: descripcion de {mision}, y rostro (su nombre).
- localizaciones: {places}
- secreto: una verdad oculta del mundo que el protagonista descubrirá poco a poco (1 frase). Por ejemplo, del tipo: {secrets}.
- objetivo_final: {final}
- resumen: dos frases con esta forma: {resumen}
- aptitudes: puntos de 0 a 3 del protagonista en cada aptitud, que entre las cuatro suman 4, según quién es: ingenio (resolución, inteligencia), vigor (fuerza, agilidad, habilidad manual), empatía (carisma, persuasión, entender a la gente) y saber (conocimientos prácticos, oficio).
- definidores: tres frases sencillas en primera persona, de 4 a 12 palabras, dichas como las diría alguien normal (sin metáforas, paradojas ni frases de póster), sin describir su aspecto: eres (a qué se dedica o qué sabe hacer: «remiendo redes en el puerto»), pesa (algo concreto de su pasado: «dejé a mi hermano en la cárcel») y buscas (lo que quiere conseguir: «comprar una barca propia»). Si el protagonista ya los tiene, cópialos.
- nombres_libres: {spare} nombres de pila de repuesto para la gente que aparezca después, la mitad de mujer y la \
mitad de hombre, cada uno con su género así: «Nela (ella)», «Bram (él)»; con el estilo de nombres y distintos de \
todos los demás de este mundo.
- sentimientos_propios: 1 o 2 sentimientos hacia el protagonista propios de esta historia, además de afinidad, \
confianza, atracción y obsesión (por ejemplo {feelings}): nombre (una palabra en \
minúscula) y oculto (true si es algo que los personajes esconderían).
Los rostros muy distintos entre sí: mezcla géneros, complexiones y caracteres, \
y que sus nombres no se parezcan (ni la misma inicial ni el mismo sonido). {ages}
{names_rule} Nunca uses: {banned}.{used} \
En los nombres de lugares evita palabras gastadas: {banned_words}.
{voice}{language}
"""
# Fiestas, festivales y ferias salían en casi todos los mundos (sobre todo amables): el modelo tira de ellos si nadie
# se lo impide. Si el jugador los pide (en su idea, la trama, el tono…), sí
CLICHES = ("Evita los tópicos: nada de fiestas, festivales, ferias, concursos, bodas ni celebraciones como centro "
           "del mundo, de la amenaza o de la misión, salvo que el jugador lo pida.")
FESTIVE_WORDS = ("fiesta", "festival", "feria", "celebra", "carnaval", "boda", "concurso", "verbena", "banquete")


def cliches(setup: dict, seeded: list[str] = ()) -> str:
    """La regla contra los tópicos, salvo que el jugador haya pedido justo eso (también con el elemento «fiesta»)."""
    if "fiesta" in seeded:
        return ""
    asked = " ".join(str(setup.get(k, "")) for k in ("concepto_jugador", "tono_jugador", "situacion_jugador",  # condense.py
                                                      "concepto", "tono", "situacion", "amenaza_vigente",
                                                      "amenaza_acecho", "generos", "ambientacion")).lower()
    return "" if any(w in asked for w in FESTIVE_WORDS) else CLICHES


# Cómo habla cada rostro (Miguel, 7 dic: «que los personajes hablen distinto»). Con un modelo pequeño todos acababan
# hablando como el narrador: cada uno nace con 2-3 rasgos de habla, que el narrador solo recibe mientras está en escena
# (Character.card). Sin frase de ejemplo ni muletillas: daban frases con aire de refrán («el valle no olvida…») y tics
# («mira bien», «¿te importa?» para todo) en la partida de Nora
def voice_rule() -> str:
    return ("habla (cómo habla, según su carácter, oficio y edad: 2 o 3 rasgos, como registro formal, llano o de "
            f"calle, frases cortas o largas; menos de 15 palabras; ideas: {_sample(SPEECH_SEEDS, 3)}; distinta en "
            "cada rostro; sin muletillas ni frases hechas)")


# El aspecto de los rostros (Miguel, 8 dic: «deberíamos variar más las descripciones»; «las imágenes deberían estar
# basadas en descripciones y personalidad»). Con la misma lista para todos (género, complexión, pelo, ropa, un rasgo),
# los tres salían con la misma plantilla: «Hombre de complexión delgada, pelo castaño…, lleva un chaleco de cuero
# sobre una camisa… Siempre lleva una lupa». Ahora cada rostro empieza por algo distinto, con complexiones distintas,
# y el aspecto deja ver su carácter (cómo se mueve, cómo lleva la ropa, su gesto), que es lo que pinta el retrato
LOOK_OPENINGS = ["su silueta o su forma de moverse, lo que se ve de lejos", "su cara y su mirada",
                 "su ropa y cómo la lleva", "un detalle que no se olvida (una cicatriz, un tatuaje, una joya, una "
                 "marca de su oficio)", "su postura y sus manos", "su pelo y cómo lo lleva", "el gesto que pone sin darse cuenta"]
BUILDS = ["alto y desgarbado", "bajo y fornido", "menudo", "corpulento", "de hombros anchos", "enjuto", "rollizo",
          "atlético", "encorvado", "esbelto", "robusto", "flaco y nervudo", "grande y lento", "compacto y ágil"]
LOOKS_TELL = ("que se le note el carácter: en cómo se mueve, cómo lleva la ropa (pulcra, descuidada, ostentosa, "
              "prestada, remendada con cariño…) y en su gesto")
LOOKS_FORMULAS = ("sin la fórmula «lleva X sobre Y» ni frases de «siempre lleva…»; escrito con frases propias, no "
                  "como una lista")


def looks_rule(keys=("rostro_aprovecha", "rostro_acecho", "rostro_cambia"), rng=random) -> str:
    """Lo que se pide del aspecto de cada rostro: lo de siempre (para el narrador y el retrato), su carácter a la
    vista y, para que no salgan con la misma plantilla, un punto de partida y una complexión distintos para cada uno."""
    starts = rng.sample(LOOK_OPENINGS, len(keys))
    builds = rng.sample(BUILDS, len(keys) + 2)
    each = "; ".join(f"{k}, por {s}" for k, s in zip(keys, starts))
    return (f"aspecto (edad aproximada, género, complexión, pelo, cara y ropa completa con lo que lleva en el torso, "
            f"en menos de 35 palabras, y {LOOKS_TELL}. Cada rostro empieza por algo distinto ({each}) y con "
            f"complexiones distintas (ideas: {', '.join(builds)}, concordando el género); {LOOKS_FORMULAS})")


def world_voice(setup: dict) -> str:
    """Los textos del mundo que lee el jugador (resumen, situación, amenazas) con la voz del narrador elegido."""
    rule = NARRATOR_STYLES.get(setup.get("narrador", ""), "")
    return (f"Escribe resumen, situacion y las amenazas con la voz del narrador de esta historia ({setup['narrador']}): "
            f"{rule} Sin cambiar los hechos, solo la forma de contarlos.\n") if rule else ""


# La escala de los conflictos según el tipo de historia: sin esto, los mundos salían siempre de supervivencia y
# drama social, aunque se pidiera algo acogedor (ver scale_rule)
COZY_WORDS = ("cozy", "acogedor", "slice of life", "cuento", "hadas", "infantil", "comedia", "humor", "amable",
              "tierno", "costumbrista")
# si hay alguno de estos, manda lo oscuro (aunque también haya un cuento de hadas: entonces, un cuento oscuro)
DARK_WORDS = ("oscur", "terror", "dark", "thriller", "postapocal", "gótic", "horror", "crimen", "noir", "macabr",
              "cruel", "violent", "sangr", "tortur")
# qué significa cada intensidad (la reciben el creador del mundo y el narrador). Miguel, 7 dic: la intensidad manda
# también sobre el contenido: suave, sin violencia ni sexo explícitos; media, la violencia se ve y el sexo se corta;
# intensa, violencia y sexo explícitos. Lo sexual va aparte (INTENSITY_SEX) porque depende del romance y la edad
INTENSITY = {
    "suave": ("sin violencia ni sexo explícitos: lo violento y lo íntimo pasan fuera de plano o se insinúan; el miedo "
              "se sugiere, sin heridas ni detalles crudos, y los conflictos se resuelven antes con palabras que con golpes"),
    "media": "muestra la tensión, el peligro y la violencia, con detalles cuando aportan y sin recrearte en la sangre",
    "intensa": ("no suavices la oscuridad, el miedo ni la tensión: violencia, heridas, crueldad y deseo explícitos, con "
                "detalles vívidos que dejan huella; personajes que pueden ser despiadados; con calidad literaria"),
}
# solo para el narrador (turno a turno): al creador del mundo no le dice nada
INTENSE_TURN = ". Intensa no es repetir: cada golpe es nuevo, sin volver a imágenes ni frases de otros turnos"
INTENSITY_SEX = {"media": "el deseo se nota, pero el sexo se corta antes (fundido a negro)",
                 "intensa": "sexo explícito si la historia lleva a ello, solo entre adultos que consienten"}
NO_SEX = "nada de sexo"
NO_DEATH = "El protagonista no muere."


def can_die(setup: dict) -> bool:
    """Si el protagonista puede morir: lo ha marcado, juega con mecánicas y la intensidad no es suave (Miguel)."""
    return (setup.get("muerte") == "sí" and setup.get("mecanicas") != "no" and setup.get("intensidad") != "suave"
            and not is_minor(setup))  # con protagonista menor, nunca (Miguel, 9 dic)


def intensities(setup: dict, turn: bool = True) -> dict[str, str]:
    """Qué significa cada intensidad en esta partida: lo sexual solo si hay romance y el protagonista es adulto
    (con «Sin romance» o un menor, nada de sexo en ninguna), y, si no puede morir, que no muera. `turn`: para el
    narrador (con INTENSE_TURN); False para el creador del mundo."""
    sex = romance_allowed(setup) and not is_minor(setup)  # un menor puede tener un primer amor, nunca nada sexual
    tail = "" if can_die(setup) else f". {NO_DEATH[:-1]}"
    return {level: text + (INTENSE_TURN if turn and level == "intensa" else "")
            + (f"; {INTENSITY_SEX[level] if sex else NO_SEX}" if level in INTENSITY_SEX else "") + tail
            for level, text in INTENSITY.items()}


# Objetivos que el juego sepa reconocer (Miguel, 8 dic): un resultado que se comprueba con un sí o un no al leer la
# escena, no un proceso. «Convencer a Haruki de cruzar» no se cumplía nunca (Haruki ponía otra condición y el analista
# no sabía si contaba); «Cruzar el camino de las estelas», sí: o estás al otro lado o no
RESULT_RULE = ("un resultado que se pueda comprobar con un sí o un no al leer la escena (llegar a…, hacerte con…, "
               "averiguar quién o qué…, sacar a alguien de…, entregar…, salir de…), y da igual cómo se consiga; nunca un "
               "proceso (convencer, investigar, pedir, hablar con, negociar, vigilar, buscar) ni algo que dependa de que "
               "una persona acepte: «Hacerte con el mapa de Nia», no «Convencer a Nia de que te preste su mapa»")
PROCESS_VERBS = ("convenc", "persuad", "investig", "pedir", "pedirl", "pídel", "intent", "trat", "procur", "habl",
                 "pregunt", "interrog", "vigil", "espi", "esper", "negoci", "distra", "observ", "explor", "busc",
                 "segu", "acerc", "averiguar si", "conseguir que", "lograr que", "hacer que")


def process_goal(goal: str) -> bool:
    """¿El objetivo es un proceso («Convencer a…», «Investigar…», «Conseguir que X…») y no un resultado?"""
    head = " ".join(goal.lower().strip(" ¿¡«").split()[:2])
    first = head.split(" ")[0] if head else ""
    return any(head.startswith(v) if " " in v else first.startswith(v) and first.endswith(("ar", "er", "ir", "le", "la", "lo", "les", "los", "las", "se", "te"))
               for v in PROCESS_VERBS)


def objectives(plot_verbs: str, rng=random) -> str:
    """Los verbos de objetivo de la trama más tres de la bolsa común, barajados (antes, siempre los mismos y en orden)."""
    own = [v.strip(" .") for v in plot_verbs.split(",") if v.strip(" .") and not process_goal(v.strip(" ."))]
    extra = [v for v in OBJECTIVE_VERBS if v not in own]
    verbs = own + rng.sample(extra, 3)
    rng.shuffle(verbs)
    return ", ".join(verbs) + "..."


def ending_hint(world: dict) -> str:
    """Un final posible para el clímax, fijo por mundo (no cambia de un turno a otro)."""
    seed = zlib.crc32(f"{world.get('nombre', '')}|final".encode())
    return f" Un final posible: {ENDING_SEEDS[seed % len(ENDING_SEEDS)]}; pero manda lo vivido."


def seeds(setup: dict, rng=random) -> str:
    """Tres ideas al azar para el tono de la historia, como inspiración (no como obligación)."""
    key = next((k for k, v in SCALE.items() if v == scale_rule(setup)), "drama")
    missions = (MISSION_SEEDS["suave"] + MISSION_SEEDS["tensa"] if key == "neutro"
                else MISSION_SEEDS["suave" if key in ("cozy", "melancolico") else "tensa"])
    return ("Ideas solo como inspiración (no tienen por qué salir; inventa lo tuyo): "
            + ", ".join(rng.sample(SEEDS[key], 3)) + ". Para la misión, por ejemplo: " + _sample(missions, 2, rng)
            + ". Para lo que se avecina: " + _sample(THREAT_SEEDS, 2, rng) + "." + setting_seeds(setup, rng)
            + mix_rule(setup))


# Dos ambientaciones (Miguel, 7 dic: «elegí fantasía y cyberpunk y no hay cyberpunk»): la que el modelo siente más
# cómoda se comía a la otra. Se pide que pesen igual y luego se mira en Python que se vea cada una (SETTING_MARKS)
SETTING_MARKS = {
    "fantas": ("magia", "magic", "hechi", "brujo", "bruja", "dragon", "elfo", "encant", "runa", "maldic", "criatura",
               "espiritu", "pacto", "conjur", "hada", "reino", "fantasma", "sobrenatural", "espectr"),
    "ciencia ficci": ("nave", "estacion", "planeta", "robot", "androide", "laser", "orbita", "colonia", "espacial",
                      "galax", "clon", "sintetic", "cientific", "laboratorio", "sonda"),
    "cyberpunk": ("implante", "corporac", "neon", "hacker", "dron", "androide", "ciber", "megaciudad", "holo", "chip",
                  "datos", "red ", "pirata informat", "pantalla", "sintetic", "augment", "biomec"),
    "postapocal": ("ruina", "radiac", "yermo", "refugio", "mutant", "chatarra", "colapso", "antes del fin", "superviv"),
    "steampunk": ("vapor", "engranaje", "dirigible", "automata", "caldera", "mecanismo", "valvula"),
}


# Cómo se nota cada ambientación (revisión del 7 dic: en las partidas de prueba, mundos de «Fantasía» sin nada de
# fantasía y postapocalípticos de «tensión silenciosa»; la ambientación solo era una palabra en «Tipo de historia»)
SETTING_LOOK = {
    "fantas": "magia, criaturas, oficios y objetos de otra época",
    "ciencia ficci": "tecnología, máquinas, ciencia y lo que cambian en la vida",
    "cyberpunk": "neón, implantes, corporaciones, redes y ciudad vertical",
    "postapocal": "ruinas y chatarra; se paga con trueque; restos del mundo de antes que se usan o se entienden mal; "
                  "el entorno también es un peligro (tormentas, zonas que nadie pisa)",
    "steampunk": "vapor, engranajes, autómatas y dirigibles",
    "cuento": "lógica de cuento: pruebas, prohibiciones, animales que hablan",
    "histór": "objetos, oficios y costumbres de su época, sin anacronismos",
    "urban": "calles, móviles, trabajos y prisas de hoy",
    "rural": "campo, oficios y vecinos de pueblo",
    "instituto": "clases, pasillos, exámenes y grupos",
    "guerra": "frente, uniformes, órdenes y escasez de la guerra",
}


# Más a fondo, solo al crear el mundo (Miguel, 7 dic: «¿tiene suficiente info de cada contexto?»): cómo es la gente,
# qué cosas hay y de qué se habla. En cada turno basta la línea corta (SETTING_LOOK): el mundo ya nace con ello
SETTING_BRIEF = {
    "fantas": "la magia o lo sobrenatural existe y la gente convive con ello (quién la usa, qué cuesta, quién la teme); "
              "oficios, armas, viajes y objetos de otra época; se habla de linajes, pactos, criaturas y caminos",
    "ciencia ficci": "una tecnología o ciencia que no tenemos cambia cómo se vive (trabajo, viajes, cuerpo, poder); "
                     "naves, estaciones, colonias, máquinas o IA; se habla de turnos, órbitas, señales y lo que falla",
    "cyberpunk": "ciudad enorme y vertical de neón y lluvia; corporaciones que mandan más que el gobierno; implantes, "
                 "redes, drones y deudas de datos; se habla de contratos, accesos, mejoras y de quién te vigila",
    "postapocal": "el mundo de antes cayó (di qué pasó) y se vive entre sus ruinas; chatarra reutilizada, refugios, "
                  "rutas peligrosas y trueque (no hay dinero: balas, agua, piezas); restos del mundo de antes que la "
                  "gente usa o entiende mal; el entorno es un peligro más (tormentas, zonas prohibidas); se habla de lo "
                  "que queda, de quién controla el agua y de los de fuera",
    "steampunk": "época de vapor con inventos imposibles: autómatas, dirigibles, calderas, relojería; fábricas, "
                 "clases muy marcadas e inventores; se habla de patentes, presión, máquinas y progreso",
    "cuento": "lógica de cuento antiguo: bosques, reyes, molineros, pruebas de tres, prohibiciones que se rompen, "
              "animales que hablan y dones con condición; los personajes son claros y las promesas obligan",
    "histór": "una época y un lugar reales y concretos (elígelos y dilos en la situación): sus oficios, ropa, "
              "comida, leyes, creencias y forma de hablar, sin anacronismos; los problemas son los de esa época",
    "urban": "una ciudad de hoy: barrios, pisos compartidos, trabajos y horarios, móviles y redes, bares y transporte; "
             "se habla de alquiler, trabajo, familia y lo que sale en las noticias",
    "rural": "un pueblo de hoy o de hace poco: campo, oficios del lugar, vecinos que lo saben todo, "
             "familias antiguas, la plaza, el bar y la carretera; se habla de tierras, herencias y de quién se fue",
    "instituto": "un instituto o universidad: clases, pasillos, exámenes, profesores, grupos y redes sociales; se "
                 "habla de notas, fiestas de otros, rumores, quién sale con quién y qué harás después",
    "guerra": "una guerra concreta (real o inventada, dila): frente o retaguardia, uniformes, órdenes, racionamiento, "
              "miedo y lealtades; se habla de bajas, cartas de casa, desertores y de cuánto falta",
}


def setting_briefs(setup: dict) -> list[str]:
    """«Fantasía: la magia…» por cada ambientación elegida (la corta si no tiene la larga)."""
    out = []
    for name in setup.get("ambientacion") or []:
        brief = next((v for k, v in SETTING_BRIEF.items() if k in str(name).lower()), "")
        out.append(f"{name}: {brief}" if brief else str(name))
    return out


def setting_looks(setup: dict) -> list[str]:
    """«Fantasía (magia, criaturas…)» por cada ambientación elegida que tenga cómo se nota."""
    out = []
    for name in setup.get("ambientacion") or []:
        look = next((v for k, v in SETTING_LOOK.items() if k in str(name).lower()), "")
        out.append(f"{name} ({look})" if look else str(name))
    return out


def setting_turn(setup: dict) -> str:
    """Para cada turno: la ambientación se nota en la escena. "" sin ambientación."""
    looks = setting_looks(setup) + ([f"matiz: {setup['ambientacion_matiz']}"] if setup.get("ambientacion_matiz") else [])
    return (f"Ambientación, que se note en cada escena (lo que se ve, la gente, los objetos): {'; '.join(looks)}."
            if looks else "")


def mix_rule(setup: dict) -> str:
    """Para el mundo: la ambientación (o la mezcla, a partes iguales) se ve en todo, no solo de fondo."""
    looks = setting_briefs(setup)
    if not looks:
        return ""
    nuance = (f" Con el matiz que escribió el jugador, {setup['ambientacion_matiz']}: tiñe todo el mundo (no es otra "
              "ambientación) y, si choca con lo anterior, manda el matiz." if setup.get("ambientacion_matiz") else "")
    if len(looks) == 1:
        return (f" AMBIENTACIÓN, {looks[0]}. Se ve en la situación, en las amenazas, en los lugares y en los oficios "
                "de los rostros, no solo de fondo." + nuance)
    return (f" AMBIENTACIÓN MEZCLADA ({'; '.join(looks)}): pesan lo mismo y conviven en un solo mundo, sin que una se "
            "coma a la otra: todas se ven en la situación, en las amenazas, en los lugares y en los oficios de los rostros."
            + nuance)


def missing_settings(data: dict, setup: dict) -> list[str]:
    """Las ambientaciones elegidas que no se ven en el mundo (solo las que tienen palabras propias en SETTING_MARKS)."""
    text = _fold(json.dumps({k: data.get(k) for k in ("situacion", "amenaza_vigente", "amenaza_acecho", "localizaciones",
                                                      "mision", "objetivo_final", *ROLES)}, ensure_ascii=False))
    out = []
    for name in setup.get("ambientacion") or []:  # también una sola (un mundo de «Fantasía» sin fantasía)
        if "fantas" in _fold(name) and setup.get("fantasia") == "ninguna":
            continue  # pidió fantasía «ninguna»: manda eso
        marks = next((m for key, m in SETTING_MARKS.items() if key in _fold(name)), None)
        if marks and not any(m in text for m in marks):
            out.append(name)
    return out


MIX_PROMPT = """En este mundo de una historia interactiva, el jugador eligió de ambientación {all} (a partes iguales si son varias), pero no se ve {missing}. Reescribe situacion (2 frases), amenaza_vigente (1 frase), amenaza_acecho (1 frase), las descripciones de las localizaciones (mismos nombres y mismo número) y el oficio de cada rostro (mismo nombre) para que {missing} se vea tanto como lo demás. Conserva los hechos, la misión, los nombres y lo que ya está bien.
El mundo ahora:
{world}
Devuelve solo JSON con esos campos; oficios: [{{"nombre", "oficio"}}].
{language}"""


def respect_mix(client, data: dict, setup: dict) -> dict:
    """Si una de las ambientaciones mezcladas no se ve, una llamada corta la mete en situación, amenazas, lugares y
    oficios. Si falla, el mundo se queda como estaba."""
    missing = missing_settings(data, setup)
    if client is None or not missing:
        return data
    props = schema(False)["properties"]
    keys = ("situacion", "amenaza_vigente", "amenaza_acecho", "localizaciones")
    world = {k: data.get(k) for k in keys} | {"oficios": [{"nombre": p.get("nombre", ""), "oficio": p.get("oficio", "")}
                                                         for k in ROLES if isinstance(p := data.get(k), dict)]}
    jobs = {"type": "array", "items": {"type": "object", "properties": {"nombre": _TEXT, "oficio": _TEXT},
                                       "required": ["nombre", "oficio"]}}
    prompt = MIX_PROMPT.format(all=" y ".join(setting_looks(setup)), missing=" ni ".join(missing),
                               world=json.dumps(world, ensure_ascii=False), language=LANGUAGE)
    try:
        new = client.chat_json([Message("user", prompt)], {"type": "object", "properties": {
            **{k: props[k] for k in keys}, "oficios": jobs}, "required": [*keys, "oficios"]}, temperature=0.7, max_tokens=1000)
    except (OSError, ValueError):
        return data
    if not isinstance(new, dict):
        return data
    out = data | {k: new[k] for k in keys[:3] if isinstance(new.get(k), str) and new[k].strip()}
    old, places = data.get("localizaciones") or [], new.get("localizaciones")
    if isinstance(places, list) and len(places) == len(old):  # solo la descripción: el objetivo y el nombre, igual
        out["localizaciones"] = [o | ({"descripcion": p["descripcion"]} if isinstance(p, dict) and isinstance(
            p.get("descripcion"), str) and p["descripcion"].strip() and isinstance(o, dict) else {})
            for o, p in zip(old, places)]
    jobs_by_name = {str(j.get("nombre", "")).strip(): j.get("oficio") for j in new.get("oficios") or []
                    if isinstance(j, dict)}
    for key in ROLES:
        face = out.get(key)
        if isinstance(face, dict) and isinstance(job := jobs_by_name.get(face.get("nombre", "")), str) and job.strip():
            out[key] = face | {"oficio": job}
    return out


# Objetivos de lugar que eran un verbo suelto («descubrir, porque sin la marca del mojón…»): se reescriben
OBJECTIVE_MIN_WORDS = 2  # «recoger aceite» vale; «descubrir», no


def _half_goal(place) -> bool:
    """Un objetivo escrito pero a medias: un verbo suelto."""
    return isinstance(place, dict) and 0 < len(str(place.get("objetivo") or "").split()) < OBJECTIVE_MIN_WORDS
OBJECTIVES_PROMPT = """En una historia interactiva, estos objetivos de lugar están a medias (un verbo suelto o casi). Escribe cada uno entero, en una frase que se entienda sola: verbo + qué + con quién o dónde, de 5 a 14 palabras («Convencer a Nia de que te preste su mapa»). Que encaje con su lugar, con su porque y con la misión. Usa solo nombres que ya salen aquí.
Misión: {mission}
Lugares: {places}
Devuelve solo JSON: objetivos, uno por lugar y en el mismo orden.
{language}"""


def fix_objectives(client, places, mission: str = ""):
    """Si algún objetivo de lugar es un verbo suelto, una llamada corta los reescribe; si falla, se quedan."""
    if client is None or not isinstance(places, list) or not any(map(_half_goal, places)):
        return places
    prompt = OBJECTIVES_PROMPT.format(mission=mission, places=json.dumps(places, ensure_ascii=False), language=LANGUAGE)
    try:
        new = client.chat_json([Message("user", prompt)], {"type": "object", "properties": {
            "objetivos": {"type": "array", "items": _TEXT}}, "required": ["objetivos"]}, temperature=0.5, max_tokens=500)
    except (OSError, ValueError):
        return places
    goals = new.get("objetivos") if isinstance(new, dict) else None
    if not isinstance(goals, list) or len(goals) != len(places):
        return places
    return [p | {"objetivo": g} if isinstance(p, dict) and isinstance(g, str) and len(g.split()) >= OBJECTIVE_MIN_WORDS
            and _half_goal(p) else p for p, g in zip(places, goals)]


def setting_seeds(setup: dict, rng=random) -> str:
    """Ideas y una estructura propias de la ambientación elegida (SETTING_SEEDS), solo como inspiración; "" si
    ninguna ambientación tiene bolsa propia."""
    text = " ".join(setup.get("ambientacion") or []).lower()
    bags = [bag for word, bag in SETTING_SEEDS.items() if word in text][:2]
    if not bags:
        return ""
    ideas_pool = [i for bag in bags for i in bag["ideas"]]
    shapes = [e for bag in bags for e in bag["estructuras"]]
    frame = (f". La forma de esta historia (manda, a la escala de la trama): {setup['estructura_ambiente']}"
             if setup.get("estructura_ambiente") else ". Una forma de historia que le va: " + shapes[rng.randrange(len(shapes))])
    return (" Propias de la ambientación (solo inspiración: varíalas o inventa otras): " + _sample(ideas_pool, 3, rng)
            + frame + ".")


def feeling_seeds(rng=random) -> str:
    return ", ".join(rng.sample(FEELING_SEEDS, 3))


SCALE = {
    "cozy": "Es una historia amable: calidez, humor y asombro. Los problemas son pequeños y cercanos "
            "y los motivos también. Nada de guerras, "
            "plagas, hambre, escasez ni miseria; nadie muere. Los «rostros» no son villanos: tienen sus razones.",
    "drama": "La tensión y el peligro son reales, con motivos y conflictos variados. Evita lo de siempre: escasez, deudas, cosechas, suministros, mercados, "
             "contratos, burocracia, crisis económica, plagas o enfermedades.",
    "cuento oscuro": "Es un cuento oscuro, como los cuentos antiguos: hay maravilla y magia, pero el peligro es real. "
                     "Las amenazas y los rostros salen de los cuentos, contados en serio. Nada de festivales, gremios ni problemas pequeños, y evita escasez, cosechas, "
                     "suministros, burocracia, plagas o enfermedades.",
    "neutro": "Tono equilibrado: hay tensión y peligro de verdad, pero también humor, respiro y momentos cálidos; ni "
              "cuento amable ni historia oscura. Conflictos variados, a la escala de la historia. Evita escasez, deudas, "
              "cosechas, burocracia, plagas o enfermedades.",
    "melancolico": "Es una historia melancólica: pérdida, nostalgia y belleza triste. El peligro existe, pero pesa más "
                   "lo que ya se perdió o se está perdiendo: ritmo pausado, silencios, recuerdos y pequeños consuelos, "
                   "sin llegar al horror. Evita escasez, deudas, cosechas, burocracia, plagas o enfermedades.",
    "oscuro": "Es una historia oscura: el peligro y la crueldad son reales y tienen consecuencias. Miedo, pérdida y "
              "decisiones con un precio terrible, contadas con calidad y sin regodearse. Varía los conflictos y evita escasez, deudas, cosechas, suministros, "
              "burocracia, plagas o enfermedades.",
}
# el tono que elige el jugador (selector del formulario) → su escala; las partidas de antes lo deducen de los géneros
REGISTERS = {"neutro": "neutro", "amable": "cozy", "drama": "drama", "melancolico": "melancolico", "oscuro": "oscuro"}
# cuánta fantasía cabe en el mundo (selector del formulario); «contenida» por defecto
FANTASY = {
    # el terror se iba a los monstruos aunque se eligiera «ninguna»: sin una alternativa concreta, el modelo rellenaba
    # «lo que acecha» con criaturas. Por eso se le da de qué tirar
    "ninguna": "Sin fantasía, por encima de lo que pida la trama: un mundo realista, sin magia, monstruos, criaturas, "
               "fantasmas ni nada sobrenatural. Lo extraordinario sale de las personas, de sus secretos y de lo que "
               "hacen. Si es de terror, el miedo es humano: alguien que acecha o vigila, un asesino, una secta, una "
               "familia que oculta algo, el aislamiento, la locura o la duda; lo que parezca sobrenatural acaba "
               "teniendo una explicación humana.",
    "contenida": "Fantasía contenida: en fantasía, terror, ciencia ficción o cuento hay UN solo elemento fantástico "
                 "o sobrenatural (una magia, una criatura, una maldición, una tecnología…). Tiene reglas claras y un "
                 "precio, está en el centro de las amenazas y se ve desde el principio. Lo demás es cotidiano y creíble.",
    "equilibrada": "Fantasía equilibrada: varios elementos fantásticos o sobrenaturales, cada uno con reglas, límites "
                   "y un precio; la vida diaria sigue siendo creíble.",
    "desbordante": "Fantasía libre y extraña, pero coherente: cada maravilla tiene reglas y consecuencias concretas.",
}


def fantasy_rule(setup: dict) -> str:
    """La fantasía elegida y, si el jugador quitó alguna criatura sobrenatural en las reglas, cuáles no existen
    (creatures.limit). La misma línea al crear el mundo, al rehacerlo y en cada turno."""
    return " ".join(x for x in (FANTASY.get(setup.get("fantasia"), FANTASY["contenida"]), creatures.limit(setup)) if x)

# Lo que el jugador escribe en «Interés romántico» manda. El interés puede ser cualquier rostro, también el rival,
# pero el rival no es la opción por defecto (antes Gemma lo fundía casi siempre con él)
ROMANCE_SIDE = ("Elige el que mejor encaje con la trama, el mundo que has creado y lo que ha pedido el jugador; ninguno "
                "por defecto: tampoco el rival, salvo que el jugador lo pida o encaje de verdad con lo que ha pedido. ")


def age_of(setup: dict) -> str:
    """La edad aproximada del protagonista; si no la dijo, adulto joven."""
    return setup.get("edad") or "adulto joven"


# Raza: todos humanos salvo que el jugador pida otra cosa (Miguel eligió «solo si lo pido»). Las criaturas de la
# fantasía (monstruos, espíritus) siguen saliendo como amenazas; esto es sobre quién es cada personaje
RACE_RULE = "Todos son humanos, salvo que el jugador pida otra raza o pueblo."
ONLY_HUMANS = "Todos son humanos: sin otras razas ni pueblos."  # «Otros pueblos» desmarcado en las reglas


def race_rule(setup: dict) -> str:
    """RACE_RULE, o solo humanos si el jugador quitó «Otros pueblos» de las criaturas sobrenaturales (creatures.py)."""
    return RACE_RULE if creatures.other_peoples(setup) else ONLY_HUMANS


# Las franjas de edad del formulario (Miguel: más finas, de cinco en cinco). Las de los rostros salen de aquí
AGE_BANDS = ["14 a 17 años", "18 a 20 años", "20 a 25 años", "25 a 30 años", "30 a 35 años", "35 a 40 años",
             "40 a 50 años", "50 a 60 años", "60 a 70 años", "más de 70 años"]
OLDER_ROLE_WORDS = ("enseña", "mentor", "consej", "patriarc", "matriarc", "padre", "madre", "tutor", "maestr", "viej")


def face_ages(setup: dict, rng) -> dict[str, str]:
    """La franja de edad de cada rostro, sorteada en Python (Miguel: «¿cómo hacemos para los NPC?»): dos cerca del
    protagonista (su franja o la de al lado: entre ellos puede estar el interés romántico) y uno libre, mayor si su
    papel lo pide (un mentor). Con protagonista menor, dos de su edad y un adulto. {} si su edad no es una franja."""
    age = setup.get("edad", "")
    if age not in AGE_BANDS:
        return {}
    i = AGE_BANDS.index(age)
    keys = list(ROLES)
    rng.shuffle(keys)
    roles = setup.get("papeles") or {}
    # con romance, los dos cercanos son de TU franja: entre ellos está el interés romántico (Miguel: con 19 años le
    # salía uno de 29 y, al regenerar, de 34, porque la franja de al lado o el rostro libre podían tocarle)
    near = lambda: age if wants_romance(setup) else \
        AGE_BANDS[max(1 if i else 0, min(len(AGE_BANDS) - 1, i + rng.choice((-1, 0, 0, 1))))]
    if i == 0:  # menor: amigos o rivales de su edad, y un adulto con papel secundario
        return {keys[0]: age, keys[1]: age, keys[2]: rng.choice(AGE_BANDS[5:8])}
    ages = {}
    older_keys = [k for k in keys if any(w in roles.get(k, "").lower() for w in OLDER_ROLE_WORDS)]
    if wants_romance(setup) and len(older_keys) == len(keys):  # todos mentores: uno queda de tu edad para el romance
        older_keys = older_keys[1:]
    for n, key in enumerate(keys):
        older = key in older_keys
        if older:
            ages[key] = AGE_BANDS[min(len(AGE_BANDS) - 1, i + rng.choice((2, 3)))]
        elif n < 2:
            ages[key] = near()
        else:
            ages[key] = AGE_BANDS[max(1, min(len(AGE_BANDS) - 1, i + rng.choice((-2, -1, 1, 2, 3))))]
    return ages


def shift_face_ages(faces: dict[str, str], old: str, new: str) -> dict[str, str]:
    """Cambias tu edad sin otro mundo (Miguel, 9 dic: «que solo cambie lo que depende de la edad»): quien era de tu
    franja (el interés romántico, tus amigos) pasa a la nueva, también si es la de 14 a 17; los demás se mueven tantas
    franjas como tú, sin bajar de adulto (el mentor sigue siendo mayor). Sin franjas, igual que estaba."""
    if old not in AGE_BANDS or new not in AGE_BANDS or not faces:
        return dict(faces or {})
    delta = AGE_BANDS.index(new) - AGE_BANDS.index(old)
    return {k: new if v == old else AGE_BANDS[max(1, min(len(AGE_BANDS) - 1, AGE_BANDS.index(v) + delta))]
            if v in AGE_BANDS else v for k, v in faces.items()}


def retouch_age(look: str, band: str) -> str:
    """El aspecto de un rostro que cambia de franja (shift_face_ages): «de unos 28 años» → «de unos 16 años»."""
    years = _band_years(band)
    if not years:
        return look
    age = str((years[0] + min(years[1], years[0] + 10)) // 2)
    return re.sub(rf"\b(?:\d{{1,3}}|{AGE_WORDS})(?= años)", age, look or "")


def face_key_names(world: dict, roles: dict[str, str]) -> dict[str, str]:
    """{clave del rostro: nombre}, por su papel (también «… y interés romántico», que face_name no encuentra)."""
    names = {}
    for key, role in roles.items():
        names[key] = next((r.partition(":")[0].strip() for r in world.get("rostros", [])
                           if role and role in r.partition(":")[2]), "")
    return {k: v for k, v in names.items() if v}


def romance_keys(setup: dict) -> list[str]:
    """Los rostros que pueden ser el interés romántico: los de la franja del protagonista (todos si no hay franjas)."""
    faces = setup.get("edades_rostros") or {}
    return [k for k, v in faces.items() if v == setup.get("edad")] or list(faces) or list(ROLES)


def _band_years(age: str) -> tuple[int, int] | None:
    """«18 a 20 años» → (18, 20); «más de 70 años» → (70, 80); «19» → (19, 19); None si no hay número."""
    nums = [int(n) for n in re.findall(r"\d{1,3}", age or "")]
    if not nums:
        return None
    return (nums[0], 80) if "más de" in age else (min(nums), max(nums))


AGE_WORDS = r"(?:dieci\w+|veinti\w+|veinte|treinta|cuarenta|cincuenta|sesenta|setenta|ochenta)(?: y \w+)?"


def respect_romance_age(data: dict, setup: dict) -> dict:
    """El interés romántico, de la edad del protagonista y adulto: si la IA eligió un rostro mayor (o menor) que su
    franja, se pasa a otro rostro que sí sea de su edad o, si no hay, se le pone una edad dentro de ella (también en
    su aspecto). Antes solo se pedía en el prompt y, al regenerar, salía de 29 o 34 años con un protagonista de 19."""
    band, loved = _band_years(setup.get("edad", "")), data.get(ROMANCE_ROLE[0])
    person = data.get(loved) if isinstance(loved, str) else None
    if not band or not isinstance(person, dict):
        return data
    # adulto; con protagonista de 14 a 17 (Miguel, 9 dic: romance inocente entre iguales), de su misma franja
    lo, hi = band if is_minor(setup) else (max(18, band[0]), max(18, band[1]))
    years = lambda p: _band_years(str(p.get("edad", ""))) if isinstance(p, dict) else None
    fits = lambda p: (y := years(p)) is not None and lo <= y[0] <= hi
    if fits(person):
        return data
    same = wanted_pronouns(setup) or person.get("pronombres")
    for key in ROLES:  # otro rostro de su edad (y del género que toca)
        other = data.get(key)
        if (key != loved and fits(other) and (not same or other.get("pronombres") == same)
                and (romance_fits(other, setup) or not romance_fits(person, setup))):  # sin perder lo pedido
            return data | {ROMANCE_ROLE[0]: key}
    now = years(person)
    age = str(min(hi, max(lo, now[0]))) if now else str((lo + hi) // 2)
    look = re.sub(rf"\b(?:unos |de |sobre los )?(?:\d{{1,3}}|{AGE_WORDS})(?= años)", age, str(person.get("aspecto", "")))
    return data | {loved: person | {"edad": age, "aspecto": look}}


def age_rule(setup: dict) -> str:
    """Los rostros tienden a la edad del protagonista; el interés romántico, siempre, y en el romance todos adultos.
    Con setup["edades_rostros"] (face_ages), la edad de cada rostro va dicha."""
    faces = setup.get("edades_rostros") or {}
    told = (" Edad de cada rostro: " + "; ".join(f"{k}, {v}" for k, v in faces.items()) + ".") if faces else ""
    if is_minor(setup):
        if wants_romance(setup):  # un primer amor inocente, con alguien de su franja (Miguel, 9 dic)
            loved = f" El interés romántico, uno de los de su edad: {', '.join(romance_keys(setup))}." if faces else ""
            return MINOR_ROMANCE_RULE + told + loved + " " + race_rule(setup)
        return MINOR_RULE + told + " " + race_rule(setup)
    if faces and wants_romance(setup):
        told += f" El interés romántico, uno de los de la edad del protagonista: {', '.join(romance_keys(setup))}."
    return (f"Edad: cercana a la del protagonista ({age_of(setup)}), salvo que el papel pida otra (una mentora, un "
            "patriarca); los nuevos, variados." + told + " Romance, atracción o coqueteo: solo entre adultos de edad "
            "cercana. " + race_rule(setup))


def romance_wish(setup: dict) -> str:
    """Lo que el jugador escribió del interés romántico (quién y qué relación), como orden; "" si nada o sin romance."""
    wish = setup.get("interes", "").strip()
    return (f"El jugador lo ha pedido así, y manda sobre todo lo demás, también sobre su relación con el protagonista: "
            f"«{wish}».") if wish and wants_romance(setup) else ""


def premise(setup: dict) -> str:
    """Lo que el jugador escribió y debe seguir pesando después de crear el mundo (momentos, partes, otra aventura):
    su concepto y su interés romántico. "" si no escribió nada."""
    lines = [f"Concepto de la historia (la idea del jugador; todo sigue girando en torno a ella): {setup['concepto']}"
             if setup.get("concepto") else "",
             f"Otras ideas del jugador (que vayan apareciendo): {setup['ideas']}" if setup.get("ideas") else "",
             "Interés romántico: " + romance_wish(setup) if romance_wish(setup) else ""]
    return "".join(line + "\n" for line in lines if line)


ROMANCE_RULE = ("- interes_romantico: la clave del rostro (rostro_aprovecha, rostro_acecho o rostro_cambia) que además es "
                "el interés romántico del protagonista: siempre uno de los tres. {wish}{side}Diseña ese rostro para "
                "los dos papeles a la vez: romanceable, atractivo y complejo, no perfecto (que su quien, quiere y oculta "
                "encajen con ambos){pref}, de la edad del protagonista ({age}) y {adult}.\n")
ROMANCE_ADULT = "adulto"
ROMANCE_TEEN = ("menor como el protagonista, de 14 a 17 años: un primer amor inocente, sin nada sexual ni sensual")


def kinds(setup: dict) -> str:
    """El tipo de historia para los prompts: las tramas y la ambientación elegidas («Venganza, Pueblo o vida rural»),
    con el matiz que escribió el jugador si ya había marcado el máximo («Misterio, Romance (matiz: una venganza)»)."""
    parts = []
    for key, nuance in (("generos", "trama_matiz"), ("ambientacion", "ambientacion_matiz")):
        names = ", ".join(setup.get(key) or [])
        if setup.get(nuance):
            names = f"{names} (matiz: {setup[nuance]})" if names else setup[nuance]
        if names:
            parts.append(names)
    return ", ".join(parts) or "libre"


# Lo escrito y lo marcado (Miguel, 9 dic): lo marcado da la forma (qué trama manda, cuántas hay) y lo escrito, los
# detalles; si chocan, manda lo escrito, salvo los límites (edad, intensidad, evitar), que van por encima de todo
WRITTEN_RULE = ("Lo que el jugador escribió con sus palabras (matices, detalles, ideas) concreta lo que marcó: si "
                "chocan, manda lo escrito, salvo la edad, la intensidad y lo que pidió evitar.")


def nuance_lines(setup: dict) -> list[str]:
    """Los matices escritos que no ocupan hueco (con el máximo de tramas o ambientaciones ya marcado), para el mundo."""
    out = []
    if setup.get("trama_matiz"):
        out.append(f"Matiz de la trama, escrito por el jugador: {setup['trama_matiz']}. Tiñe "
                   f"{' y '.join(setup.get('generos') or []) or 'la trama'} sin ser una trama más.")
    if setup.get("ambientacion_matiz"):
        out.append(f"Matiz de la ambientación, escrito por el jugador: {setup['ambientacion_matiz']}. Tiñe todo el "
                   "mundo sin ser una ambientación más.")
    return out


def story_text(setup: dict) -> str:
    """Todo lo elegido sobre el tipo y el tono, en minúsculas, para buscar palabras (escala y retratos)."""
    return " ".join([*(setup.get("generos") or []), *(setup.get("ambientacion") or []), setup.get("tono", ""),
                     setup.get("registro", ""), setup.get("trama_matiz", ""), setup.get("ambientacion_matiz", "")]).lower()


# Protagonista menor (14 a 17 años; también escrito en palabras): historia para todos los públicos, como en el main
# de Paloma. Sin romance, sensualidad ni obsesiones, sin tono oscuro, intensidad suave o media y sin tramas adultas
MINOR_WORDS = ("niñ", "adolescen", "crío", "cría", "chaval", "pequeñ", "infan", "menor", "doce", "trece", "catorce",
               "quince", "dieciséis", "dieciseis", "diecisiete")
MINOR_RULE = ("El protagonista es menor de edad: historia apta para todos los públicos, sin romance, atracción, "
              "sensualidad, obsesiones ni violencia explícita. Su mundo es el de su edad: al menos dos rostros son de "
              "una edad parecida (amigos, hermanos, rivales del instituto o del barrio) y los adultos tienen un papel "
              "secundario.")
ADULT_PLOT_WORDS = ("romance", "romántic", "dark", "erótic", "sensual", "sexo", "sexual", "gore")
# Miguel, 9 dic: con 14 a 17 años puede haber romance, inocente y solo con alguien de su misma edad. Nada sexual,
# ningún adulto, sin obsesiones ni otros pretendientes; la intensidad sigue sin pasar de media y no puede morir
MINOR_ROMANCE_RULE = ("El protagonista es menor de edad: historia apta para todos los públicos, sin sensualidad, "
                      "obsesiones ni violencia explícita. Puede haber un romance inocente, de primer amor, solo con "
                      "alguien de su misma edad (14 a 17 años): nervios, miradas, conversaciones, celos, cogerse de la "
                      "mano y como mucho un beso; nunca nada sexual ni sensual, y ningún adulto se siente atraído por el "
                      "protagonista ni coquetea con él. Su mundo es el de su edad: al menos dos rostros son de una edad "
                      "parecida (amigos, hermanos, rivales del instituto o del barrio) y los adultos tienen un papel "
                      "secundario.")
MINOR_LOVE = ("Es un primer amor entre menores: inocente, como mucho un beso; nada sexual ni sensual, sin fundido a "
              "negro de nada más.")
TEEN_PLOT_WORDS = tuple(w for w in ADULT_PLOT_WORDS if w not in ("romance", "romántic"))  # «Dark romance», no


# Los nombres. Antes se pedían siempre «inventados, raros y con personalidad», y una historia de terror en una ciudad
# de hoy salía con Caelum, Belenus e Ivoris en un mundo llamado Hespera. Ahora, con una ambientación realista, nombres
# reales del lugar y la época; con fantasía, ciencia ficción o un cuento, inventados como antes
REAL_WORDS = ("contemporáne", "urban", "histór", "rural", "pueblo", "instituto", "universidad", "guerra", "actual",
              "años ", "western", "noir", "modern", "ciudad")
UNREAL_WORDS = ("fantas", "ciencia ficci", "sci-fi", "cuento", "hadas", "postapocal", "cyberpunk", "steampunk",
                "espacial", "futur", "mitolog")
NAMES = {
    "real": {
        "world_name": "el lugar donde ocurre: una ciudad, un barrio, un pueblo o una zona, real o inventado pero "
                      "verosímil para el lugar y la época (de una a tres palabras).",
        # Miguel, 9 dic: ni todo castellano por defecto ni una mezcla de nacionalidades: los nombres salen de la
        # ambientación (su país, su época, su cultura) y nadie lleva la nacionalidad puesta
        "names_style": "de dónde y de cuándo son los nombres de esta historia, con 4 ejemplos: los del lugar, la época "
                       "y la cultura de la ambientación (si no fija un país, elige el que mejor le encaje, no "
                       "siempre España, y que la gente sea de allí).",
        "names_rule": "Nombres de personas reales y corrientes para el lugar y la época, como los de cualquier vecino "
                      "(nada de nombres de fantasía), del lugar, la época y la cultura de la ambientación, variados en sonido y "
                      "generación; no digas la nacionalidad ni el origen de nadie salvo que importe en la historia; "
                      "los lugares, con nombres "
                      "creíbles y variados (no siempre calles ni barrios).",
        "places_names": "Lugares con nombres creíbles para el lugar y la época",
    },
    "inventado": {
        "world_name": "nombre propio inventado del mundo o la región (una o dos palabras; que no empiece por V).",
        "names_style": "cómo suenan los nombres de este mundo, con 4 ejemplos.",
        "names_rule": "Nombres inventados, raros y con personalidad.",
        "places_names": "Nombres de lugar inventados",
    },
}


def realistic(setup: dict) -> bool:
    """Si la historia ocurre en un mundo como el nuestro: sin fantasía, o con una ambientación realista y ninguna
    fantástica (una ambientación escrita por el jugador, como «Madrid, 1990», cuenta como realista si lo dice)."""
    settings = " ".join(setup.get("ambientacion") or []).lower()
    if any(w in settings for w in UNREAL_WORDS):
        return False
    return setup.get("fantasia") == "ninguna" or any(w in settings for w in REAL_WORDS)


def names_fields(setup: dict) -> dict[str, str]:
    return NAMES["real" if realistic(setup) else "inventado"]


def is_minor(setup: dict) -> bool:
    age = str(setup.get("edad", "")).lower()
    if m := re.search(r"\d+", age):
        return int(m[0]) < 18
    return any(w in age for w in MINOR_WORDS)


def minor_safe(setup: dict) -> dict:
    """Con protagonista menor, lo elegido se ajusta a una historia para todos los públicos (aunque la página ya lo
    limite: así vale también para lo que se escriba a mano)."""
    if not is_minor(setup):
        return setup
    # el romance se queda (inocente y entre iguales, Miguel 9 dic); la obsesión y los otros pretendientes, no
    safe = dict(setup, obsesion="nunca", pretendientes="no", pretendientes_quien="")
    safe["generos"] = [g for g in setup.get("generos") or [] if not any(w in g.lower() for w in TEEN_PLOT_WORDS)]
    if any(w in (setup.get("trama_matiz") or "").lower() for w in TEEN_PLOT_WORDS):
        safe["trama_matiz"] = ""
    if setup.get("registro") == "oscuro":
        safe["registro"] = "drama"
    if setup.get("intensidad") == "intensa":
        safe["intensidad"] = "media"
    return safe


def romance_allowed(setup: dict) -> bool:
    """¿Cabe algo romántico? Nunca con «Sin romance» (manda sobre todo lo demás). Con un protagonista menor, solo un
    primer amor inocente con alguien de su edad (MINOR_ROMANCE_RULE): nada sexual (intensities) ni pretendientes."""
    return setup.get("romance") != "no"


def wants_romance(setup: dict) -> bool:
    if not romance_allowed(setup):
        return False
    text = " ".join(setup.get("generos") or []) + " " + setup.get("tono", "") + " " + setup.get("interes", "")
    return ("romance" in text.lower() or "romántic" in text.lower() or bool(setup.get("interes"))
            or bool(setup.get("interes_pronombres")))


# el objetivo final de la aventura: se fija al crear el mundo y no cambia; el camino hacia él sí (prepare_event)
FINAL_GOAL = ("lo que el protagonista tiene que conseguir al final de la aventura para que acabe bien: una meta "
              "concreta y alcanzable, ligada a lo que acecha y a quien se aprovecha, a la escala de la historia "
              "(1 frase). Es la meta del clímax: el camino puede cambiar, ella no. Dila claro, para que el jugador la "
              "entienda a la primera: qué hay que hacer, con quién o con qué, y dónde si hace falta.")


def plot_fields(setup: dict) -> dict[str, str]:
    """Los huecos del prompt del mundo que rellena la trama (ver plots.py): la línea de la trama y sus hilos,
    qué son las dos tensiones, los papeles de los rostros, la misión, los objetivos de los lugares y el resumen."""
    keys, (main, *threads) = plots.of(setup), plots.resolve(setup)
    kind = f" ({main['tipo']})" if main.get("tipo") else ""
    line = (f"TRAMA: {keys[0]}{kind}, {main['motor']}. La trama decide de qué tratan las tensiones, los rostros y la "
            f"misión. {main['regla']}")
    if len(keys) > 1:
        line += " Con un hilo de " + " y otro de ".join(f"{k} ({p['motor']})" for k, p in zip(keys[1:], threads)) + "."
        line += (f" La misión es de {keys[0]}: los hilos solo dan ambientación y algún obstáculo, no la convierten en "
                 "otra cosa.")
    # la meta de la trama (o de su tipo) da forma al objetivo final: los corchetes, con lo de este mundo
    goal = (main.get("meta") or "").replace("{romance}", "el interés romántico")
    final = FINAL_GOAL + (f" En esta historia, con esta forma: {goal} (los corchetes, con nombres de este mundo)."
                          if goal else "")
    fields = {k: main[k] for k in ("vigente", "acecho", "mision", "objetivos")}
    if keys[0] == "romance":  # en una historia de amor, el mundo gira alrededor del vínculo (romance.WORLD_NOTE)
        line += romance.WORLD_NOTE
        fields["vigente"] = fields["vigente"].rstrip(". ") + romance.VIGENTE_NOTE
    return {"plot": line.strip(), "final": final, **fields,
            "resumen": plots.summary(setup),
            **main["roles"]}


def titles(setup: dict) -> dict[str, str]:
    """Cómo se llama cada parte del mundo para el jugador, según la trama («Lo que os separa» en un romance)."""
    return POSITIONS | {k: v[0] for k, v in omens.STORY_CARDS.items()} | plots.main(setup)["titulos"]


def definers(setup: dict) -> dict[str, str]:
    """Los Definidores del protagonista. Desde que el jugador guarda su ficha (setup "def_mios", Miguel, 9 dic) son
    solo los suyos: lo que deja vacío se queda vacío y nadie lo inventa; la propuesta de la IA es solo una sugerencia
    en gris. En partidas de antes, lo vacío sigue tomando la propuesta del mundo."""
    if setup.get("def_mios"):
        return {k: setup.get(k, "") for k in DEFINERS}
    world = setup.get("mundo") or {}
    return {k: setup.get(k) or world.get(f"def_{k}", "") for k in DEFINERS}


def player_line(setup: dict) -> str:
    """«Aria. Lo que eres: …. Aspecto: …» con lo que haya (para el creador de mundos y el narrador)."""
    parts = [setup.get("nombre", "")]
    if setup.get("edad"):
        parts.append(f"Edad: {setup['edad']}")
    if persona.line(setup):  # la carta de su personalidad de partida (persona.py)
        parts.append(f"Personalidad de partida: {persona.line(setup)}")
    if setup.get("quien"):  # cómo es, con las palabras del jugador (en el formulario; antes, en vez de los Definidores)
        parts.append(setup["quien"])
    parts += [f"{DEFINERS[k]}: {v}" for k, v in definers(setup).items() if v]
    if setup.get("aspecto"):
        parts.append(f"Aspecto: {setup['aspecto']}")
    if creatures.player(setup):  # el jugador también puede ser una criatura (Miguel, 9 dic)
        parts.append(creatures.player_rule(setup))
    return ". ".join(p.rstrip(". ") for p in parts if p)


def scale_rule(setup: dict) -> str:
    """El tono y la escala de los conflictos. Manda el tono elegido en el formulario (un cuento oscuro si además es un
    cuento). Las partidas de antes del selector lo deducen del tipo de historia, el tono escrito y la intensidad:
    lo oscuro manda; amable solo si no hay nada oscuro y la intensidad no es «intensa»; si se mezcla, cuento oscuro."""
    text = story_text(setup)
    if setup.get("registro") in REGISTERS:
        tale = setup["registro"] == "oscuro" and any(w in text for w in ("cuento", "hadas"))
        return SCALE["cuento oscuro" if tale else REGISTERS[setup["registro"]]]
    cozy, dark = any(w in text for w in COZY_WORDS), any(w in text for w in DARK_WORDS)
    if cozy and (dark or setup.get("intensidad") == "intensa"):
        return SCALE["cuento oscuro"]
    return SCALE["cozy" if cozy else "drama"]


def spread_positions(setup: dict) -> list[str]:
    """Las posiciones que sacan carta: las que el jugador ya respondió no la sacan, y sin romance no hay interés romántico."""
    return [key for key in POSITIONS
            if not setup.get(key) and (key != ROMANCE_ROLE[0] or wants_romance(setup))]


CARDS_RULE = ("Cartas del tarot que inspiran cada parte. Interpreta su sentido de forma concreta y humana, "
              "con el tono y la escala del tipo de historia, nunca mística ni literal, y no menciones las cartas en el "
              "mundo. En lecturas, para cada parte, una frase (menos de 20 palabras) que cuente cómo has leído su "
              "carta en esta historia, sin repetir sus palabras clave:\n")


# la tirada de la historia (omens.world_spread): de ella sale todo el mundo (Miguel: una sola tirada)
STORY_CARDS_RULE = ("La tirada de la historia: cada carta es una misión de la aventura, en orden, y de toda ella sale el "
                    "mundo. Saca de estas cartas cómo está el mundo, las dos amenazas y a los rostros (su carácter y "
                    "su conflicto), sobre todo de las primeras; las últimas son rumbo lejano. ")


# Nueva estructura (Miguel, 9 dic): cada carta se convierte además en un elemento concreto de esta historia
ELEMENTS_RULE = ("Además, cada carta se convierte en un elemento concreto de ESTA historia, que entra en su misión. En "
                 "elementos, para cada carta: tipo (persona, lugar, objeto, suceso o dilema), nombre (corto y propio de "
                 "este mundo; si es una persona, mejor uno de los rostros, con su nombre exacto; si una carta trae lo "
                 "mismo que otra anterior, repite su nombre) y que_es (una frase de menos de 18 palabras: qué es y qué "
                 "papel tiene). El hueco dice su papel; la carta, cómo es (interprétala de forma concreta y humana, "
                 "nunca mística, sin nombrarla); cómo juega para el protagonista lo dice cada línea. Nada suelto: cada elemento "
                 "tiene que ver con la idea central y la misión.\n")
ELEMENT_WORDS = 18


def story_mode(setup: dict, spread: list[dict]) -> bool:
    """¿Esta tirada pide un elemento por carta? Con la tirada de la historia y fuera del modo libre."""
    return bool(spread) and any("n" in c for c in spread) and not rumors.free(setup)


def cards_block(setup: dict, spread: list[dict]) -> str:
    """Las cartas para el creador del mundo: en el modo libre, rumores; con la tirada de la historia, el mundo sale de
    ellas y cada una trae su elemento (hueco, tipo que suele salir, a favor o en contra y, si el jugador marcó uno,
    lo que tiene que ser); en las partidas de antes, una lectura por parte."""
    if not spread:
        return ""
    if rumors.free(setup):
        return rumors.CARDS_RULE + "\n".join(f"- {c['posicion']}: {label(c['carta'], c['invertida'])}" + conflict_hint(c)
                                              for c in spread) + "\n"
    if not story_mode(setup, spread):
        return CARDS_RULE + "\n".join(f"- {c['posicion']}{omens.story_hint(c['posicion'], setup)}: "
                                       f"{label(c['carta'], c['invertida'])}" + conflict_hint(c) for c in spread) + "\n"
    types, marks = omens.slot_types(setup), elements.spread_marks(setup)
    lines = []
    for c in spread:
        n = c["n"]
        must = ""
        if key := marks.get(n):  # lo que marcó el jugador ocupa este hueco: el elemento es eso
            must = (f"; tiene que ser lo que pidió el jugador: «{elements.own(setup)}»" if key == elements.OWN else
                    f"; tiene que ser {elements.ELEMENTS[key][0].lower()} ({elements.ELEMENTS[key][1]})")
        if n == len(spread):  # la última: el final de la aventura sale de ella (y vuelve en el clímax)
            must += "; da forma al objetivo final"
        lines.append(f"- {c['posicion']} · carta {n}, misión {n}: {c['titulo']} ({c['sentido']}; suele ser "
                     f"{types[n - 1] if n - 1 < len(types) else 'cualquier tipo'}): {label(c['carta'], c['invertida'])}"
                     f"; {omens.slot_side(c['titulo'], c['invertida']) or ('va en contra' if c['invertida'] else 'va a favor')}"
                     f" ({'invertida' if c['invertida'] else 'del derecho'}){must}" + conflict_hint(c))
    return STORY_CARDS_RULE + ELEMENTS_RULE + "\n".join(lines) + "\n"


def story_elements(data: dict, spread: list[dict]) -> list[dict]:
    """Los elementos que devolvió la IA, uno por carta y limpios: [{"n", "posicion" (el hueco), "tipo", "nombre",
    "que_es", "lado"}]. Las cartas sin elemento válido no salen (se quedan con el de la lista fija)."""
    got = data.get("elementos") if isinstance(data.get("elementos"), dict) else {}
    out = []
    for c in spread:
        e = got.get(c["posicion"])
        if not isinstance(e, dict) or not _text(e.get("nombre", ""), 8):
            continue
        kind = str(e.get("tipo", "")).strip().lower()
        out.append({"n": c["n"], "posicion": c["titulo"], "tipo": kind if kind in elements.TYPES else "",
                    "nombre": _text(e["nombre"], 8).rstrip("."), "que_es": _text(e.get("que_es", ""), ELEMENT_WORDS),
                    "lado": "en contra" if c["invertida"] else "a favor"})
    return out


# las posiciones cuya carta decide de qué tipo es el conflicto (las dos tensiones y cómo está el mundo)
CONFLICT_POSITIONS = ("situacion", "amenaza_vigente", "amenaza_acecho", "acto1", "t2")  # t2: lo que se opone


def conflict_hint(card: dict) -> str:
    """« → el conflicto es de este tipo: …» para las cartas de las tensiones, según su palo."""
    family = conflict(card["carta"]) if card.get("posicion") in CONFLICT_POSITIONS else ""
    # «sin copiar estas palabras»: gemma escribía la amenaza como «Una lealtad puesta a prueba por…»
    return (f" → el conflicto es de este tipo (elige uno y cuéntalo con hechos concretos, sin copiar estas palabras): "
            f"{family}") if family else ""


def card_name(card: dict) -> str:
    return card["carta"] + (", invertida" if card["invertida"] else "")


def spread_lines(spread: list[dict], names: dict[str, str] = POSITIONS) -> list[str]:
    """«Amenaza vigente: La Torre, invertida — cómo la leyó la IA», una línea por carta (para historia.md)."""
    return [f"{names.get(c['posicion'], c.get('titulo', c['posicion']))}: {card_name(c)} — "
            f"{c.get('lectura') or label(c['carta'], c['invertida']).partition(' — ')[2]}" for c in spread]


# Palabras que no pueden cerrar un texto recortado («antes de que despejen la…», «Marca del acuerdo en las»)
DANGLING = {"a", "al", "con", "de", "del", "el", "en", "la", "las", "lo", "los", "le", "les", "mi", "ni", "o", "para",
            "por", "que", "se", "sin", "su", "sus", "tu", "un", "una", "unos", "unas", "y", "e", "u", "como", "cuando",
            "donde", "hasta", "desde", "entre", "sobre", "tras", "antes", "después", "porque", "si", "no", "muy"}


def whole(parts: list[str]) -> str:
    """Las palabras dadas sin las que dejarían la frase colgando al final (Miguel, partida de Sirea: objetivos y
    objetos cortados a media frase)."""
    parts = list(parts)
    while len(parts) > 1 and parts[-1].lower().strip(",;:") in DANGLING:
        parts.pop()
    return " ".join(parts).rstrip(",;:")


def _text(value, words: int) -> str:
    """Recorta a `words` palabras sin dejar frases a medias: termina en el último punto, punto y coma o coma de la
    segunda mitad, o, si no hay, quita las palabras que dejarían la frase colgando. Sin «…»: se veía en el panel."""
    parts = str(value).split()
    if len(parts) <= words:
        return " ".join(parts)
    cut = " ".join(parts[:words])
    end = max(cut.rfind(". "), cut.rfind("; "))
    if end > len(cut) // 2:
        return cut[:end + 1].rstrip(";")
    comma = cut.rfind(", ")
    if comma > len(cut) * 2 // 3:
        return cut[:comma]
    return whole(parts[:words])


def _person(data, role: str) -> dict | None:
    if not isinstance(data, dict) or not (name := _text(data.get("nombre", ""), 4)):
        return None
    person = {"nombre": name, "papel": role}
    if data.get("pronombres") in PRONOUN_VALUES:
        person["pronombres"] = data["pronombres"]
    for key, words in (("edad", 3), ("oficio", 8), ("contigo", 10), ("quien", 35), ("habla", 18), ("aspecto", 40), ("aparenta", 25), ("quiere", 25), ("oculta", 30), ("choque", 40),
                       ("brujula", 20)):
        if data.get(key):
            person[key] = _text(data[key], words)
    if person.get("quien"):  # «él; un comerciante…»: los pronombres colados al principio, fuera
        person["quien"] = re.sub(r"^(ella|él|elle)\s*[;:,.]\s*", "", person["quien"], flags=re.IGNORECASE)
    return person


def _places(items, limit: int = 3) -> list[str]:
    """«Nombre: descripción | Objetivo: …», sin nombres repetidos."""
    out, seen = [], set()
    for item in items or []:
        if not isinstance(item, dict) or not (name := _text(item.get("nombre", ""), 6)) or name.lower() in seen:
            continue
        seen.add(name.lower())
        line = f"{name}: {_text(item.get('descripcion', ''), 20)}".rstrip(": .")
        if item.get("objetivo"):
            line += f" | Objetivo: {_text(item['objetivo'], 15).rstrip('. ')}"
            if why := _text(item.get("porque", ""), 14).rstrip(". ").replace(".", ","):
                # el porqué va con el objetivo (Miguel: «no veo la relación entre cada cosa»): se lee junto en la barra
                why = re.sub(r"^porque\s+", "", why, flags=re.IGNORECASE)
                line += ", porque " + (why[:1].lower() + why[1:] if not why[1:2].isupper() else why)  # «porque Sin…»
        out.append(line)
        if len(out) == limit:
            break
    return out


def fix_points(points: list[int]) -> list[int]:
    """Deja el reparto válido: cada palo entre 0 y 3, y entre todos, 4 puntos."""
    points = [min(max(int(p), 0), APTITUDE_MAX) for p in points]
    while sum(points) > APTITUDE_POINTS:
        points[points.index(max(points))] -= 1
    while sum(points) < APTITUDE_POINTS:
        points[points.index(min(points))] += 1
    return points


def aptitude_lines(points: list[int], notes: list[str] = ("", "", "", "")) -> list[str]:
    """«Bastos: Vigor (2) — forzar cerraduras», una por línea en el orden de APTITUDES (así se guardan en historia.md)."""
    return [f"{suit}: {name} ({p})" + (f" — {' '.join(note.split())}" if note.strip() else "")
            for (suit, name), p, note in zip(APTITUDES.items(), fix_points(points), notes)]


def raise_aptitude(lines: list[str], suit: str) -> list[str] | None:
    """Sube un punto la aptitud del palo `suit` (sin pasar de APTITUDE_TOP), conservando su descripción.
    None si no está o ya está al tope."""
    out, raised = [], False
    for line in lines:
        m = re.match(r"^(\w+):(.*?)\((\d)\)(.*)$", line)
        if m and m[1] == suit and int(m[3]) < APTITUDE_TOP:
            line, raised = f"{m[1]}:{m[2]}({int(m[3]) + 1}){m[4]}", True
        out.append(line)
    return out if raised else None


def aptitudes(world: dict | None) -> list[dict]:
    """[{"palo", "nombre", "puntos", "descripcion"}] a partir de las líneas guardadas; vacío si el mundo no las tiene."""
    out = []
    for line in (world or {}).get("aptitudes", []):
        if m := re.match(r"^(\w+):\s*(.*?)\s*\((\d)\)(?:\s*—\s*(.*))?$", line):
            out.append({"palo": m[1], "nombre": m[2], "puntos": int(m[3]), "descripcion": m[4] or ""})
    return out


def _aptitudes(data) -> list[str]:
    data = data if isinstance(data, dict) else {}
    return aptitude_lines([data.get(n.lower()) if isinstance(data.get(n.lower()), int) else 1
                           for n in APTITUDES.values()])


def _custom_feelings(items) -> list[str]:
    """Los sentimientos propios de la historia: «miedo» o «rencor (oculto)». Una palabra, como mucho 2."""
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        name = str(item.get("nombre", "")).strip().lower().split(" ")[0].strip(".,;:")
        if name and name not in BASE_FEELINGS and name not in [o.split(" ")[0] for o in out]:
            out.append(name + (" (oculto)" if item.get("oculto") is True else ""))
        if len(out) == 2:
            break
    return out


# nombres de repuesto que el narrador usa para la gente nueva: inventar nombres lo hace mal (recicla los que ve,
# y un guardia acababa llamándose como la viuda de una ficha)
SPARE_NAMES = 12


# el género de cada nombre libre, «Nela (ella)» (Miguel, 7 dic: que a una chica no le toque un nombre de chico)
SPARE_GENDER = re.compile(r"\((ella|él|el|elle|mujer|hombre|f|m)\)", re.IGNORECASE)
_SPARE_PRON = {"ella": "ella", "mujer": "ella", "f": "ella", "él": "él", "el": "él", "hombre": "él", "m": "él",
               "elle": "elle"}


def spare_gender(entry: str) -> str:
    """«Nela (ella)» → «ella»; sin género apuntado (mundos de antes), ""."""
    m = SPARE_GENDER.search(entry)
    return _SPARE_PRON[m.group(1).lower()] if m else ""


def _spare_names(items, faces: list[dict]) -> list[str]:
    """Los nombres libres: una palabra cada uno con su género («Nela (ella)»), sin repetir y sin coincidir con un
    rostro."""
    taken = {f["nombre"].split()[0].lower() for f in faces}
    out, seen = [], set()
    for item in items if isinstance(items, list) else []:
        name = (str(item).split() or [""])[0].strip(".,;:«»\"'()")
        if name and name.lower() not in taken and name.lower() not in seen:
            seen.add(name.lower())
            pron = spare_gender(str(item))
            out.append(f"{name} ({pron})" if pron else name)
    return out[:SPARE_NAMES]


def free_names(world: dict | None, used: list[str]) -> list[str]:
    """Los nombres libres que nadie lleva todavía (`used`: los de los personajes y los pendientes de ficha)."""
    taken = {u.split()[0].lower() for u in used if u.strip()}
    return [n for n in (world or {}).get("nombres_libres", []) if n.split()[0].lower() not in taken]


def spare_line(spare: list[str], most: int = 6) -> str:
    """Los nombres libres que ve el narrador, mitad de cada género si los tienen apuntados."""
    women = [n for n in spare if spare_gender(n) == "ella"][:most // 2]
    men = [n for n in spare if spare_gender(n) == "él"][:most // 2]
    rest = [n for n in spare if not spare_gender(n)][:most - len(women) - len(men)]  # mundos de antes
    names = [n for n in spare if n in women or n in men or n in rest]
    return ("Nombres libres: si aparece alguien nuevo, dale el primero de su género que encaje: "
            + ", ".join(names) + ".") if names else ""


def custom_feelings(world: dict | None) -> list[tuple[str, bool]]:
    """[(nombre, oculto)] de los sentimientos propios de la historia."""
    return [(f.split(" ")[0], f.endswith("(oculto)")) for f in (world or {}).get("sentimientos", [])]


def _merge_same_person(faces: list[dict]) -> list[dict]:
    """Si un mismo nombre tiene dos papeles (p. ej. un rostro que además es el interés romántico),
    es una sola persona: una ficha con los dos papeles y sin repetir lo que quiere u oculta."""
    merged: dict[str, dict] = {}
    for face in faces:
        same = merged.get(face["nombre"].lower())
        if same is None:
            merged[face["nombre"].lower()] = dict(face)
            continue
        same["papel"] += " y " + face["papel"]  # el romántico va siempre el último (orden de ROLES + ROMANCE_ROLE)
        if len(face.get("quien", "")) > len(same.get("quien", "")):  # descripción: la más completa, sin pegar dos
            same["quien"] = face["quien"]
        for key in ("aparenta", "quiere", "oculta", "choque", "brujula"):  # se suman, salvo que digan casi lo mismo
            if face.get(key) and not _similar(face[key], same.get(key, "")):
                same[key] = (same[key] + " " + face[key]) if same.get(key) else face[key]
    return list(merged.values())


def _similar(a: str, b: str) -> bool:
    words_a, words_b = set(re.findall(r"\w{4,}", a.lower())), set(re.findall(r"\w{4,}", b.lower()))
    return bool(words_a and words_b) and len(words_a & words_b) >= 0.6 * min(len(words_a), len(words_b))


# El género del interés romántico (Miguel: «que respete el género del love interest»). Antes solo se pedía en el
# prompt, y si Gemma escribía otro, se quedaba. Ahora se comprueba: el selector manda y, si no, lo que haya escrito
WANTED_GENDER = {
    "ella": ("chica", "mujer", "muchacha", "señora", "dama", "novia", "princesa", "reina"),
    "él": ("chico", "hombre", "muchacho", "señor", "caballero", "novio", "príncipe", "rey", "varón"),
    "elle": ("no binaria", "no binario", "no binarie", "elle"),
}


def wanted_pronouns(setup: dict) -> str:
    """Los pronombres que pide el jugador para el interés romántico: el selector o, si no, lo que escribió."""
    if setup.get("interes_pronombres") in WANTED_GENDER:
        return setup["interes_pronombres"]
    text = f" {setup.get('interes', '').lower()} "
    hits = [p for p, words in WANTED_GENDER.items() if any(re.search(rf"\b{re.escape(w)}(e?s)?\b", text) for w in words)]
    return hits[0] if len(hits) == 1 else ""


REGENDER_PROMPT = """Reescribe este personaje de una historia para que sea {who} (pronombres «{pron}»), con un nombre nuevo de ese género y con este estilo: {style}. Cambia solo lo necesario para el género (nombre, aspecto, concordancias) y conserva su papel, lo que quiere y lo que oculta. Devuelve solo JSON con los mismos campos.
{person}
{language}"""
WHO = {"ella": "una mujer", "él": "un hombre", "elle": "una persona no binaria"}


def respect_romance_gender(client, data: dict, setup: dict, roles: dict[str, str]) -> dict:
    """Si el rostro elegido como interés romántico no tiene el género pedido: otro de los rostros que sí lo tenga o,
    si ninguno, se reescribe ese rostro en una llamada corta (y su nombre nuevo se cambia en todo el mundo)."""
    pron, loved = wanted_pronouns(setup), data.get(ROMANCE_ROLE[0])
    person = data.get(loved) if isinstance(loved, str) else None
    if not pron or not isinstance(person, dict) or person.get("pronombres") == pron:
        return data
    for key in roles:
        other = data.get(key)
        if key != loved and isinstance(other, dict) and other.get("pronombres") == pron:
            return data | {ROMANCE_ROLE[0]: key}
    prompt = REGENDER_PROMPT.format(who=WHO[pron], pron=pron, style=data.get("estilo_nombres", ""),
                                    person=json.dumps(person, ensure_ascii=False), language=LANGUAGE)
    try:
        new = client.chat_json([Message("user", prompt)], _PERSON, temperature=0.7, max_tokens=400)
    except (OSError, ValueError):
        new = None
    if not isinstance(new, dict) or not str(new.get("nombre", "")).strip():
        return data | {loved: person | {"pronombres": pron}}
    old_name, new_name = str(person.get("nombre", "")).strip(), _text(new.get("nombre", ""), 5)
    data = _replace_names(data, {old_name: new_name}) if old_name and new_name else data
    return data | {loved: person | {k: v for k, v in new.items() if k in person} | {"nombre": new_name, "pronombres": pron}}


# --- que la idea del jugador mande (Miguel, 7 dic): en su mundo de oscuridad, monstruos y mestizos con poderes, los
# monstruos solo salían en la situación y la misión era «reparar una lámpara»; y pidió un «rival noble» como interés
# romántico y le tocó el del taller. Se pide en el prompt y, después, se comprueba en Python (sin IA): si lo pedido
# no está en el conflicto (amenazas, misión, meta), una llamada corta reescribe solo eso

CORE_RULE = ("LO QUE HA PEDIDO EL JUGADOR ES EL CORAZÓN DE LA HISTORIA, no un decorado: sus criaturas, poderes, lugares "
             "y conflictos están en la amenaza vigente, la misión y el objetivo final, no solo en la situación. Y la "
             "misión está a la altura de ese mundo (si hay monstruos, va de ellos; nada de recados menores).")
# lo que escribió el jugador sobre su mundo, en orden de peso
WISH_KEYS = ("concepto", "situacion", "amenaza_vigente", "amenaza_acecho", "ideas")  # el tono a mano, no: «humor» no es un conflicto
# los campos del conflicto: ahí tiene que estar lo pedido
CORE_FIELDS = ("amenaza_vigente", "amenaza_acecho", "arranque", "mision", "objetivo_final", "resumen")
STOP_WORDS = set("""alguien alguna alguno algunas algunos antes aunque cada casi cerca como contra cosas cuando desde
donde durante entre esta estas este esto estos haber hacer hacia hasta mismo mucha mucho muchos nadie nunca otras otros
otra otro para pero poco porque puede quien quiere sobre solo tambien tanto tiene tienen todas todos toda todo tras
gente parte forma manera veces tiempo mundo historia personaje personajes protagonista jugador aparece aparecen
aparecido muestra muestran algo nada mientras luego entonces quiero haya hayan estan esten sido siendo usan usar""".split())


def _fold(text: str) -> str:
    return unicodedata.normalize("NFD", str(text).lower()).encode("ascii", "ignore").decode()


def _stems(text: str) -> set[str]:
    """Las raíces (5 letras) de las palabras con contenido: «monstruos» y «monstruo» dan «monst»."""
    return {w[:5] for w in re.findall(r"[a-zñ]{5,}", _fold(text)) if w not in STOP_WORDS}


def wished(setup: dict) -> str:
    """Todo lo que el jugador escribió de su mundo (idea, concepto, amenazas, ideas); "" si nada."""
    return " ".join(str(setup.get(k, "")).strip() for k in WISH_KEYS if str(setup.get(k, "")).strip())


def idea_kept(data: dict, setup: dict) -> bool:
    """¿Está lo pedido en el conflicto del mundo? Basta con un tercio de sus palabras (al menos una)."""
    wanted = _stems(wished(setup))
    if not wanted:
        return True
    core = _stems(" ".join(json.dumps(data.get(k, ""), ensure_ascii=False) for k in CORE_FIELDS))
    hits = sum(1 for w in wanted if w in core)
    return hits >= max(1, round(len(wanted) / 3))


IDEA_PROMPT = """En este mundo de una historia interactiva, lo que pidió el jugador se ha quedado de decorado. Reescribe solo el conflicto para que gire en torno a ello: amenaza_vigente (1 frase), amenaza_acecho (1 frase), arranque (objetivo, motivo, ubicacion y partida, la misma relación con el lugar), mision (descripcion y rostro), objetivo_final, resumen (dos frases, la misma forma) y los objetivos de las localizaciones (mismos nombres y mismo número). La misión, a la altura de ese mundo: nada de recados menores.
Lo que pidió el jugador: «{wish}»
Conserva los nombres de los rostros y de los lugares, la situación y el secreto; usa solo los nombres que ya existen.
El mundo ahora:
{world}
Devuelve solo JSON con esos campos.
{language}"""


def respect_idea(client, data: dict, setup: dict) -> dict:
    """Si lo pedido no aparece en el conflicto (amenazas, misión, meta), una llamada corta lo reescribe en torno a ello.
    Si falla o la respuesta no sirve, el mundo se queda como estaba."""
    if client is None or idea_kept(data, setup):
        return data
    keys = (*CORE_FIELDS, "localizaciones")
    props = schema(False)["properties"]
    world = {k: data.get(k) for k in ("nombre", "situacion", "secreto", *keys) if k in data}
    world["rostros"] = [f"{p.get('nombre', '')} ({p.get('oficio', '')})" for k in ROLES if isinstance(p := data.get(k), dict)]
    prompt = IDEA_PROMPT.format(wish=wished(setup), world=json.dumps(world, ensure_ascii=False), language=LANGUAGE)
    try:
        new = client.chat_json([Message("user", prompt)], {"type": "object", "properties": {k: props[k] for k in keys},
                                                           "required": list(keys)}, temperature=0.7, max_tokens=1200)
    except (OSError, ValueError):
        return data
    if not isinstance(new, dict):
        return data
    fixed = {k: v for k, v in new.items() if k in keys and v and type(v) is type(data.get(k, v))}
    places = fixed.get("localizaciones")
    if isinstance(places, list) and len(places) != len(data.get("localizaciones") or []):
        fixed.pop("localizaciones")  # otro número de lugares descuadraría la misión
    return data | fixed


ROMANCE_FIT_PROMPT = """Reescribe este personaje de una historia para que sea el interés romántico que pidió el jugador: «{wish}». Conserva su nombre, sus pronombres, su edad y su papel en la historia ({role}); cambia lo que haga falta de oficio, contigo, quien, aspecto, aparenta, quiere, oculta y brujula para que encaje con lo pedido y con este mundo.
El mundo: {situation}
El personaje: {person}
Devuelve solo JSON con los mismos campos.
{language}"""
WISH_FIELDS = ("oficio", "contigo", "quien", "aspecto", "aparenta", "quiere", "oculta")
GENDER_WORDS = {w for words in WANTED_GENDER.values() for w in words}


def romance_fits(person: dict, setup: dict) -> bool:
    """¿El rostro elegido tiene algo de lo que pidió el jugador? (Sin contar el género, que ya mira el otro arreglo.)"""
    wanted = _stems(setup.get("interes", "")) - _stems(" ".join(GENDER_WORDS))
    if not wanted:
        return True
    return bool(wanted & _stems(" ".join(str(person.get(k, "")) for k in WISH_FIELDS)))


def respect_romance_wish(client, data: dict, setup: dict, roles: dict[str, str]) -> dict:
    """Si el interés romántico no se parece en nada a lo pedido: otro rostro que sí (del género pedido, si lo hay) o,
    si ninguno, una llamada corta reescribe ese rostro con lo pedido (mismo nombre, papel y edad)."""
    loved = data.get(ROMANCE_ROLE[0])
    person = data.get(loved) if isinstance(loved, str) else None
    if not romance_wish(setup) or not isinstance(person, dict) or romance_fits(person, setup):
        return data
    pron = wanted_pronouns(setup) or setup.get("interes_pronombres", "")
    for key in roles:
        other = data.get(key)
        if (key != loved and isinstance(other, dict) and romance_fits(other, setup)
                and (not pron or other.get("pronombres") == pron)):
            return data | {ROMANCE_ROLE[0]: key}
    if client is None:
        return data
    prompt = ROMANCE_FIT_PROMPT.format(wish=setup["interes"].strip(), role=roles.get(loved, ""),
                                       situation=data.get("situacion", ""),
                                       person=json.dumps(person, ensure_ascii=False), language=LANGUAGE)
    try:
        new = client.chat_json([Message("user", prompt)], _PERSON, temperature=0.7, max_tokens=500)
    except (OSError, ValueError):
        return data
    if not isinstance(new, dict):
        return data
    keep = {k: person[k] for k in ("nombre", "pronombres", "edad") if person.get(k)}
    return data | {loved: person | {k: v for k, v in new.items() if k in person and isinstance(v, str) and v.strip()} | keep}


def parse(data: dict, roles: dict[str, str] = ROLES) -> tuple[dict, list[dict]]:
    """Respuesta del modelo → (mundo, rostros). Los rostros se guardan como fichas de personaje.
    `roles`: el papel de cada rostro, que depende de la trama."""
    loved = data.get(ROMANCE_ROLE[0])
    if isinstance(loved, str):  # la clave de uno de los rostros: ese rostro es además el interés romántico
        roles = {key: role + (" y " + ROMANCE_ROLE[1] if key == loved else "") for key, role in roles.items()}
    faces = _merge_same_person([p for key, role in [*roles.items(), ROMANCE_ROLE]
                                if (p := _person(data.get(key), role))])
    start = data.get("arranque") if isinstance(data.get("arranque"), dict) else {}
    mission = data.get("mision") if isinstance(data.get("mision"), dict) else {}
    world = {
        "nombre": _text(data.get("nombre", ""), 6) or "Tierra sin nombre",
        "situacion": _text(data.get("situacion", ""), 50),
        "amenaza_vigente": _text(data.get("amenaza_vigente", ""), 30),
        "amenaza_acecho": _text(data.get("amenaza_acecho", ""), 30),
        "estilo_nombres": _text(data.get("estilo_nombres", ""), 30),
        "objetivo": _text(start.get("objetivo", ""), 25),
        "motivo": _text(start.get("motivo", ""), 25),
        "ubicacion": _text(start.get("ubicacion", ""), 25),
        "partida": _text(start.get("partida", ""), PARTIDA_WORDS),
        "mision": _text(mission.get("descripcion", ""), 35),
        "rostro_mision": _text(mission.get("rostro", ""), 4),
        "secreto": _text(data.get("secreto", ""), 30),
        "causa": _text(data.get("causa", ""), 30),
        "criaturas": _text(data.get("criaturas", ""), 80),
        "idea_central": "",  # la pone generate (premise.py) antes de crear el mundo
        "gancho": "",  # y esto, premise.check después
        "objetivo_final": _text(data.get("objetivo_final", ""), 35),
        "resumen": _text(data.get("resumen", ""), 50),
        "rostros": [f"{p['nombre']}: {p['papel']}" for p in faces],
        "localizaciones": _places(data.get("localizaciones")),
        "sentimientos": _custom_feelings(data.get("sentimientos_propios")),
        "nombres_libres": _spare_names(data.get("nombres_libres"), faces),
        "tirada": [],  # la pone quien sacó las cartas (ver generate)
        "aptitudes": _aptitudes(data.get("aptitudes")),
        # Definidores que propone la IA: solo cuentan los que el jugador dejó vacíos (ver definers)
        **{f"def_{k}": _text((data.get("definidores") or {}).get(k, "") if isinstance(data.get("definidores"), dict)
                             else "", 30) for k in DEFINERS},
    }
    return world, faces


def _progress(client, on_progress) -> dict:
    """{"on_progress": …} si el cliente sabe avisar del avance (Ollama, o el conmutador Ollama/API); si no, nada."""
    if on_progress is None:
        return {}
    params = inspect.signature(client.chat_json).parameters
    accepts = "on_progress" in params or any(p.kind is p.VAR_KEYWORD for p in params.values())
    return {"on_progress": on_progress} if accepts else {}


def generate(client, setup: dict, spread: list[dict] = (), used: list[str] = (),
             on_progress=None, seeded: list[str] = ()) -> tuple[dict, list[dict]]:
    """Crea un mundo nuevo para la historia. `spread`: la tirada, [{"posicion", "carta", "invertida"}];
    `used`: nombres de otras partidas que no debe repetir.
    Lanza OSError si Ollama falla y ValueError si no responde JSON."""
    tone = tone_line(setup)
    idea = central.generate(client, setup, spread, seeded)  # antes: todo lo elegido junto en una idea coherente
    answers = [f"{label}: {setup[key]}" for key, label in (
        ("concepto", "Concepto de la historia (todo gira en torno a esta idea: el mundo, la amenaza, los rostros y la misión)"),
        ("ideas", "Lo que el jugador quiere que salga sí o sí (lugares, criaturas, grupos o escenas: siémbralo en el mundo y en la aventura)"),
        ("elemento_propio", "Un elemento de la historia que el jugador pidió (llegará con fuerza en una de las misiones: siémbralo desde ya, sin resolverlo)"),
        ("situacion", "Tu idea del mundo (el centro de la historia, no un decorado)"), ("amenaza_vigente", "El problema de ahora (la amenaza vigente)"),
        ("amenaza_acecho", "Amenaza al acecho")) if setup.get(key)]
    romance = wants_romance(setup)
    pref = ""
    if setup.get("interes_pronombres"):  # como el protagonista: el género lo elige el jugador
        pref += (f"; sus pronombres son «{setup['interes_pronombres']}» (concuerda el género gramatical en todo "
                 "lo que escribas de este personaje)")
    player = player_line(setup | {"mundo": None})  # sin las propuestas del mundo anterior («Otro mundo»)
    if not player:  # el jugador crea su personaje después, a partir de lo que propongas
        player = "aún por crear: el jugador lo hará después de ver el mundo, partiendo de los definidores que propongas"
    if setup.get("quien"):  # lo describió el jugador: todo lo demás se crea alrededor
        player += (". El jugador lo ha descrito así; el mundo, los rostros, la misión y los definidores que propongas "
                   "deben encajar con ello, sea su aspecto, su carácter o el papel que tiene en la historia")
    prompt = PROMPT.format(
        genres=kinds(setup), tone=tone,
        fantasy=fantasy_rule(setup),
        player=player, scale=scale_rule(setup) + " " + seeds(setup), feelings=feeling_seeds(),
        cliches=(cliches(setup, seeded) + "\n" + elements.seed_line(list(seeded))).strip(), voice=world_voice(setup),
        quirks=ideas(QUIRK_SEEDS, 4), voice_rule=voice_rule(), looks_rule=looks_rule(), secrets=ideas(SECRET_SEEDS, 2),
        prophecy="" if "profecia" in seeded else "ni profecías, ",  # con el elemento «profecía», sí la hay
        answers=("Ideas del jugador (respétalas y complétalas):\n" + "\n".join(answers) + "\n") if answers else "",
        core=central.rule(idea) + (CORE_RULE + "\n" if wished(setup) else "") + (CAUSE_RULE + "\n" if needs_cause(setup) else "")
        + creatures.rule(setup),
        start=starts.world_line(setup.get("comienzo_tipo", ""), festive=not cliches(setup, seeded)),
        partida=PARTIDA_RULE[0].upper() + PARTIDA_RULE[1:],
        cards=cards_block(setup, spread),
        romance=ROMANCE_RULE.format(pref=pref, wish=romance_wish(setup) + " " if romance_wish(setup) else "",
                                    side=ROMANCE_SIDE, age=age_of(setup),
                                    adult=ROMANCE_TEEN if is_minor(setup) else ROMANCE_ADULT) if romance else "",
        ages=age_rule(setup),
        banned=", ".join(BANNED_NAMES), banned_words=", ".join(BANNED_WORDS), language=LANGUAGE,
        **names_fields(setup),
        used=(" Tampoco repitas, ni con variantes parecidas, nombres de otras historias: " + ", ".join(used) + ".")
        if used else "", spare=SPARE_NAMES, places=places_rule(setup, first_places(setup), plots.main(setup)["roles"], used=used),
        **plot_fields(setup))
    # temperatura alta: aquí sí se busca creatividad, y que «Otro mundo» dé algo distinto
    data = client.chat_json([Message("user", prompt)], schema(romance, [c["posicion"] for c in spread], needs_cause(setup),
                                   bool(creatures.wanted(setup)), story_mode(setup, spread)),
                            temperature=0.8, max_tokens=WORLD_TOKENS + ELEMENT_TOKENS * len(spread) * story_mode(setup, spread), **_progress(client, on_progress))
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    if romance:
        data = respect_romance_gender(client, data, setup, plots.main(setup)["roles"])
        data = respect_romance_wish(client, data, setup, plots.main(setup)["roles"])
        data = respect_romance_age(data, setup)  # después de lo pedido: si cambia, a uno que también encaje
    data = respect_idea(client, data, setup)
    data, hook = central.check(client, data, idea)  # ¿sigue el mundo la idea central? si no, se reescribe en torno a ella
    data = respect_mix(client, data, setup)
    mission = data.get("mision") if isinstance(data.get("mision"), dict) else {}
    data = data | {"localizaciones": fix_objectives(client, data.get("localizaciones"), str(mission.get("descripcion", "")))}
    world, faces = parse(data, plots.main(setup)["roles"])
    world["idea_central"] = idea
    world["gancho"] = hook  # la idea central para el jugador, sin secretos: «De qué va tu historia»
    world["localizaciones"] = world["localizaciones"][:first_places(setup)]
    readings = data.get("lecturas") if isinstance(data.get("lecturas"), dict) else {}
    world["lecturas"] = {c["posicion"]: _text(readings.get(c["posicion"], ""), 30) for c in spread}
    if story_mode(setup, spread):  # la lectura de cada carta es su elemento
        world["elementos"] = story_elements(data, spread)
        world["lecturas"] |= {c["posicion"]: f"{e['nombre']}: {e['que_es']}" for c in spread
                              for e in world["elementos"] if e["n"] == c["n"]}
    world, faces = rename_repeated(client, world, faces, [*BANNED_NAMES, *used], setup)  # renombra también las lecturas
    world = clean_world(world, faces, plots.main(setup)["roles"])
    world["nombres_libres"] = [n for n in world["nombres_libres"] if not _clashes(n.split()[0], [*BANNED_NAMES, *used])]
    for c in spread:
        c["lectura"] = world["lecturas"].get(c["posicion"], "")
    del world["lecturas"]
    world["tirada"] = spread_lines(spread, titles(setup))  # después de renombrar: «La Luna» es una carta, no un nombre prohibido
    return world, faces


def clean_world(world: dict, faces: list[dict], roles: dict[str, str]) -> dict:
    """Lo que se cuela de las plantillas y de la tirada (partidas completas, 9 dic): huecos con corchetes («que el
    refugio [Ceniza Fina] aguante») y cartas como personas («que la Reina de Copas presione…»): la carta del rival
    pasa a ser el rival."""
    from fabula.models.tarot import CARD_NAME
    rival = face_name(world, roles, "rostro_aprovecha") or "quien manda"

    def fix(value):
        if isinstance(value, str):
            value = re.sub(r"\[([^\[\]]{1,60})\]", r"\1", value)
            return CARD_NAME.sub(rival, value)
        if isinstance(value, list):
            return [fix(v) for v in value]
        if isinstance(value, dict):
            return {k: fix(v) for k, v in value.items()}
        return value
    return {k: (v if k in ("tirada", "lecturas") else fix(v)) for k, v in world.items()}


def tone_line(setup: dict) -> str:
    return " ".join(filter(None, [
        f"Tono: {setup['tono']}." if setup.get("tono") else "",
        f"Intensidad {setup['intensidad']}: {intensities(setup, turn=False)[setup['intensidad']]}."
        if setup.get("intensidad") in INTENSITY else "",
        f"Evita por completo: {setup['evitar']}." if setup.get("evitar") else "",
    ]))


# --- la siguiente aventura: mismo mundo y mismos personajes, con lo que ha cambiado ---

NEXT_PROMPT = """Continúas una historia interactiva con una aventura nueva en el mismo mundo: la anterior acaba de terminar.
Tipo de historia: {genres}. {tone}
EL TIPO DE HISTORIA MARCA EL TONO Y LA ESCALA, por encima de todo lo demás. {scale}
{plot}
{fantasy}
{cliches}
{premise}El mundo hasta ahora:
{world}
Lo que ha pasado en la historia:
{story}
Personajes que ya existen: {people}.
Protagonista: {player}.
Lo ocurrido cambia el mundo, inspirado por esta carta del tarot (interprétala de forma concreta, sin nombrarla): {change}
{finished}{cards}Devuelve solo JSON, coherente con lo que ha pasado. La misión, el arranque y los lugares son nuevos:
- cambio: qué ha cambiado en el mundo por lo que pasó en la aventura anterior (1 o 2 frases).
- situacion: cómo está el mundo ahora (2 frases).
- amenaza_vigente ({vigente}) y amenaza_acecho ({acecho}), 1 frase cada una, a la escala de la historia: cada amenaza anterior \
continúa si la aventura no la resolvió, evoluciona si la cambió (más fuerte, más débil, en otras manos) o se sustituye \
por otra si quedó resuelta. Si continúa o evoluciona, que se note lo que ha cambiado.
- rostro_aprovecha ({rostro_aprovecha}), rostro_acecho ({rostro_acecho}) y rostro_cambia \
({rostro_cambia}). Pueden ser personajes que ya existen (con su mismo nombre) o \
nuevos (nombre con este estilo y de su género: {names}). De cada uno: nombre, quien (quién es y su carácter, menos de 20 palabras; \
si ya existe, cópialo), habla (cómo habla; si ya existe, cópialo), {looks_rule}; si ya existe, cópialo, aparenta, quiere, oculta, brujula (lo que aprueba y lo que no soporta, menos de 15 \
palabras; si ya existe, la suya) y pronombres (solo «ella», «él» o «elle»; si ya existe, los suyos). {ages}
- arranque: objetivo, motivo, ubicacion y partida con los que empieza el protagonista esta aventura. {partida}, \
tras lo que pasó en la aventura anterior.{start}
- mision: descripcion de {mision}, y rostro (su nombre).
- localizaciones: {places}
- secreto: el mismo secreto si el protagonista aún no lo ha descubierto (cópialo); si ya se reveló, una verdad \
oculta nueva que descubrirá poco a poco (1 frase).
- objetivo_final: {final}
- resumen: {resumen}
{names_rule} Nunca uses: {banned}.
{language}
"""
# lo que se renueva en cada aventura; el nombre del mundo, su estilo, las aptitudes y demás se conservan
NEXT_FIELDS = ["situacion", "amenaza_vigente", "amenaza_acecho", "objetivo", "motivo", "ubicacion", "partida", "mision",
               "rostro_mision", "secreto", "objetivo_final", "resumen", "localizaciones"]


def finished_line(old: dict, here: str = "") -> str:
    """Lo que la aventura anterior ya cerró, para que la nueva no lo repita: en la partida de Celeste, la segunda aventura
    volvía a pedir el cuaderno que ya se había entregado, y la mandaba a otro sitio cuando estaba en su casa."""
    goals = list(dict.fromkeys(g.strip().rstrip(".") for g in (old.get("objetivo_final", ""), old.get("objetivo", ""))
                               if g and g.strip()))
    parts = [f"La aventura anterior ya terminó; perseguía: {' / '.join(goals)}. La misión, el arranque y la meta final "
             "nuevos son OTROS: pueden nacer de sus consecuencias, nunca repetirla ni volver a pedir lo que ya se "
             "consiguió o se entregó."] if goals else []
    if here:
        parts.append(f"El protagonista está ahora en: {here}. El arranque empieza ahí.")
    return (" ".join(parts) + "\n") if parts else ""


def generate_next(client, setup: dict, story: str, people: list[str], change: dict, spread: list[dict] = (),
                  used: list[str] = (), seeded: list[str] = (), here: str = "") -> tuple[dict, list[dict], str]:
    """La siguiente aventura en el mismo mundo: (mundo actualizado, rostros, qué ha cambiado). `story`: lo que ha
    pasado; `people`: «Nombre (papel)» de los personajes que ya existen; `change`: la carta de «El mundo cambia».
    Lanza OSError si Ollama falla y ValueError si no responde JSON."""
    old = setup["mundo"]
    by_card = story_mode(setup, spread)
    props = schema(False, [c["posicion"] for c in spread], story=by_card)["properties"]
    keep = [*ROLES, "arranque", "mision", "localizaciones", "secreto", "objetivo_final", "resumen", "situacion", "amenaza_vigente",
            "amenaza_acecho", *((["elementos"] if by_card else ["lecturas"]) if spread else [])]
    props = {k: props[k] for k in keep} | {"cambio": _TEXT}
    prompt = NEXT_PROMPT.format(
        genres=kinds(setup), tone=tone_line(setup), scale=scale_rule(setup) + " " + seeds(setup),
        fantasy=fantasy_rule(setup), world=narrator_view(old),
        cliches=(cliches(setup, seeded) + "\n" + elements.seed_line(list(seeded))).strip(),
        premise=premise(setup), looks_rule=looks_rule(),
        start=starts.world_line(setup.get("comienzo_tipo", ""), festive=not cliches(setup, seeded)),
        partida=PARTIDA_RULE[0].upper() + PARTIDA_RULE[1:],
        story=story or "(sin resumen)", people=", ".join(people) or "ninguno", player=player_line(setup),
        change=label(change["carta"], change["invertida"]), names=old.get("estilo_nombres", ""),
        finished=finished_line(old, here),
        cards=cards_block(setup, spread),
        banned=", ".join([*BANNED_NAMES, *used]), language=LANGUAGE, ages=age_rule(setup), **names_fields(setup),
        places=places_rule(setup, first_places(setup), plots.main(setup)["roles"], " nuevos", used=used), **plot_fields(setup))
    data = client.chat_json([Message("user", prompt)], {"type": "object", "properties": props, "required": list(props)},
                            temperature=0.8, max_tokens=WORLD_TOKENS + ELEMENT_TOKENS * len(spread) * by_card)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    fresh, faces = parse(data, plots.main(setup)["roles"])
    fresh["localizaciones"] = fresh["localizaciones"][:first_places(setup)]
    readings = data.get("lecturas") if isinstance(data.get("lecturas"), dict) else {}
    made = story_elements(data, spread) if by_card else []
    for c in spread:
        c["lectura"] = next((f"{e['nombre']}: {e['que_es']}" for e in made if e["n"] == c["n"]),
                            _text(readings.get(c["posicion"], ""), 30))
    world = dict(old) | {k: fresh[k] for k in NEXT_FIELDS} | {"tirada": spread_lines(spread, titles(setup))}
    world["elementos"] = made
    return world, faces, _text(data.get("cambio", ""), 45)


# --- nombres prohibidos o ya usados: Gemma a veces ignora la lista, así que se revisa después ---

RENAME_SCHEMA = {"type": "object", "properties": {"nombres": {"type": "array", "items": {
    "type": "object", "properties": {"viejo": _TEXT, "nuevo": _TEXT}, "required": ["viejo", "nuevo"]}}},
    "required": ["nombres"]}


NAMES_PROMPT = """\
Propón {n} nombres de pila para el protagonista de una historia de rol.
Tipo de historia: {kinds}.{tone} Pronombres del protagonista: {pron}.
- Que encajen con la época, el lugar y la cultura de la ambientación de esa historia.
- Variados entre sí: distintos sonidos y largos. Fáciles de leer y poco gastados.
- {gender}
- Prohibidos: {banned}.
Solo el nombre de pila, sin apellidos ni títulos."""


# La descripción del protagonista (Miguel, 9 dic: «menos lírica y más concisa; no depende del tono ni del narrador,
# solo de la ambientación»; «neutras, que sirvan de prompt: solo vestuario y peinado según la ambientación»): una
# ficha llana de lo que se ve. Ya no lee la situación del mundo (va con la voz del
# narrador), ni el tipo de historia, la carta de personalidad o las frases de «Tu personaje» (se tiñen del tono)
LOOKS_PROMPT = """\
Describe el aspecto del protagonista de una historia de rol como en una ficha, para que el narrador y el retratista \
lo recuerden igual toda la partida. Una o dos frases, como mucho 30 palabras, en tercera persona y sin su nombre: \
edad aparente, complexión, cara, peinado, ropa y un rasgo que lo distinga. La ambientación decide solo la ropa, el \
peinado y lo que lleva encima; cuerpo y cara, descritos de forma neutra. Empieza por {start}.
Ambientación: {setting}.
{player}Pronombres: {pron}: concuerda el género gramatical.
Estilo llano y concreto, solo lo que se ve: sin metáforas, comparaciones ni adjetivos vacíos («misterioso», \
«enigmático»), y sin hablar de su carácter, su pasado, sus gestos ni su forma de moverse. El tono de la historia y la \
voz del narrador no cuentan aquí.
{language}"""
LOOKS_STARTS = ["su edad y su complexión", "su cara y su peinado", "su ropa"]


def _ask(client, prompt: str, key: str, value: dict, temperature: float, max_tokens: int):
    """Una petición corta a la IA que responde {key: valor}: el valor, o None si no responde JSON (los botones de
    sugerir se quedan vacíos en vez de fallar). Lanza OSError si la IA falla."""
    schema = {"type": "object", "properties": {key: value}, "required": [key]}
    try:
        data = client.chat_json([Message("user", prompt)], schema, temperature=temperature, max_tokens=max_tokens)
    except ValueError:
        return None
    return data.get(key) if isinstance(data, dict) else None


def _list_of(n: int) -> dict:
    """Esquema de una lista de exactamente `n` textos."""
    return {"type": "array", "items": {"type": "string"}, "minItems": n, "maxItems": n}


def looks_setting(setup: dict) -> str:
    """La ambientación para la descripción del protagonista: las elegidas (con cómo se nota cada una), el matiz y la
    idea del mundo que escribió el jugador (portraits.own_world). Sin el tipo de historia ni el tono."""
    parts = setting_looks(setup)
    if setup.get("ambientacion_matiz"):
        parts.append(f"matiz: {setup['ambientacion_matiz']}")
    idea = str(setup.get("situacion") or "").strip()
    if idea:
        parts.append(f"idea del jugador: {idea[:200]}")
    return "; ".join(parts) or "libre"


def describe_protagonist(client, setup: dict, rng=random) -> str:
    """Una descripción del aspecto del protagonista que encaja con la ambientación (el botón «Proponer descripción»):
    queda en historia.md como su aspecto, la referencia del narrador y de su retrato. Llana y corta, sin el tono ni la
    voz del narrador (Miguel, 9 dic). Lanza OSError si la IA falla."""
    known = [f"Edad: {setup['edad']}" if setup.get("edad") else "",
             f"Lo que ya dice de su aspecto (respétalo y complétalo): {setup['aspecto']}" if setup.get("aspecto") else "",
             creatures.player_rule(setup)]
    prompt = LOOKS_PROMPT.format(start=rng.choice(LOOKS_STARTS), setting=looks_setting(setup),
                                 player="".join(f"{k.rstrip('. ')}.\n" for k in known if k),
                                 pron=setup.get("pronombres") or "ella", language=LANGUAGE)
    return _text(_ask(client, prompt, "descripcion", {"type": "string"}, 0.8, 200) or "", 40)


DEFINERS_PROMPT = """\
Escribe el contexto del protagonista de una historia de rol a partir de una tirada de tarot: una carta para cada \
una de sus tres frases. Contexto personal, no trama: nada de secretos, traiciones ni giros. Frases \
sencillas en primera persona, de 4 a 12 palabras, como las diría alguien normal: concretas, sin metáforas ni \
frases de póster, sin describir su aspecto ni nombrar las cartas. La carta inspira el contenido, no el tono:
- eres: quién es en este mundo, con detalles propios de él: su oficio, su lugar en la familia o el pueblo, su \
fama, su pasado, un vínculo o un rasgo que le define («soy pescadora en el puerto», «soy la hija del alcalde»).
- pesa: algo de su vida hasta ahora que aún le importa, que valga en cualquier historia («dejé a mi hermano atrás»).
- buscas: qué quiere de verdad, algo humano y universal («demostrar que valgo tanto como mi madre»).
Tipo de historia: {kinds}. Mundo: {world}.
Protagonista: {player}.
{cards}{keep}{seeds}{language}"""


def definer_seeds(setup: dict, keys: list[str], rng=random) -> str:
    """Ideas para las frases que se tiran, con las del tono elegido (DEFINER_TONES; sin tono, «neutro»):
    «Quién eres» de un tipo sorteado (EGO_KINDS; el oficio es universal y suma una idea del tono), «Tu pasado» y
    «Qué quieres» con 3 del tono y 1 de la bolsa universal. Solo inspiración."""
    tone = DEFINER_TONES.get(setup.get("registro", ""), DEFINER_TONES["neutro"])
    lines = [f"Escríbelas en {tone['regla']}.\n"] if tone["regla"] else []
    for k in (k for k in DEFINERS if k in keys):
        if k == "eres":
            kind = rng.choice(list(EGO_KINDS))
            head = f"Para eres, esta vez {EGO_KINDS[kind]}"
            own, common, n_own = ((tone["oficio"], DEFINER_SEEDS["eres"], 1) if kind == "oficio"
                                  else (tone[kind], [], 4))
        else:
            head, own, common, n_own = f"Ideas para {k}", tone[k], DEFINER_SEEDS[k], 3
        picked = rng.sample(own, min(n_own, len(own)))
        picked += rng.sample(common, min(4 - len(picked), len(common)))
        lines.append(f"{head}: {', '.join(picked)} (solo ideas: varíalas, mézclalas, inventa otras y ajusta el género).\n")
    return "".join(lines)


def roll_definers(client, setup: dict, cards: list[dict], keep: dict[str, str], rng=random) -> tuple[dict, dict]:
    """La tirada del personaje (el botón «Tirar cartas»): cada definidor sin escribir, a partir de su carta.
    `cards`: [{"posicion": "eres"|"pesa"|"buscas", "carta", "invertida"}]; `keep`: los que el jugador ya escribió.
    Devuelve (definidores, lecturas). Lanza OSError si la IA falla y ValueError si no responde JSON."""
    world = setup.get("mundo") or {}
    prompt = DEFINERS_PROMPT.format(
        kinds=kinds(setup), world=f"{world.get('nombre', '')}. {world.get('situacion', '')}",
        player=player_line({k: v for k, v in setup.items() if k not in DEFINERS} | {"mundo": None}) or "aún sin describir",
        cards=CARDS_RULE + "\n".join(f"- {c['posicion']}: {label(c['carta'], c['invertida'])}" for c in cards) + "\n",
        keep=("Ya escrito por el jugador (respétalo y que lo nuevo encaje): "
              + "; ".join(f"{DEFINERS[k]}: {v}" for k, v in keep.items() if v) + "\n") if any(keep.values()) else "",
        seeds=definer_seeds(setup, [c["posicion"] for c in cards], rng),
        language=LANGUAGE)
    keys = [c["posicion"] for c in cards]
    schema = {"type": "object", "properties": {
        "definidores": {"type": "object", "properties": {k: _TEXT for k in keys}, "required": keys},
        "lecturas": {"type": "object", "properties": {k: _TEXT for k in keys}, "required": keys}},
        "required": ["definidores", "lecturas"]}
    data = client.chat_json([Message("user", prompt)], schema, temperature=0.9, max_tokens=500)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    pick = lambda key, words: {k: _text(str((data.get(key) or {}).get(k, "")), words) for k in keys}
    return pick("definidores", 25), pick("lecturas", 30)


CONCEPTS_PROMPT = """\
Propón {n} ideas de partida para una historia de rol interactiva, una frase cada una (máximo 25 palabras).
Tipo de historia: {kinds}.{tone}
- Cada idea: quién es el protagonista (sin nombre), qué quiere o qué le pasa y qué lo complica.
- Muy distintas entre sí, concretas y con gancho; nada de profecías, elegidos ni salvar el mundo.
- Sin nombres propios de personas ni lugares.
{language}"""


def suggest_concepts(client, setup: dict, n: int = 3) -> list[str]:
    """Ideas de partida en una frase para «¿De qué va tu historia?», con lo marcado en el formulario.
    Lanza OSError si la IA falla."""
    tone = "".join([f" Tono: {setup['registro']}." if setup.get("registro") else "",
                    f" Detalles: {setup['tono']}." if setup.get("tono") else ""])
    prompt = CONCEPTS_PROMPT.format(n=n, kinds=kinds(setup), tone=tone, language=LANGUAGE)
    ideas = _ask(client, prompt, "ideas", _list_of(n), 1.0, 400)
    ideas = [" ".join(str(i).split()) for i in ideas] if isinstance(ideas, list) else []
    return [i[:300] for i in ideas if i][:n]


def suggest_names(client, setup: dict, used: list[str] = (), n: int = 6) -> list[str]:
    """Nombres para el protagonista que encajan con la historia elegida (el botón «Sugerir nombres» del creador).
    Cada llamada da otros: temperatura alta y los ya usados, prohibidos. Lanza OSError si la IA falla."""
    pron = setup.get("pronombres") or "ella"
    # todos del género elegido (Miguel, 7 dic: que a una chica no le salga un nombre de chico)
    gender = {"ella": "Todos de mujer: ninguno de hombre ni que suene a hombre.",
              "él": "Todos de hombre: ninguno de mujer ni que suene a mujer."}.get(
        pron, "Nombres que no marquen género (valen para cualquiera).")
    world = setup.get("mundo") or {}
    if world.get("estilo_nombres"):  # con el mundo ya creado, que suenen como los de ese mundo
        gender += f" Que suenen como los de este mundo ({world.get('nombre', '')}): {world['estilo_nombres']}."
    prompt = NAMES_PROMPT.format(n=n, kinds=kinds(setup), pron=pron, gender=gender,
                                 tone=(f" Idea: {setup['concepto']}." if setup.get("concepto") else "")
                                 + (f" Detalles: {setup['tono']}." if setup.get("tono") else ""),
                                 banned=", ".join([*BANNED_NAMES, *used]))
    names = _ask(client, prompt, "nombres", _list_of(n), 1.0, 200)
    out = []
    for name in names if isinstance(names, list) else []:
        name = " ".join(str(name).split()).strip(" .,;")
        if 0 < len(name) <= 30 and len(name.split()) <= 2 and not _clashes(name, [*BANNED_NAMES, *out]):
            out.append(name)
    return out[:n]


def _clashes(name: str, forbidden: list[str]) -> bool:
    """Igual a uno prohibido, o una variante («Vark» / «Varkas»): uno empieza por el otro (4 letras o más)."""
    n = name.strip().lower()
    for f in (f.strip().lower() for f in forbidden):
        if n == f or (min(len(n), len(f)) >= 4 and (n.startswith(f) or f.startswith(n))):
            return True
    return False


def _replace_names(value, mapping: dict[str, str]):
    """Sustituye cada nombre viejo por el nuevo en todos los textos (palabras completas)."""
    if isinstance(value, str):
        for old, new in mapping.items():
            value = re.sub(rf"\b{re.escape(old)}\b", new, value)
        return value
    if isinstance(value, list):
        return [_replace_names(v, mapping) for v in value]
    if isinstance(value, dict):
        return {k: _replace_names(v, mapping) for k, v in value.items()}
    return value


def _samey_places(places: list[str], worn: list[str]) -> list[str]:
    """Lugares que llevan una palabra gastada o una que ya lleva otro lugar del mismo mundo («Barrio Olmo» y
    «Barrio Sur»: el segundo). Sin IA."""
    banned, seen, out = {w.lower() for w in worn}, set(), []
    for place in places:
        words = {w.lower() for w in _place_words(place)}
        if words & (banned | seen):
            out.append(place)
        seen |= words
    return out


def rename_repeated(client, world: dict, faces: list[dict], forbidden: list[str],
                    setup: dict | None = None) -> tuple[dict, list[dict]]:
    """Si el mundo trae nombres prohibidos o ya usados, pide otros nuevos en una llamada corta y los sustituye.
    También los lugares que se parecen entre sí o llevan palabras gastadas (Miguel, 9 dic). Si esa llamada falla, se
    queda como estaba (mejor un nombre repetido que no poder empezar)."""
    places = [p.partition(":")[0].strip() for p in world["localizaciones"]]
    names = [world["nombre"], *(f["nombre"] for f in faces), *places,
             # los elementos de la tirada también (auditoría, 9 dic): «la ermita del glaciar» podía repetir otra partida
             *(e["nombre"] for e in world.get("elementos", []) if isinstance(e, dict) and e.get("nombre"))]
    worn = worn_words(forbidden, setup)
    samey = _samey_places(places, worn)
    repeated = [n for n in dict.fromkeys(names) if n and (_clashes(n, forbidden) or n in samey)]
    if not repeated:
        return world, faces
    taken = {w.lower() for p in places if p not in samey for w in _place_words(p)} | {w.lower() for w in worn}
    pron = {f["nombre"]: f.get("pronombres", "") for f in faces}  # una persona, con su género (Miguel, 7 dic)
    shown = [f"{n} ({pron[n]})" if pron.get(n) else n for n in repeated]
    prompt = (f"Estos nombres de una historia ya están usados o prohibidos: {', '.join(shown)}. Para cada uno, "
              f"inventa otro nuevo del mismo tipo (persona, lugar o mundo) y, si es persona, del mismo género, con "
              f"este estilo: {world['estilo_nombres']}. "
              f"No uses ninguno de estos, ni variantes parecidas: {', '.join([*forbidden, *names])}."
              + (f" Los lugares, con otra forma de nombre y sin estas palabras: {', '.join(sorted(taken))}." if samey else "")
              + " Devuelve solo JSON.")
    try:
        data = client.chat_json([Message("user", prompt)], RENAME_SCHEMA, temperature=0.9, max_tokens=300)
        pairs = data.get("nombres", []) if isinstance(data, dict) else []
    except (OSError, ValueError):
        return world, faces
    mapping = {}
    for pair in pairs:
        if not isinstance(pair, dict):
            continue
        old, new = str(pair.get("viejo", "")).strip(), _text(pair.get("nuevo", ""), 5)
        if old in repeated and new and not _clashes(new, [*forbidden, *names]) and not (
                old in samey and {w.lower() for w in _place_words(new)} & taken):
            mapping[old] = new
            taken |= {w.lower() for w in _place_words(new)} if old in samey else set()
    return _replace_names(world, mapping), _replace_names(faces, mapping)


# --- lo que ve cada uno ---

def _place_names(world: dict) -> list[str]:
    return [p.partition(":")[0].strip() for p in world.get("localizaciones", [])]


def face_age(face: dict) -> str:
    """Los años de un rostro para el paso Mundo (Miguel): su «edad» o, en los mundos de antes, la que diga su aspecto."""
    found = re.search(r"\d{1,3}", face.get("edad", "")) or re.search(r"(\d{1,3}) años", face.get("aspecto", ""))
    return found.group(1) if found and found.lastindex else (found.group(0) if found else "")


def role_line(face: dict) -> str:
    """Qué es en el mundo, para el paso Mundo: su oficio, sin manías ni carácter (Miguel). Los mundos de antes no lo
    tienen: lo primero de «quien», hasta la primera coma o punto y coma."""
    return face.get("oficio") or re.split(r"[;,.:]", face.get("quien", ""), maxsplit=1)[0].strip()


def public_view(world: dict, faces: list[dict], names: dict[str, str] = POSITIONS) -> str:
    """El mundo en Markdown para enseñarlo al jugador: sin el secreto ni lo que ocultan los rostros.
    `names`: cómo se llama cada parte según la trama (ver titles)."""
    lines = [f"### {world['nombre']}", *([f"*{world['resumen']}*", ""] if world.get("resumen") else []),
             world["situacion"], "",
             f"**{names['amenaza_vigente']}:** {world['amenaza_vigente']}", "",
             f"**{names['amenaza_acecho']}:** se descubre jugando.", "", "**Rostros**"]
    for p in faces:  # quién es, como en su ficha: su papel, sus motivos y lo que oculta se descubren jugando
        lines.append(f"- **{p['nombre']}**" + (f": {role_line(p)}" if role_line(p) else ""))
    lines += ["", f"**Empiezas en** {world['ubicacion'].rstrip('. ')}: {world['objetivo']}", "",
              f"**Misión:** {world['mision']}", "",
              "**Lugares de la misión:** " + ", ".join(_place_names(world)), "",
              "*El narrador guarda un secreto sobre este mundo.*"]
    return "\n".join(lines)


def world_card(world: dict, faces: list[dict], names: dict[str, str] = POSITIONS) -> dict:
    """Lo mismo que public_view, por partes, para que la página lo enseñe ordenado (sin el secreto)."""
    return {"nombre": world["nombre"], "resumen": world.get("resumen", ""), "situacion": world["situacion"],
            # lo que acecha no sale ni tapado (Miguel, 7 dic): la página solo dice que hay algo más
            "amenazas": [{"titulo": names["amenaza_vigente"], "texto": world["amenaza_vigente"]}],
            # de los rostros, quién es (lo mismo que su ficha): su papel, sus motivos y lo que oculta se descubren jugando
            # (Miguel: en el resumen, solo su lugar en el mundo; ni manías ni carácter)
            "rostros": [{"nombre": p["nombre"], "quien": role_line(p), "contigo": p.get("contigo", ""), "edad": face_age(p),
                         "romance": p["papel"].endswith(ROMANCE_ROLE[1])} for p in faces],
            "inicio": f"{world['ubicacion'].rstrip('. ')}: {world['objetivo']}", "mision": world["mision"],
            "donde": world["ubicacion"].rstrip(". "), "primero": world["objetivo"].rstrip(". "),
            "motivo": world.get("motivo", "").rstrip(". "), "quien_propone": "" if world.get("comienzo") == "solo" else world.get("rostro_mision", ""), "causa": world.get("causa", ""),
            "comienzo": starts.name(world.get("comienzo", "")), "partida": world.get("partida", ""),
            "objetivo_final": world.get("objetivo_final", ""), "lugares": _place_names(world),
            "forma": world.get("forma", ""),  # la página explica los actos solo en la forma 3
            "gancho": world.get("gancho", "")}


def narrator_view(world: dict, names: dict[str, str] = POSITIONS) -> str:
    """La parte fija del mundo para el narrador: no cambia de un turno a otro, así Ollama la reutiliza (caché).
    Los rostros le llegan como fichas de personaje; el lugar actual y el paso de la aventura, aparte."""
    return "\n".join([
        f"Mundo: {world['nombre']}. {world['situacion']}",
        *([f"Qué llevó a esta situación: {world['causa']}"] if world.get("causa") else []),
        *([f"Las criaturas de este mundo y sus reglas (respétalas siempre): {world['criaturas']}"]
          if world.get("criaturas") else []),
        f"{names['amenaza_vigente']}: {world['amenaza_vigente']}",
        f"{names['amenaza_acecho']} (aún no ha estallado; anúncialo con señales): {world['amenaza_acecho']}",
        f"Estilo de nombres (úsalo para cualquier personaje nuevo): {world['estilo_nombres']}",
        *([f"De dónde parte el protagonista: {world['partida']}"] if world.get("partida") else []),
        *([f"Misión: {world['mision']}"] if world.get("mision") else []),  # en el modo libre, sin misión
        *([f"Objetivo final de la aventura (fijo: todo el camino lleva hacia él): {world['objetivo_final']}"]
          if world.get("objetivo_final") else []),
        f"Secreto (solo lo sabes tú; desvélalo con pistas, poco a poco): {world['secreto']}",
    ])


def place_line(world: dict | None, place: str) -> str:
    """«Lugar actual: …», con su descripción si es uno de los lugares de la misión (su objetivo, no: ya va en la
    línea del paso, y repetido era una meta más que atender)."""
    if not place:
        return ""
    for entry in (world or {}).get("localizaciones", []):
        if entry.partition(":")[0].strip().lower() == place.strip().lower():
            return f"Lugar actual: {entry.partition('|')[0].strip()}"
    return f"Lugar actual: {place}"


def first_places(setup: dict) -> int:
    """Lugares que se piden al crear la aventura: los de la misión (3) o, con duración, los del acto I."""
    return act_sizes(setup["duracion"])[0] if setup.get("duracion") in DURATIONS else 3  # se crea con forma 3
