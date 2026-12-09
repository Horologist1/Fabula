"""Cómo empieza la partida: el tipo de arranque (Miguel, 7 dic: «las introducciones son todas similares»).

Antes el prólogo seguía siempre la misma receta: un día normal en tu casa o tu trabajo, llega alguien que conoces con
la mala noticia y acaba con tu primer paso (en 11 partidas de prueba, las 11 igual). Ahora cada mundo tiene un tipo de
arranque, que cambia el mundo (dónde empiezas, si conoces a alguien) y el prólogo (quién está contigo y cómo se abre).

- Por defecto se sortea según la trama principal y la ambientación (FAVORITES, SETTING_FAVORITES pesan más) y sin
  repetir los de las últimas partidas (arranques_usados.json junto a las partidas). El jugador puede elegirlo en el
  formulario («Cómo empiezas», setup "comienzo"); la siguiente aventura vuelve a sortearse, sin repetir el anterior.
- El tipo se guarda en el mundo (world "comienzo"); los mundos de antes no lo tienen y siguen con «Tu rutina se rompe».
- Todo es guía para la IA, no una jaula. Sin fiestas ni festivales (Miguel: salían demasiado).
"""
import json
import random
from pathlib import Path
from fabula.models import files

SURPRISE = "sorpresa"
DEFAULT = "rutina"  # el de siempre: los mundos de antes de los tipos de arranque

# nombre y ayuda: lo que ve el jugador · mundo: cómo es el arranque (va al prompt del mundo) ·
# cierre: lo que el final responde al arranque (Miguel, 9 dic) ·
# partida: lo que el punto de partida del protagonista tiene que contar en este tipo (world "partida": Miguel, 9 dic:
# «que el prólogo te dé contexto: si eres un recién llegado, si vives aquí, qué estabas haciendo») ·
# prologo: la guía del primer turno ({player}, {place}, {people}, {threat}) · aperturas: cómo puede abrir
# (si no tiene, las de siempre: steps.OPENINGS) · gente: si se pueden sumar las aperturas del estilo del narrador
TYPES = {
    "rutina": {
        "nombre": "Tu rutina se rompe",
        "cierre": "su vida de siempre ya no es la misma: qué ha cambiado en su día a día",
        "partida": "cuánto lleva viviendo allí, de qué vive y qué estaba haciendo cuando empieza todo",
        "ayuda": "un día normal en tu casa o tu trabajo, hasta que algo lo rompe",
        "mundo": "empieza en su casa o su trabajo, en un día normal que la amenaza rompe; la ubicacion es ese sitio de siempre",
        "prologo": "Que se vea la vida de {player} en {place}, con alguien de su vida diaria (con nombre: {people}), "
                   "y cómo le toca esto: {threat}",
        "aperturas": (),
        "gente": True,
    },
    "solo": {
        "nombre": "Solo y en apuros",
        "cierre": "con quién sale de esto, o si elige seguir por su cuenta",
        "partida": "cómo ha acabado así: qué estaba haciendo antes y qué salió mal",
        "ayuda": "perdido, herido, escondido o encerrado, sin nadie a tu lado; la primera persona llega después",
        "mundo": "empieza solo y en apuros (perdido, herido, escondido, encerrado o huyendo) por culpa de la amenaza; "
                 "la ubicacion es ese sitio difícil, no su casa",
        "prologo": "{player} está solo en {place}: nadie a su lado este turno (como mucho, una voz lejana o alguien que "
                   "pasa sin verle). Que se entienda el apuro y por qué ha acabado así: {threat}",
        "aperturas": ("con lo primero que nota: frío, dolor, oscuridad o silencio", "con lo que tiene a mano y lo que le falta",
                      "con un ruido que se acerca", "con el último recuerdo antes de acabar aquí, en una frase"),
        "gente": False,
    },
    "accion": {
        "nombre": "En plena acción",
        "cierre": "lo que empezó a la carrera se resuelve, y se entiende por fin todo lo que estaba en juego aquel primer día",
        "partida": "qué estaba haciendo y por qué se ha metido en esto",
        "ayuda": "a mitad de una huida, una pelea o un robo; lo que ha pasado se entiende sobre la marcha",
        "mundo": "empieza en mitad de algo que ya está pasando (una huida, una pelea, un robo, un rescate) por culpa de la "
                 "amenaza; la ubicacion es donde ocurre",
        "prologo": "Empieza a mitad: {player} ya está haciendo algo arriesgado en {place}, y lo de antes se entiende "
                   "sobre la marcha, en pocas frases. Si alguien va con {player}, una línea basta para saber quién es. "
                   "Detrás de todo, esto: {threat}",
        "aperturas": ("con un movimiento, sin presentar antes el lugar", "con un grito o una orden",
                      "con algo que cae, se rompe o estalla", "con un obstáculo delante y poco tiempo"),
        "gente": False,
    },
    "grupo": {
        "nombre": "Con tu grupo",
        "cierre": "el grupo sale de esto unido o roto, y qué lugar ocupa ahora en él",
        "partida": "qué es el grupo, qué hacen juntos y qué pinta el protagonista en él",
        "ayuda": "ya vas con otros (una caravana, una tripulación, tu banda, tu clase) desde la primera línea",
        "mundo": "empieza con su grupo (una caravana, una tripulación, su banda, su clase o su cuadrilla); uno de los "
                 "rostros puede ser del grupo; la ubicacion es donde está el grupo ahora",
        "prologo": "{player} está con su grupo en {place}: presenta a dos o tres de ellos, con nombre ({people}), "
                   "y cómo les toca esto a todos: {threat}",
        "aperturas": ("con el grupo a mitad de algo que hacen juntos", "con una discusión entre ellos",
                      "con una broma que se corta", "con alguien del grupo que falta"),
        "gente": True,
    },
    "forastero": {
        "nombre": "Forastero",
        "cierre": "si se queda o se va, y qué es ahora para la gente de aquí",
        "partida": "de dónde viene, a qué ha venido (de paso, por trabajo, huyendo, buscando a alguien o para quedarse) y cuándo llegó",
        "ayuda": "acabas de llegar a un sitio donde nadie te conoce",
        "mundo": "acaba de llegar a un sitio donde nadie le conoce (de paso, por trabajo, huyendo o buscando a alguien); "
                 "ningún rostro le conoce aún, y su «contigo» dice cómo se cruzará con él",
        "prologo": "{player} acaba de llegar a {place} y nadie le conoce: lo que ve de nuevo, cómo le miran y alguien "
                   "que le habla por primera vez (con nombre: {people}). Que note pronto que algo pasa: {threat}",
        "aperturas": ("con la llegada: el camino, la puerta, la estación o el muelle", "con la primera persona que le mira raro",
                      "con lo que esperaba encontrar y no está", "con una costumbre del lugar que no entiende"),
        "gente": True,
    },
    "encargo": {
        "nombre": "El encargo",
        "cierre": "si cumple el trato, lo rompe o lo cambia, y qué le cuesta",
        "partida": "a qué se dedica y por qué le buscan precisamente a él",
        "ayuda": "alguien que no conoces, o alguien con poder, te cita y te ofrece un trato",
        "mundo": "alguien que no conoce bien, o alguien con poder, le ha citado para ofrecerle un trato o un trabajo; la "
                 "ubicacion es donde se ven; el objetivo, aceptar, negociar o averiguar más",
        "prologo": "A {player} le han citado en {place}: quien le cita (con nombre: {people}) le ofrece el trato, claro: "
                   "qué quiere, qué da a cambio y por qué a {player}. Detrás está esto: {threat}",
        "aperturas": ("con la espera antes de la cita", "con lo que le ofrecen, a bocajarro",
                      "con la primera impresión de quien le cita", "con el aviso que recibió para venir"),
        "gente": True,
    },
    "regreso": {
        "nombre": "El regreso",
        "cierre": "si vuelve a irse o se queda, y si ha cerrado lo que dejó atrás",
        "ayuda": "vuelves a un sitio de tu pasado después de años: tu pueblo, tu antigua casa, tu vieja escuela",
        "partida": "por qué se fue, cuánto tiempo ha pasado y por qué vuelve ahora",
        "mundo": "vuelve a casa o a un lugar de su pasado después de mucho tiempo, y sabe dónde está; la ubicacion es "
                 "ese lugar",
        "prologo": "{player} vuelve a {place} después de mucho tiempo: lo que ha cambiado, lo que sigue igual y "
                   "alguien que le reconoce (con nombre: {people}). Lo que ha cambiado tiene que ver con esto: {threat}",
        "aperturas": ("con lo primero que ve distinto", "con alguien que le reconoce antes de que {player} le reconozca",
                      "con el camino de llegada, que conoce de memoria", "con algo que sigue exactamente igual"),
        "gente": True,
    },
    # antes era la otra mitad de «El regreso»; aparte desde el 9 dic (Miguel: en un acogedor en una aldea «había
    # aparecido sin saber dónde estaba»). Solo sale al azar donde es favorito (ver ONLY_FAVORITE)
    "despertar": {
        "nombre": "Despiertas sin saber dónde",
        "cierre": "recuerda por fin qué pasó antes de despertar, y qué hace con ello",
        "ayuda": "despiertas en un sitio que no reconoces y no recuerdas cómo has llegado",
        "partida": "lo último que recuerda antes de despertar y qué era su vida hasta entonces",
        "mundo": "despierta en un sitio sin recordar cómo llegó (tras un golpe, una fiebre, un sueño o algo peor) y "
                 "tiene que ver con la amenaza; la ubicacion es ese sitio",
        "prologo": "{player} despierta en {place} sin recordar cómo ha llegado: lo primero que nota, lo poco que "
                   "recuerda y una primera pista, o alguien que la trae (con nombre, si es alguien: {people}). Que se "
                   "intuya que tiene que ver con esto: {threat}",
        "aperturas": ("con lo primero que nota al abrir los ojos", "con un sitio que no es el suyo",
                      "con el último recuerdo, cortado a mitad", "con alguien que le mira como si le conociera"),
        "gente": False,
    },
    "publico": {
        "nombre": "En público",
        "cierre": "vuelve a estar delante de la gente, y ahora le miran de otra forma",
        "partida": "por qué está delante de toda esa gente y qué se juega ahí",
        "ayuda": "delante de mucha gente: un juicio, un examen, una competición o un mercado",
        "mundo": "empieza delante de mucha gente (un juicio, un examen, una competición, un mercado o una asamblea; nada "
                 "de fiestas ni festivales); la ubicacion es ese sitio lleno de gente",
        "prologo": "{player} está delante de mucha gente en {place} y todas las miradas pesan. Alguien de su vida está "
                   "allí (con nombre: {people}). En mitad de ese momento asoma esto: {threat}",
        "aperturas": ("con su nombre dicho en voz alta", "con el murmullo antes de que empiece",
                      "con un error delante de todos", "con alguien del público que no debería estar ahí"),
        "gente": True,
    },
}

# Los arranques según la trama, la ambientación y los elementos marcados (Miguel, 9 dic: «que cada ambientación y
# trama tengan peso»). Favoritos de la trama principal x3 (de la segunda, x1.5), de cada ambientación x2, de los
# elementos marcados x1.5; los que no van (de la trama principal o de una ambientación) salen del sorteo.
FAVORITES = {
    "aventura": ("accion", "grupo", "forastero", "encargo"),
    "romance": ("rutina", "forastero", "regreso", "publico"),
    "misterio": ("encargo", "regreso", "forastero", "solo", "despertar"),
    "terror": ("solo", "regreso", "forastero", "grupo", "despertar"),
    "thriller": ("accion", "solo", "encargo", "publico", "despertar"),
    "cozy": ("rutina", "grupo"),  # en un sitio que conoces; forastero y regreso, de vez en cuando
    "venganza": ("regreso", "solo", "encargo"),
    "golpe": ("encargo", "grupo", "accion"),
    "secretos": ("regreso", "rutina", "publico"),
    "intriga": ("publico", "encargo", "forastero"),
    "supervivencia": ("solo", "accion", "grupo"),
    "competicion": ("publico", "grupo", "rutina"),
}
CLASHES = {
    "romance": ("solo", "accion"),
    "cozy": ("solo", "accion"),
    "golpe": ("rutina",),
    "secretos": ("accion",),
    "supervivencia": ("rutina", "publico"),
    "competicion": ("solo",),
}
# las ambientaciones, por un trozo de su nombre (como ideas.SETTING_SEEDS)
SETTING_FAVORITES = {
    "instituto": ("rutina", "grupo", "publico"), "guerra": ("grupo", "accion", "solo"),
    "postapocal": ("solo", "grupo", "forastero"), "cuento": ("forastero", "rutina", "regreso", "despertar"),
    "fantas": ("forastero", "grupo", "encargo"), "ciencia ficci": ("grupo", "regreso", "accion", "despertar"),
    "cyberpunk": ("encargo", "accion", "solo"), "histór": ("publico", "regreso", "encargo"),
    "urbana": ("rutina", "accion", "encargo"), "rural": ("rutina", "regreso", "forastero"),
}
SETTING_CLASHES = {"instituto": ("solo",)}
# una ambientación escrita a mano cuenta como la que más se le parece, por sus palabras («una aldea de pescadores»
# es rural); si no se parece a ninguna, no pesa. Lo escrito manda: sus «no van» también cuentan
SETTING_WORDS = {
    "instituto": ("instituto", "colegio", "escuela", "academia", "universidad", "internado", "campus"),
    "guerra": ("guerra", "frente", "trinchera", "batalla", "ejército", "ejercito", "asedio"),
    "postapocal": ("apocal", "zombi", "ruinas", "páramo", "paramo", "yermo"),
    "cuento": ("cuento", "hada", "encantad", "fábula", "fabula"),
    "fantas": ("fantas", "magia", "mágic", "magic", "dragón", "dragon", "elfo", "brujer", "reino"),
    "ciencia ficci": ("ciencia ficci", "espacial", "espacio", "nave", "planeta", "galaxia", "orbital", "robot",
                      "futur", "sci-fi", "scifi"),
    "cyberpunk": ("cyberpunk", "ciberpunk", "hacker", "neón", "megacorp", "implante"),
    "histór": ("histór", "medieval", "época", "epoca", "siglo", "imperio", "romana", "victorian", "feudal",
               "renacimiento"),
    "urbana": ("urbana", "ciudad", "barrio", "metrópoli", "metropoli", "oficina"),
    "rural": ("rural", "pueblo", "aldea", "granja", "montaña", "pescador", "valle"),
}
# los elementos marcados empujan hacia los arranques que los presentan bien
ELEMENT_FAVORITES = {
    "persecucion": ("accion", "solo"), "cuenta_atras": ("accion", "encargo"), "pasado": ("regreso",),
    "perdida": ("regreso", "rutina"), "protegido": ("grupo", "rutina"), "fiesta": ("publico",),
    "rival": ("publico",), "objeto": ("encargo",), "aliado": ("forastero",), "traicion": ("grupo",),
    "mentor": ("rutina", "grupo"), "profecia": ("publico", "regreso"),
}
# la primera carta de tu tirada, el detonante, empuja un poco (Miguel, 9 dic): x1.5 a lo que sugiere su palo o su
# arcano y su orientación (del derecho, una oportunidad; invertida, una desgracia). No decide: sigue siendo un sorteo
SUIT_FAVORITES = {"Bastos": ("accion", "grupo"), "Copas": ("rutina", "grupo", "regreso"),
                  "Espadas": ("encargo", "publico", "solo"), "Oros": ("encargo", "rutina", "forastero")}
MAJOR_FAVORITES = {"El Loco": ("forastero",), "El Carro": ("accion",), "El Ermitaño": ("solo",),
                   "La Luna": ("despertar",), "El Juicio": ("publico",), "La Rueda de la Fortuna": ("regreso",),
                   "La Torre": ("accion", "solo"), "Los Enamorados": ("rutina",), "El Sol": ("grupo",),
                   "El Emperador": ("encargo",), "El Mundo": ("regreso",)}
UPRIGHT_FAVORITES = ("encargo", "forastero", "regreso")
REVERSED_FAVORITES = ("solo", "accion", "despertar")


def card_favorites(card: dict | None) -> set[str]:
    """Los arranques que sugiere la carta del detonante (ver SUIT_FAVORITES); vacío sin carta."""
    if not card or not card.get("carta"):
        return set()
    name = card["carta"]
    found = set(MAJOR_FAVORITES.get(name, ()))
    found |= {k for suit, keys in SUIT_FAVORITES.items() if name.endswith(" de " + suit) for k in keys}
    return found | set(REVERSED_FAVORITES if card.get("invertida") else UPRIGHT_FAVORITES)


# solo salen al azar si la trama o la ambientación los tiene de favoritos: desorientan, no le van a cualquiera
ONLY_FAVORITE = ("despertar",)
RECENT_KEEP = 3   # arranques guardados de las últimas partidas
RECENT_AVOID = 2  # los que no se repiten al sortear


def options() -> list[dict]:
    """Para el formulario: [{clave, nombre, ayuda}], con «Sorpresa» primero."""
    return ([{"clave": SURPRISE, "nombre": "Sorpresa", "ayuda": "uno que encaje con tu historia, distinto de los últimos"}]
            + [{"clave": k, "nombre": t["nombre"], "ayuda": t["ayuda"]} for k, t in TYPES.items()])


def name(key: str) -> str:
    return TYPES.get(key, {}).get("nombre", "")


def settings_of(setup: dict) -> list[str]:
    """Las ambientaciones de la partida como claves de SETTING_FAVORITES: las marcadas y las escritas a mano que se
    parezcan a una (por SETTING_WORDS); las que no se parecen a ninguna no cuentan."""
    found = []
    for text in setup.get("ambientacion") or []:
        text = str(text).lower()
        for key, words in SETTING_WORDS.items():
            if (key in text or any(w in text for w in words)) and key not in found:
                found.append(key)
    return found


def weights(setup: dict, plot: str, elements=(), following: bool = False, card: dict | None = None) -> dict[str, float]:
    """Lo que pesa cada arranque en el sorteo (ver FAVORITES): {clave: peso}, sin los que no van. `following`: la
    siguiente aventura en el mismo mundo (sin NEXT_BANNED; NEXT_FAVORITES pesan x1.5). `card`: el detonante."""
    second = [p for p in setup.get("trama") or [] if p != plot][:1]
    settings = settings_of(setup)
    drawn = card_favorites(card)
    liked = set(FAVORITES.get(plot, ())) | {k for s in settings for k in SETTING_FAVORITES[s]}
    banned = set(CLASHES.get(plot, ())) | {k for s in settings for k in SETTING_CLASHES.get(s, ())}
    banned |= set(NEXT_BANNED) if following else set()
    found = {}
    for key in TYPES:
        if key in ONLY_FAVORITE and key not in liked:
            continue
        w = 3 if key in FAVORITES.get(plot, ()) else 1
        w *= 1.5 if second and key in FAVORITES.get(second[0], ()) else 1
        w *= 2 if any(key in SETTING_FAVORITES[s] for s in settings) else 1
        w *= 1.5 if any(key in ELEMENT_FAVORITES.get(e, ()) for e in elements) else 1
        w *= 1.5 if following and key in NEXT_FAVORITES else 1
        w *= 1.5 if key in drawn else 1
        found[key] = w
    # una trama y una ambientación que no dejan nada: mejor sin prohibiciones que sin arranque
    return {k: w for k, w in found.items() if k not in banned} or found


def choose(setup: dict, plot: str, rng=random, avoid=(), elements=(), following: bool = False,
           card: dict | None = None) -> str:
    """El arranque de este mundo: el que se pidió (setup "comienzo") o uno sorteado según la trama, la ambientación y
    los elementos marcados (ver weights), sin los de `avoid` (los últimos) salvo que no quede otro."""
    if setup.get("comienzo") in TYPES:
        return setup["comienzo"]
    found = weights(setup, plot, elements, following, card)
    avoid = list(avoid)
    liked = [k for k in FAVORITES.get(plot, ()) if k in found]
    if liked and all(k in avoid for k in liked):  # sin repetir, pero sin quedarse sin los de la trama (acogedor:
        avoid.remove(next(k for k in avoid if k in liked))  # rutina y grupo); vuelve el más antiguo
    pool = {k: w for k, w in found.items() if k not in avoid} or found
    keys = list(pool)
    return rng.choices(keys, weights=[pool[k] for k in keys])[0]


def closing_line(world: dict) -> str:
    """El final responde a cómo empezó (Miguel, 9 dic): una frase para la guía del clímax; "" en los mundos de antes."""
    t = TYPES.get(world.get("comienzo", ""))
    return f" El final responde a cómo empezó todo ({t['nombre'].lower()}): {t['cierre']}." if t else ""


# en la siguiente aventura sigues en el mismo mundo: ya te conocen y sabes dónde estás (Miguel, 9 dic)
NEXT_BANNED = ("forastero", "despertar")
NEXT_FAVORITES = ("rutina", "grupo", "encargo")


FESTIVE_BAN = "; nada de fiestas ni festivales"


def world_line(key: str, festive: bool = False) -> str:
    """Lo que el prompt del mundo pide del arranque (va tras «arranque: objetivo, motivo y ubicacion…»).
    `festive`: el jugador pidió una fiesta (el elemento o sus palabras): entonces no se le prohíbe."""
    t = TYPES.get(key)
    if not t:
        return ""
    return (f" Cómo empieza: {t['mundo'].replace(FESTIVE_BAN, '') if festive else t['mundo']}. "
            f"En la partida, sobre todo: {t['partida']}.")


def recent(path: Path) -> list[str]:
    try:
        keys = json.loads(path.read_text(encoding="utf-8"))
        return [k for k in keys if k in TYPES]
    except (OSError, ValueError, TypeError):
        return []


def remember(path: Path, key: str) -> None:
    if key not in TYPES:
        return
    keys = [*recent(path), key][-RECENT_KEEP:]
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(path, json.dumps(keys))
    except OSError:
        pass
