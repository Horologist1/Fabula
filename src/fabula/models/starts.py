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
# partida: lo que el punto de partida del protagonista tiene que contar en este tipo (world "partida": Miguel, 9 dic:
# «que el prólogo te dé contexto: si eres un recién llegado, si vives aquí, qué estabas haciendo») ·
# prologo: la guía del primer turno ({player}, {place}, {people}, {threat}) · aperturas: cómo puede abrir
# (si no tiene, las de siempre: steps.OPENINGS) · gente: si se pueden sumar las aperturas del estilo del narrador
TYPES = {
    "rutina": {
        "nombre": "Tu rutina se rompe",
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
        "partida": "por qué se fue, cuánto tiempo ha pasado y por qué vuelve ahora (o, si despierta allí, lo último que recuerda)",
        "ayuda": "vuelves a un sitio de tu pasado después de años, o despiertas allí sin saber cómo has llegado",
        "mundo": "vuelve a casa o a un lugar de su pasado después de mucho tiempo, o despierta allí sin saber cómo llegó; "
                 "la ubicacion es ese lugar",
        "prologo": "{player} vuelve a {place} después de mucho tiempo, o despierta allí sin recordar cómo llegó (lo que "
                   "encaje con su historia): lo que ha cambiado, lo que sigue igual y alguien que le reconoce (con "
                   "nombre: {people}). Lo que ha cambiado tiene que ver con esto: {threat}",
        "aperturas": ("con lo primero que ve distinto", "con alguien que le reconoce antes de que {player} le reconozca",
                      "con un despertar en un sitio que no es el suyo", "con algo que sigue exactamente igual"),
        "gente": True,
    },
    "publico": {
        "nombre": "En público",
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

# los que le van a cada trama (pesan x3) y los que no le van nada (fuera del sorteo; el jugador sí puede elegirlos)
FAVORITES = {
    "aventura": ("accion", "grupo", "forastero", "encargo"),
    "romance": ("rutina", "forastero", "regreso", "publico"),
    "misterio": ("encargo", "regreso", "forastero", "solo"),
    "terror": ("solo", "regreso", "forastero", "grupo"),
    "thriller": ("accion", "solo", "encargo", "publico"),
    "cozy": ("rutina", "grupo", "forastero", "regreso"),
    "venganza": ("regreso", "solo", "encargo"),
    "golpe": ("encargo", "grupo", "accion"),
    "secretos": ("regreso", "rutina", "publico"),
    "intriga": ("publico", "encargo", "forastero"),
    "supervivencia": ("solo", "accion", "grupo"),
    "competicion": ("publico", "grupo", "rutina"),
}
CLASHES = {"cozy": ("solo", "accion")}
# y los de cada ambientación (pesan x2), por palabra como en ideas.SETTING_SEEDS
SETTING_FAVORITES = {
    "instituto": ("rutina", "grupo", "publico"), "guerra": ("grupo", "accion", "solo"),
    "postapocal": ("solo", "grupo", "forastero"), "cuento": ("forastero", "rutina", "regreso"),
    "fantas": ("forastero", "grupo", "encargo"), "ciencia ficci": ("grupo", "regreso", "accion"),
    "cyberpunk": ("encargo", "accion", "solo"), "histór": ("publico", "regreso", "encargo"),
    "urbana": ("rutina", "accion", "encargo"), "rural": ("rutina", "regreso", "forastero"),
}
RECENT_KEEP = 3   # arranques guardados de las últimas partidas
RECENT_AVOID = 2  # los que no se repiten al sortear


def options() -> list[dict]:
    """Para el formulario: [{clave, nombre, ayuda}], con «Sorpresa» primero."""
    return ([{"clave": SURPRISE, "nombre": "Sorpresa", "ayuda": "uno que encaje con tu historia, distinto de los últimos"}]
            + [{"clave": k, "nombre": t["nombre"], "ayuda": t["ayuda"]} for k, t in TYPES.items()])


def name(key: str) -> str:
    return TYPES.get(key, {}).get("nombre", "")


def choose(setup: dict, plot: str, rng=random, avoid=()) -> str:
    """El arranque de este mundo: el que eligió el jugador o uno sorteado según la trama y la ambientación, sin los de
    `avoid` (los últimos) salvo que no quede otro."""
    if setup.get("comienzo") in TYPES:
        return setup["comienzo"]
    settings = " ".join(setup.get("ambientacion") or []).lower()
    weights = {}
    for key in TYPES:
        if key in CLASHES.get(plot, ()):
            continue
        weights[key] = 3 if key in FAVORITES.get(plot, ()) else 1
        weights[key] *= 2 if any(word in settings and key in keys for word, keys in SETTING_FAVORITES.items()) else 1
    pool = {k: w for k, w in weights.items() if k not in avoid} or weights
    keys = list(pool)
    return rng.choices(keys, weights=[pool[k] for k in keys])[0]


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
