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
import random
import re
import zlib

from fabula.models.conversation import Message
from fabula.models.feelings import BASE as BASE_FEELINGS
from fabula.models import elements, persona, omens, plots
from fabula.models.narrator_prompt import LANGUAGE, NARRATOR_STYLES
from fabula.models.tarot import conflict, label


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

# Los tres Definidores del protagonista (PLAN.md, 3.2): clave → etiqueta. Frases cortas con dos caras.
DEFINERS = {"eres": "Lo que eres", "pesa": "Lo que te pesa", "buscas": "Lo que buscas"}
# Aptitudes: una por palo, con nombre fijo, y 4 puntos de reparto (0 a 3 en cada una). El jugador puede añadir
# una descripción a cada una (su especialidad: «sobre todo con las manos: forzar cerraduras»)
APTITUDE_POINTS, APTITUDE_MAX = 4, 3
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
DURATIONS = {"corta": (1, 1, 1), "media": (2, 2, 1), "larga": (3, 5, 2)}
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


def new_shape(duration: str, rng=random) -> dict[str, str]:
    """La forma de la aventura de este mundo: {"rotacion": "rostro_…,…", "revelacion_en": "1", "revelacion": clave}.
    «trama» es la revelación de la plantilla (la verdadera cara del adversario, en la mayoría)."""
    pick = lambda items: items[rng.randrange(len(items))]  # randrange: el sorteo de los rostros usa choice
    order = list(FACE_ROTATION)
    for i in range(len(order) - 1, 0, -1):  # barajadas
        j = rng.randrange(i + 1)
        order[i], order[j] = order[j], order[i]
    act2 = DURATIONS.get(duration, (0, 0, 0))[1]
    spots = list(range(1, act2)) if act2 >= 3 else list(range(act2 + 1))  # en las largas, ni pegada al enlace ni al giro
    return {"rotacion": ",".join(order), "revelacion_en": str(pick(spots)),
            "revelacion": pick(["trama", "trama", *REVELATIONS])}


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


def places_rule(setup: dict, count: int, roles: dict[str, str], new: str = "", start: int = 0) -> str:
    """Qué lugares pedir: sin duración, 3 para la misión; con duración, uno por mini-misión, cada uno ligado a su rostro."""
    goals = f"objetivo (qué hay que conseguir allí: {objectives(plots.main(setup)['objetivos'])})"
    text = (f"{count} lugares{new} para la misión, en orden, con nombre, descripcion (lo que se ve, menos de 15 palabras) "
            f"y {goals}. Cada objetivo es un paso hacia el objetivo final de la aventura (lo acerca, lo desbloquea o "
            "aparta un obstáculo): nada de encargos sueltos. Lugares variados y propios de la ambientación (ideas solo "
            f"como inspiración, adáptalas o inventa otros: {_sample(PLACE_SEEDS, 4)}); nada de tabernas ni posadas de "
            "relleno, salvo que la historia lo pida.")
    duration = setup.get("duracion")
    if duration not in DURATIONS:
        return text
    rotation = setup.get("rotacion") or (setup.get("mundo") or {}).get("rotacion", "")
    faces = mission_faces(duration, rotation)[start:start + count]
    return text + " Cada lugar es una mini-misión que gira en torno a un rostro: " + "; ".join(
        f"el {i + 1}.º, a quien {roles.get(k, k)}" for i, k in enumerate(faces)) + "."


_TEXT = {"type": "string"}
# los pronombres de cada personaje, aparte del aspecto: si el aspecto no lo dejaba claro, el retrato podía salir
# del otro género
PRONOUN_VALUES = ["ella", "él", "elle"]
_PERSON = {"type": "object", "properties": {**{k: _TEXT for k in ("nombre", "quien", "aspecto", "aparenta", "quiere",
                                                                  "oculta")},
                                            "pronombres": {"type": "string", "enum": PRONOUN_VALUES}},
           # el aspecto, obligatorio: gemma4:26b lo dejaba vacío, y sin él no hay retrato
           "required": ["nombre", "quien", "aspecto", "aparenta", "quiere", "oculta", "pronombres"]}
_FEELING = {"type": "object", "properties": {"nombre": _TEXT, "oculto": {"type": "boolean"}},
            "required": ["nombre", "oculto"]}


def schema(romance: bool, positions: list[str] = ()) -> dict:
    """Forma exacta del JSON. Con romance, se pide además el interés romántico; con tirada, una lectura por carta."""
    props = {
        "nombre": _TEXT, "situacion": _TEXT, "amenaza_vigente": _TEXT, "amenaza_acecho": _TEXT,
        "estilo_nombres": _TEXT,
        **{key: _PERSON for key in ROLES},
        "arranque": {"type": "object", "properties": {k: _TEXT for k in ("objetivo", "motivo", "ubicacion")},
                     "required": ["objetivo", "motivo", "ubicacion"]},
        "mision": {"type": "object", "properties": {"descripcion": _TEXT, "rostro": _TEXT},
                   "required": ["descripcion", "rostro"]},
        "localizaciones": {"type": "array", "items": {"type": "object", "properties": {
            k: _TEXT for k in ("nombre", "descripcion", "objetivo")}, "required": ["nombre", "descripcion", "objetivo"]}},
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
    if positions:
        props["lecturas"] = {"type": "object", "properties": {k: _TEXT for k in positions}, "required": list(positions)}
    return {"type": "object", "properties": props, "required": list(props)}


# Tope de longitud de las respuestas largas. El JSON del mundo ha crecido (objetivo final, cartas de los actos,
# lecturas, rostros con edad, interés romántico, hasta 10 lugares en una aventura larga) y con 2000 se cortaba a medias:
# «No se pudo crear el mundo; la respuesta se cortó a medias». El prompt ronda los 2500 tokens: con 3500 de respuesta
# sigue cabiendo en los 8192 de contexto de Ollama
WORLD_TOKENS = 3500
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
{answers}{cards}
Devuelve solo JSON:
- nombre: {world_name}
- situacion: cómo está el mundo ahora y por qué (2 frases). No menciones géneros, tono ni al protagonista. Nada de comercio, rutas, escasez, suministros ni deudas, salvo que lo pidan el jugador, la trama o una carta.
- amenaza_vigente: {vigente}, a la escala de la historia (1 frase).
- amenaza_acecho: {acecho} (1 frase).
- estilo_nombres: {names_style}
- rostro_aprovecha (su papel): {rostro_aprovecha}.
- rostro_acecho (su papel): {rostro_acecho}.
- rostro_cambia (su papel): {rostro_cambia}.
{romance}- De cada rostro: nombre de pila con el estilo de nombres; quien (quién es y su carácter de verdad: cómo es, \
cómo habla, una manía; menos de 20 palabras; ideas de manías: {quirks}; de formas de hablar: {speech}; ninguna repetida entre rostros); aspecto (edad aproximada, género, complexión, pelo y rostro, ropa completa (qué lleva en el torso y encima) y un rasgo reconocible, menos de 35 palabras); \
aparenta (lo que muestra a los demás, su fachada, que no tiene por qué coincidir con lo que siente); \
quiere; oculta (un secreto suyo o una intención que no confiesa); pronombres (solo «ella», «él» o «elle»).
- arranque: objetivo, motivo y ubicacion con los que empieza el protagonista.
- mision: descripcion de {mision}, y rostro (su nombre).
- localizaciones: {places}
- secreto: una verdad oculta del mundo que el protagonista descubrirá poco a poco (1 frase). Por ejemplo, del tipo: {secrets}.
- objetivo_final: {final}
- resumen: dos frases con esta forma: {resumen}
- aptitudes: puntos de 0 a 3 del protagonista en cada aptitud, que entre las cuatro suman 4, según quién es: ingenio (resolución, inteligencia), vigor (fuerza, agilidad, habilidad manual), empatía (carisma, persuasión, entender a la gente) y saber (conocimientos prácticos, oficio).
- definidores: tres frases cortas en primera persona, cada una con dos caras (lo que le ayuda también le complica), sin describir su aspecto: eres (su oficio o su don), pesa (su pasado o su herida), buscas (su deseo). Si el protagonista ya los tiene, cópialos.
- nombres_libres: {spare} nombres de pila de repuesto para la gente que aparezca después (mitad de mujer, mitad de \
hombre), con el estilo de nombres y distintos de todos los demás de este mundo.
- sentimientos_propios: 1 o 2 sentimientos hacia el protagonista propios de esta historia, además de afinidad, \
confianza, atracción y obsesión (por ejemplo {feelings}): nombre (una palabra en \
minúscula) y oculto (true si es algo que los personajes esconderían).
Los rostros muy distintos entre sí: mezcla géneros, complexiones y orígenes, \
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
    asked = " ".join(str(setup.get(k, "")) for k in ("concepto", "tono", "situacion", "amenaza_vigente",
                                                      "amenaza_acecho", "generos", "ambientacion")).lower()
    return "" if any(w in asked for w in FESTIVE_WORDS) else CLICHES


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
# qué significa cada intensidad (la reciben el creador del mundo y el narrador)
INTENSITY = {
    "suave": ("lo violento y lo íntimo pasan fuera de plano o se insinúan; el miedo se sugiere, sin heridas ni "
              "detalles crudos, y los conflictos se resuelven antes con palabras que con golpes"),
    "media": "muestra la tensión, el peligro y la oscuridad, con detalles cuando aportan y sin recrearte",
    "intensa": ("no suavices la oscuridad, el miedo ni la tensión: heridas, crueldad y deseo se ven con detalles "
                "vívidos y dejan huella; los personajes pueden ser despiadados; siempre con calidad literaria. Intensa no "
                "es repetir: cada golpe es nuevo y sale de lo que pasa, sin volver a imágenes ni frases de otros turnos"),
}
# Semillas: ideas que se sortean en cada mundo, solo como inspiración. Antes iban fijas en las instrucciones y el
# modelo cogía casi siempre la primera (salían festivales en todas las partidas amables, «poder» en todos los dramas)
SEEDS = {
    # amable: problemas pequeños y cercanos, sin villanos de verdad
    "cozy": ["una obra que no se termina", "una tienda que no remonta", "un vecino que se marcha", "un hechizo travieso",
             "una rivalidad entre oficios", "un malentendido que crece", "una receta perdida", "una carta sin abrir",
             "un animal que se escapa", "una apuesta tonta", "una casa que hay que salvar", "un invitado inesperado",
             "un puente que nadie arregla", "una promesa de infancia", "un barco que no zarpa",
             "un jardín que se muere", "un taller heredado", "un compromiso que nadie quiere",
             "un secreto de familia pequeño", "un mapa a medias", "orgullo", "celos", "timidez", "miedo al cambio",
             "un reloj que adelanta", "una biblioteca que pierde libros", "un faro que se apaga a ratos",
             "una lavandería con un espíritu tímido", "un huerto compartido", "un tren que siempre llega tarde",
             "una amistad que se enfría", "un perro que elige dueño", "un buzón que recibe cartas de otro tiempo",
             "un gato que nadie reconoce como suyo", "una posada sin clientes", "un aprendiz torpe",
             "un objeto prestado que no vuelve", "una canción que nadie recuerda entera", "unos vecinos enfrentados por una valla",
             "un abuelo que vuelve a casa", "un oficio que alguien quiere aprender tarde", "una nevada que deja a todos encerrados",
             "un rumor sobre un tesoro en el desván", "un mercader con objetos que hablan", "una tetera que predice el tiempo",
             "un club de lectura con un misterio", "una mudanza a un lugar extraño", "una carta de amor mal entregada",
             "un rival que necesita ayuda", "un nido en el peor sitio posible", "un fantasma que no sabe que lo es",
             "una herencia rara", "una carrera de barcas", "el mayor mentiroso del lugar", "una visita de la familia política"],
    "drama": ["poder", "miedo", "amor", "deseo", "culpa", "venganza", "supervivencia", "lealtad rota", "ambición",
              "un secreto de familia", "un crimen sin resolver", "una pasión prohibida", "una traición",
              "algo sobrenatural", "un misterio", "una deuda de honor", "una herencia disputada", "un rescate",
              "una mentira que crece", "una promesa imposible", "un exilio", "una identidad falsa",
              "un hijo que no es quien creen", "un testigo que calla", "una carta robada", "un duelo pendiente",
              "un regreso que nadie esperaba", "una alianza contra natura", "un juramento roto", "un rehén",
              "una elección que divide la ciudad", "un mentor que esconde algo", "dos hermanos en bandos opuestos",
              "un amor que es también un enemigo", "una ley injusta", "un impostor en el poder", "un pasado de soldado",
              "una fuga de prisión", "un chantaje", "un matrimonio de conveniencia", "una expedición que salió mal",
              "un invento peligroso", "una profecía falsa que todos creen", "un asesinato en una familia poderosa",
              "un barco con un pasajero de más", "un ascenso a cualquier precio", "un viejo amigo convertido en rival",
              "un nombre manchado que limpiar", "una frontera que se cierra", "un pacto de silencio",
              "una huida con lo puesto", "una rebelión que empieza en voz baja", "una apuesta que se paga con sangre"],
    "cuento oscuro": ["lobos que muerden", "una bruja que cobra", "un pacto con un precio terrible",
                      "niños perdidos en el bosque", "hadas que engañan", "un bosque vivo", "una maldición",
                      "una criatura bajo el puente", "un rey cruel", "una madrastra", "un deseo concedido con trampa",
                      "un espejo que miente", "una torre sin puerta", "un nombre robado", "una canción que encanta",
                      "un molino que muele huesos", "una novia que no es la novia", "una casa de dulce",
                      "un hermano convertido en cuervo", "un zapato que solo calza a una", "un ogro con buenos modales",
                      "un flautista que cobra su deuda", "una muñeca que crece", "una niña sin sombra",
                      "un sastre que cose almas", "un pozo que concede favores", "un castillo que duerme",
                      "una abuela que no es la abuela", "una manzana envenenada", "un príncipe con cola",
                      "un trato con la Muerte", "un río que se lleva recuerdos", "un pájaro que dice verdades",
                      "unos zapatos que no dejan de bailar", "un hijo prometido antes de nacer", "un gigante dormido",
                      "un bosque donde los caminos cambian", "una princesa que muerde", "un ratón que fue rey",
                      "una rueca prohibida", "una sopa de piedras con trampa", "un caballo que habla y miente"],
    "melancolico": ["una casa que se vende", "un amor que no volvió", "un pueblo que se vacía", "un oficio que muere",
                    "una carta tardía", "una enfermedad lenta de alguien querido", "un viaje sin retorno",
                    "una amistad rota", "un recuerdo que se borra", "una estación que cierra", "un barco varado",
                    "un último verano", "un hermano que se fue a la guerra", "una fotografía sin nombres",
                    "un jardín que ya nadie cuida", "una canción de la madre", "un faro automatizado",
                    "un pueblo bajo el agua de un pantano", "un cine que cierra", "un abuelo que olvida tu nombre",
                    "una promesa que llega tarde", "un hijo que no llama", "un músico que ya no toca",
                    "una tienda de recuerdos ajenos", "un amor de juventud que reaparece", "una isla que se hunde",
                    "un teatro abandonado", "un diario encontrado", "un barrio que derriban", "una despedida pendiente",
                    "unas cartas que nunca se enviaron", "un tren nocturno", "una casa con la mesa puesta para alguien",
                    "una lengua que ya casi nadie habla", "un perro que espera", "un regreso al lugar de la infancia",
                    "un retrato inacabado", "un oficio enseñado al último aprendiz", "una estrella que ya no existe",
                    "un invierno largo", "una herida que nadie nombra", "un regalo que llega tarde"],
    "oscuro": ["secretos", "crímenes", "pasiones", "traiciones", "obsesiones", "un culto", "una desaparición",
               "una venganza antigua", "un monstruo con razones", "una familia podrida", "un pacto", "una caza",
               "una ciudad que calla", "un juicio injusto", "una locura que se contagia",
               "un asesino que deja regalos", "un sanatorio cerrado", "un pueblo que elige un sacrificio",
               "un niño que ve demasiado", "una casa que recuerda", "un médico con métodos propios",
               "una mina que no devuelve a los suyos", "una cárcel sin guardias", "un experimento",
               "un juez comprado", "un hermano gemelo muerto", "un cadáver que vuelve a aparecer",
               "una cofradía de enmascarados", "un confesor que lo cuenta todo", "un sueño que todos comparten",
               "un barco fantasma", "un heredero que no debería existir", "una mentira de todo un pueblo",
               "un pozo sellado", "un retrato que envejece", "una nana que hace dormir para siempre",
               "un vigilante que no duerme", "una cena de familia con un muerto", "un pueblo que no envejece",
               "una herida que no cicatriza", "una carta del muerto", "un trato con algo bajo el hielo"],
}
# Lugares y misiones: los inventa la IA, pero sin ideas tira siempre de lo mismo (tabernas, mercados, ruinas).
# Se sortean unas pocas en cada petición, solo como inspiración, y los verbos de objetivo se barajan
PLACE_SEEDS = ["un faro", "unos baños públicos", "un archivo", "una mina inundada", "un monasterio", "una barcaza",
               "un invernadero", "una cárcel", "un teatro", "un observatorio", "una fábrica cerrada", "un cementerio",
               "una isla de juncos", "un puente habitado", "una biblioteca", "un hospital", "una lavandería",
               "un molino", "unas cuevas con pinturas", "un acueducto", "una estación", "un mercado flotante",
               "un palacio a medio derribar", "una granja de abejas", "un astillero", "un tejado de la ciudad",
               "un pozo seco", "una escuela", "un campamento de nómadas", "un salinar", "un bosque de pinos quemados",
               "una casa de empeños", "un convento convertido en hotel", "un barco varado", "una cantera",
               "un jardín botánico", "una torre de vigía", "unas termas", "un taller de relojes", "un vertedero",
               "una sala de baile vacía", "una embajada", "un laberinto de setos", "un glaciar", "una aduana",
               "un tren detenido", "un manicomio", "un hangar", "una iglesia sumergida", "una imprenta clandestina"]
MISSION_SEEDS = {
    "suave": ["encontrar a alguien que se ha ido sin despedirse", "llevar un encargo delicado a tiempo",
              "recuperar algo que se prestó", "convencer a alguien testarudo", "reconstruir algo que se rompió",
              "averiguar quién deja regalos", "acompañar a alguien en un viaje", "devolver algo a su dueño",
              "reunir a dos que no se hablan", "salvar un lugar querido", "aprender un oficio en pocos días",
              "descifrar una receta o un mapa", "cuidar de alguien o de algo una temporada", "deshacer un malentendido"],
    "tensa": ["escoltar a alguien que muchos quieren muerto", "recuperar algo robado", "negociar una tregua",
              "encontrar a un desaparecido", "llevar un mensaje que no debe interceptarse", "proteger un lugar una noche",
              "desenmascarar a un impostor", "cruzar un territorio hostil", "conseguir una invitación imposible",
              "liberar a un preso", "robar una prueba", "romper un pacto entre familias", "sacar a alguien de la ciudad",
              "encontrar un arma o una cura antes que otros", "ganarse a un bando", "sobrevivir a un juicio",
              "infiltrarse en un grupo", "destruir algo peligroso", "averiguar qué pasó una noche concreta",
              "pagar o cobrar una deuda antigua"],
}
OBJECTIVE_VERBS = ["seguir", "esconder", "intercambiar", "vigilar", "falsificar", "despertar", "sellar", "guiar",
                   "liberar", "romper", "devolver", "cruzar", "esperar", "distraer", "curar", "negociar", "espiar",
                   "reparar", "robar", "proteger", "convencer", "rescatar", "descifrar", "entregar", "encontrar"]


def _sample(items: list[str], n: int, rng=random) -> str:
    return ", ".join(rng.sample(items, min(n, len(items))))


def objectives(plot_verbs: str, rng=random) -> str:
    """Los verbos de objetivo de la trama más tres de la bolsa común, barajados (antes, siempre los mismos y en orden)."""
    own = [v.strip(" .") for v in plot_verbs.split(",") if v.strip(" .")]
    extra = [v for v in OBJECTIVE_VERBS if v not in own]
    verbs = own + rng.sample(extra, 3)
    rng.shuffle(verbs)
    return ", ".join(verbs) + "..."


SEEDS["neutro"] = SEEDS["drama"] + SEEDS["cozy"][:25] + SEEDS["melancolico"][:15]  # un poco de todo

# Bolsas de ideas (Miguel): siempre solo inspiración, la IA puede variarlas, mezclarlas o inventar otras
QUIRK_SEEDS = ["nunca se sienta de espaldas a una puerta", "tararea cuando miente", "cuenta las cosas en voz baja",
               "colecciona botones", "corrige cómo hablan los demás", "come siempre de pie", "duerme con la luz encendida",
               "lleva una lista de agravios", "da regalos raros", "se ríe en los peores momentos", "huele todo antes de tocarlo",
               "no soporta el silencio", "lleva un amuleto que dice no creer", "dibuja en cualquier papel",
               "pide perdón por todo", "nunca dice su edad", "apuesta por cualquier cosa", "se aprende los nombres de todos",
               "habla con los animales", "colecciona secretos ajenos en un cuaderno", "se muerde las uñas cuando piensa",
               "siempre llega antes que nadie", "cambia de tema si le preguntan por su familia", "regala consejos que nadie pide",
               "va descalzo siempre que puede", "guarda las cartas sin abrir", "repara cosas que no están rotas",
               "nunca termina una comida", "se inventa refranes", "mira el cielo antes de decidir"]
SPEECH_SEEDS = ["frases cortas y secas", "refranes", "contesta con preguntas", "palabras de su oficio",
                "diminutivos para todo", "formalidad excesiva", "palabrotas ingeniosas", "silencios largos",
                "bromas a destiempo", "habla muy deprisa", "cita a su madre", "exagera todo", "susurra",
                "termina las frases de los demás", "habla de sí en tercera persona", "metáforas de cocina",
                "cuenta historias que no vienen a cuento", "promete mucho", "nunca dice que no"]
SECRET_SEEDS = ["lo que todos creen un accidente fue planeado", "dos bandos enfrentados comparten un origen",
                "el lugar se levantó sobre algo que no debía despertarse", "alguien respetado no es quien dice ser",
                "lo que protege a todos es también lo que los amenaza", "un desaparecido nunca se fue",
                "un pacto antiguo que nadie recuerda sigue vigente", "quien intenta arreglar la amenaza la provocó",
                "la cura es peor que el mal", "lo que se busca nunca existió", "un testigo lo vio todo y nadie le pregunta",
                "la historia oficial se escribió al revés", "un muerto sigue moviendo los hilos",
                "el enemigo intenta evitar algo peor", "alguien cercano al protagonista ya estaba metido en esto",
                "la ley que todos cumplen se hizo para tapar un crimen", "dos personas son en realidad la misma",
                "el lugar está cambiando y solo los niños lo notan", "el tesoro es una persona"]
THREAT_SEEDS = ["una tormenta", "una visita importante", "una ley nueva", "un regreso", "una elección", "una inspección",
                "el deshielo", "un aniversario", "un juicio", "el fin de una tregua", "un eclipse", "la llegada de un ejército",
                "un rumor que crece", "un incendio que avanza", "la marea más alta en cien años", "una expedición que vuelve",
                "un nombramiento", "un secreto a punto de publicarse", "una rebelión", "una puerta sellada que se abre",
                "un heredero que llega", "una cacería", "un invierno adelantado", "una carta que alguien va a leer en público"]
ODD_SEEDS = ["un objeto que aparece donde no estaba", "alguien que te saluda por un nombre que no es el tuyo",
             "un animal que te sigue", "una carta con tu letra", "un lugar que recuerdas sin haber estado",
             "una luz encendida en una casa vacía", "una canción que solo oyes tú", "relojes parados a la misma hora",
             "huellas que acaban de golpe", "un desconocido que sabe algo de tu pasado", "un mensaje escrito al revés",
             "alguien que lleva tu misma prenda", "una puerta que antes no estaba"]
CLOSING_SEEDS = ["una pregunta directa al protagonista", "alguien llega sin avisar", "un ruido fuera de escena",
                 "un objeto que cambia de manos", "una decisión urgente", "una mirada que dice demasiado",
                 "una noticia a medias", "un silencio incómodo", "una oferta", "una amenaza velada",
                 "una pista que no encaja", "alguien que se marcha", "una herida que se nota ahora",
                 "un plazo que se acorta", "una broma que deja de serlo", "una promesa que alguien pide",
                 "un nombre que nadie esperaba oír", "un gesto amable que desarma"]
ENDING_SEEDS = ["agridulce: se gana, pero algo se pierde", "a un precio que se pagará después",
                "una victoria que cambia a quien la logra", "una derrota que abre otra puerta",
                "un final abierto con una decisión tomada", "la paz, pero no para todos", "un reencuentro",
                "una despedida", "el secreto sale a la luz y lo reordena todo", "cálido y merecido"]


def ideas(pool: list[str], n: int, rng=random) -> str:
    """Unas pocas de la bolsa, como inspiración: «a, b o c (o lo que quieras)»."""
    return _sample(pool, n, rng) + " (solo ideas: varíalas, mézclalas o inventa otras)"


def ending_hint(world: dict) -> str:
    """Un final posible para el clímax, fijo por mundo (no cambia de un turno a otro)."""
    seed = zlib.crc32(f"{world.get('nombre', '')}|final".encode())
    return f" Un final posible: {ENDING_SEEDS[seed % len(ENDING_SEEDS)]}; pero manda lo vivido."


FEELING_SEEDS = ["miedo", "rencor", "lealtad", "deuda", "envidia", "admiración", "culpa", "gratitud", "sospecha",
                 "orgullo", "lástima", "respeto", "celos", "esperanza", "ternura", "desprecio"]


def seeds(setup: dict, rng=random) -> str:
    """Tres ideas al azar para el tono de la historia, como inspiración (no como obligación)."""
    key = next((k for k, v in SCALE.items() if v == scale_rule(setup)), "drama")
    missions = (MISSION_SEEDS["suave"] + MISSION_SEEDS["tensa"] if key == "neutro"
                else MISSION_SEEDS["suave" if key in ("cozy", "melancolico") else "tensa"])
    return ("Ideas solo como inspiración (no tienen por qué salir; inventa lo tuyo): "
            + ", ".join(rng.sample(SEEDS[key], 3)) + ". Para la misión, por ejemplo: " + _sample(missions, 2, rng)
            + ". Para lo que se avecina: " + _sample(THREAT_SEEDS, 2, rng) + ".")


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
    "contenida": "Fantasía contenida: si el tipo de historia es de fantasía, terror, ciencia ficción o cuento, hay "
                 "exactamente UN elemento fantástico o sobrenatural (una magia, una criatura, una maldición, una "
                 "tecnología…), con reglas claras y un precio, y está en el centro de las amenazas. Todo lo demás "
                 "es cotidiano y creíble.",
    "equilibrada": "Fantasía equilibrada: varios elementos fantásticos o sobrenaturales, cada uno con reglas, límites "
                   "y un precio; la vida diaria sigue siendo creíble.",
    "desbordante": "Fantasía libre y extraña, pero coherente: cada maravilla tiene reglas y consecuencias concretas.",
}

# Lo que el jugador escribe en «Interés romántico» manda. El interés puede ser cualquier rostro, también el rival,
# pero el rival no es la opción por defecto (antes Gemma lo fundía casi siempre con él)
ROMANCE_SIDE = ("Elige el que mejor encaje con la trama, el mundo que has creado y lo que ha pedido el jugador; ninguno "
                "por defecto: tampoco el rival, salvo que el jugador lo pida o encaje de verdad con lo que ha pedido. ")


def age_of(setup: dict) -> str:
    """La edad aproximada del protagonista; si no la dijo, adulto joven."""
    return setup.get("edad") or "adulto joven"


def age_rule(setup: dict) -> str:
    """Los rostros tienden a la edad del protagonista; el interés romántico, siempre, y en el romance todos adultos."""
    if is_minor(setup):
        return MINOR_RULE
    return (f"De edad, que tiendan a la del protagonista ({age_of(setup)}), salvo que su papel pida de verdad otra "
            "(una mentora, un patriarca). Cualquier personaje con romance, atracción o coqueteo es adulto.")


def romance_wish(setup: dict) -> str:
    """Lo que el jugador escribió del interés romántico (quién y qué relación), como orden; "" si nada o sin romance."""
    wish = setup.get("interes", "").strip()
    return (f"El jugador lo ha pedido así, y manda sobre todo lo demás, también sobre su relación con el protagonista: "
            f"«{wish}».") if wish and wants_romance(setup) else ""


def premise(setup: dict) -> str:
    """Lo que el jugador escribió y debe seguir pesando después de crear el mundo (momentos, partes, otra aventura):
    su concepto y su interés romántico. "" si no escribió nada."""
    lines = [f"Concepto de la historia (la idea del jugador; todo sigue girando en torno a ella): {setup['concepto']}"
             if setup.get("concepto") else "", "Interés romántico: " + romance_wish(setup) if romance_wish(setup) else ""]
    return "".join(line + "\n" for line in lines if line)


ROMANCE_RULE = ("- interes_romantico: la clave del rostro (rostro_aprovecha, rostro_acecho o rostro_cambia) que además es "
                "el interés romántico del protagonista: siempre uno de los tres. {wish}{side}Diseña ese rostro para "
                "los dos papeles a la vez: romanceable, atractivo y complejo, no perfecto (que su quien, quiere y oculta "
                "encajen con ambos){pref}, de una edad parecida a la del protagonista ({age}).\n")


def kinds(setup: dict) -> str:
    """El tipo de historia para los prompts: las tramas y la ambientación elegidas («Venganza, Pueblo o vida rural»)."""
    return ", ".join([*(setup.get("generos") or []), *(setup.get("ambientacion") or [])]) or "libre"


def story_text(setup: dict) -> str:
    """Todo lo elegido sobre el tipo y el tono, en minúsculas, para buscar palabras (escala y retratos)."""
    return " ".join([*(setup.get("generos") or []), *(setup.get("ambientacion") or []), setup.get("tono", ""),
                     setup.get("registro", "")]).lower()


# Protagonista menor (14 a 17 años; también escrito en palabras): historia para todos los públicos, como en el main
# de Paloma. Sin romance, sensualidad ni obsesiones, sin tono oscuro, intensidad suave o media y sin tramas adultas
MINOR_WORDS = ("niñ", "adolescen", "crío", "cría", "chaval", "pequeñ", "infan", "menor", "doce", "trece", "catorce",
               "quince", "dieciséis", "dieciseis", "diecisiete")
MINOR_RULE = ("El protagonista es menor de edad: historia apta para todos los públicos, sin romance, atracción, "
              "sensualidad, obsesiones ni violencia explícita. Su mundo es el de su edad: al menos dos rostros son de "
              "una edad parecida (amigos, hermanos, rivales del instituto o del barrio) y los adultos tienen un papel "
              "secundario.")
ADULT_PLOT_WORDS = ("romance", "romántic", "dark", "erótic", "sensual", "sexo", "sexual", "gore")


# Los nombres. Antes se pedían siempre «inventados, raros y con personalidad», y una historia de terror en una ciudad
# de hoy salía con Caelum, Belenus e Ivoris en un mundo llamado Hespera. Ahora, con una ambientación realista, nombres
# reales del lugar y la época; con fantasía, ciencia ficción o un cuento, inventados como antes
REAL_WORDS = ("contemporáne", "urban", "histór", "rural", "pueblo", "instituto", "universidad", "guerra", "actual",
              "años ", "western", "noir")
UNREAL_WORDS = ("fantas", "ciencia ficci", "sci-fi", "cuento", "hadas", "postapocal", "cyberpunk", "steampunk",
                "espacial", "futur", "mitolog")
NAMES = {
    "real": {
        "world_name": "el lugar donde ocurre: una ciudad, un barrio, un pueblo o una zona, real o inventado pero "
                      "verosímil para el lugar y la época (de una a tres palabras).",
        "names_style": "de dónde y de cuándo son los nombres de esta historia (si no se dice, España actual), con 4 "
                       "ejemplos.",
        "names_rule": "Nombres de personas reales y corrientes para el lugar y la época, como los de cualquier vecino "
                      "(nada de nombres de fantasía), variados en origen y generación; los lugares, con nombres "
                      "creíbles (calles, locales, edificios).",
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
    safe = dict(setup, romance="no", interes="", interes_pronombres="", obsesion="nunca")
    safe["generos"] = [g for g in setup.get("generos") or [] if not any(w in g.lower() for w in ADULT_PLOT_WORDS)]
    if setup.get("registro") == "oscuro":
        safe["registro"] = "drama"
    if setup.get("intensidad") == "intensa":
        safe["intensidad"] = "media"
    return safe


def wants_romance(setup: dict) -> bool:
    if setup.get("romance") == "no" or is_minor(setup):  # «Sin romance» en el formulario: manda sobre todo lo demás
        return False
    text = " ".join(setup.get("generos") or []) + " " + setup.get("tono", "") + " " + setup.get("interes", "")
    return ("romance" in text.lower() or "romántic" in text.lower() or bool(setup.get("interes"))
            or bool(setup.get("interes_pronombres")))


# el objetivo final de la aventura: se fija al crear el mundo y no cambia; el camino hacia él sí (prepare_event)
FINAL_GOAL = ("lo que el protagonista tiene que conseguir al final de la aventura para que acabe bien: una meta "
              "concreta y alcanzable, ligada a lo que acecha y a quien se aprovecha, a la escala de la historia "
              "(1 frase). Es la meta del clímax: el camino puede cambiar, ella no.")


def plot_fields(setup: dict) -> dict[str, str]:
    """Los huecos del prompt del mundo que rellena la trama (ver plots.py): la línea de la trama y sus hilos,
    qué son las dos tensiones, los papeles de los rostros, la misión, los objetivos de los lugares y el resumen."""
    keys, (main, *threads) = plots.of(setup), plots.resolve(setup)
    line = (f"TRAMA: {keys[0]}, {main['motor']}. La trama decide de qué tratan las tensiones, los rostros y la "
            f"misión. {main['regla']}")
    if len(keys) > 1:
        line += " Con un hilo de " + " y otro de ".join(f"{k} ({p['motor']})" for k, p in zip(keys[1:], threads)) + "."
        line += (f" La misión es de {keys[0]}: los hilos solo dan ambientación y algún obstáculo, no la convierten en "
                 "otra cosa.")
    return {"plot": line.strip(), "final": FINAL_GOAL, **{k: main[k] for k in ("vigente", "acecho", "mision", "objetivos", "resumen")},
            **main["roles"]}


def titles(setup: dict) -> dict[str, str]:
    """Cómo se llama cada parte del mundo para el jugador, según la trama («Lo que os separa» en un romance)."""
    return POSITIONS | {k: v[0] for k, v in omens.STORY_CARDS.items()} | plots.main(setup)["titulos"]


def definers(setup: dict) -> dict[str, str]:
    """Los Definidores del protagonista: los que escribió el jugador y, si dejó alguno vacío, el que propuso la IA."""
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


# las posiciones cuya carta decide de qué tipo es el conflicto (las dos tensiones y cómo está el mundo)
CONFLICT_POSITIONS = ("situacion", "amenaza_vigente", "amenaza_acecho")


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
    return [f"{names.get(c['posicion'], c['posicion'])}: {card_name(c)} — "
            f"{c.get('lectura') or label(c['carta'], c['invertida']).partition(' — ')[2]}" for c in spread]


def _text(value, words: int) -> str:
    """Recorta a `words` palabras, terminando en el último punto si lo hay (sin frases a medias)."""
    parts = str(value).split()
    if len(parts) <= words:
        return " ".join(parts)
    cut = " ".join(parts[:words])
    end = max(cut.rfind(". "), cut.rfind("; "))
    return cut[:end + 1].rstrip(";") if end > len(cut) // 2 else cut + "…"


def _person(data, role: str) -> dict | None:
    if not isinstance(data, dict) or not (name := _text(data.get("nombre", ""), 4)):
        return None
    person = {"nombre": name, "papel": role}
    if data.get("pronombres") in PRONOUN_VALUES:
        person["pronombres"] = data["pronombres"]
    for key, words in (("quien", 35), ("aspecto", 40), ("aparenta", 25), ("quiere", 25), ("oculta", 30), ("choque", 40)):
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
            line += f" | Objetivo: {_text(item['objetivo'], 15)}"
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


def _spare_names(items, faces: list[dict]) -> list[str]:
    """Los nombres libres: una palabra cada uno, sin repetir y sin coincidir con un rostro."""
    taken = {f["nombre"].split()[0].lower() for f in faces}
    out = []
    for item in items if isinstance(items, list) else []:
        name = (str(item).split() or [""])[0].strip(".,;:«»\"'")
        if name and name.lower() not in taken and name.lower() not in map(str.lower, out):
            out.append(name)
    return out[:SPARE_NAMES]


def free_names(world: dict | None, used: list[str]) -> list[str]:
    """Los nombres libres que nadie lleva todavía (`used`: los de los personajes y los pendientes de ficha)."""
    taken = {u.split()[0].lower() for u in used if u.strip()}
    return [n for n in (world or {}).get("nombres_libres", []) if n.lower() not in taken]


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
        for key in ("aparenta", "quiere", "oculta", "choque"):  # se suman, salvo que digan casi lo mismo
            if face.get(key) and not _similar(face[key], same.get(key, "")):
                same[key] = (same[key] + " " + face[key]) if same.get(key) else face[key]
    return list(merged.values())


def _similar(a: str, b: str) -> bool:
    words_a, words_b = set(re.findall(r"\w{4,}", a.lower())), set(re.findall(r"\w{4,}", b.lower()))
    return bool(words_a and words_b) and len(words_a & words_b) >= 0.6 * min(len(words_a), len(words_b))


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
        "mision": _text(mission.get("descripcion", ""), 35),
        "rostro_mision": _text(mission.get("rostro", ""), 4),
        "secreto": _text(data.get("secreto", ""), 30),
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
    answers = [f"{label}: {setup[key]}" for key, label in (
        ("concepto", "Concepto de la historia (todo gira en torno a esta idea: el mundo, la amenaza, los rostros y la misión)"),
        ("situacion", "Cómo está el mundo"), ("amenaza_vigente", "Amenaza vigente"),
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
        fantasy=FANTASY.get(setup.get("fantasia"), FANTASY["contenida"]),
        player=player, scale=scale_rule(setup) + " " + seeds(setup), feelings=feeling_seeds(),
        cliches=(cliches(setup, seeded) + "\n" + elements.seed_line(list(seeded))).strip(), voice=world_voice(setup),
        quirks=ideas(QUIRK_SEEDS, 4), speech=_sample(SPEECH_SEEDS, 3), secrets=ideas(SECRET_SEEDS, 2),
        prophecy="" if "profecia" in seeded else "ni profecías, ",  # con el elemento «profecía», sí la hay
        answers=("Ideas del jugador (respétalas y complétalas):\n" + "\n".join(answers) + "\n") if answers else "",
        cards=(CARDS_RULE + "\n".join(f"- {c['posicion']}{omens.story_hint(c['posicion'])}: "
                                     f"{label(c['carta'], c['invertida'])}" + conflict_hint(c)
                                       for c in spread) + "\n")
        if spread else "",
        romance=ROMANCE_RULE.format(pref=pref, wish=romance_wish(setup) + " " if romance_wish(setup) else "",
                                    side=ROMANCE_SIDE, age=age_of(setup)) if romance else "",
        ages=age_rule(setup),
        banned=", ".join(BANNED_NAMES), banned_words=", ".join(BANNED_WORDS), language=LANGUAGE,
        **names_fields(setup),
        used=(" Tampoco repitas, ni con variantes parecidas, nombres de otras historias: " + ", ".join(used) + ".")
        if used else "", spare=SPARE_NAMES, places=places_rule(setup, first_places(setup), plots.main(setup)["roles"]),
        **plot_fields(setup))
    # temperatura alta: aquí sí se busca creatividad, y que «Otro mundo» dé algo distinto
    data = client.chat_json([Message("user", prompt)], schema(romance, [c["posicion"] for c in spread]),
                            temperature=0.8, max_tokens=WORLD_TOKENS, **_progress(client, on_progress))
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    world, faces = parse(data, plots.main(setup)["roles"])
    world["localizaciones"] = world["localizaciones"][:first_places(setup)]
    readings = data.get("lecturas") if isinstance(data.get("lecturas"), dict) else {}
    world["lecturas"] = {c["posicion"]: _text(readings.get(c["posicion"], ""), 30) for c in spread}
    world, faces = rename_repeated(client, world, faces, [*BANNED_NAMES, *used])  # renombra también las lecturas
    world["nombres_libres"] = [n for n in world["nombres_libres"] if not _clashes(n, [*BANNED_NAMES, *used])]
    for c in spread:
        c["lectura"] = world["lecturas"].get(c["posicion"], "")
    del world["lecturas"]
    world["tirada"] = spread_lines(spread, titles(setup))  # después de renombrar: «La Luna» es una carta, no un nombre prohibido
    return world, faces


def tone_line(setup: dict) -> str:
    return " ".join(filter(None, [
        f"Tono: {setup['tono']}." if setup.get("tono") else "",
        f"Intensidad {setup['intensidad']}: {INTENSITY[setup['intensidad']]}."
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
{cards}Devuelve solo JSON, coherente con lo que ha pasado. La misión, el arranque y los lugares son nuevos:
- cambio: qué ha cambiado en el mundo por lo que pasó en la aventura anterior (1 o 2 frases).
- situacion: cómo está el mundo ahora (2 frases).
- amenaza_vigente ({vigente}) y amenaza_acecho ({acecho}), 1 frase cada una, a la escala de la historia: cada amenaza anterior \
continúa si la aventura no la resolvió, evoluciona si la cambió (más fuerte, más débil, en otras manos) o se sustituye \
por otra si quedó resuelta. Si continúa o evoluciona, que se note lo que ha cambiado.
- rostro_aprovecha ({rostro_aprovecha}), rostro_acecho ({rostro_acecho}) y rostro_cambia \
({rostro_cambia}). Pueden ser personajes que ya existen (con su mismo nombre) o \
nuevos (nombre con este estilo: {names}). De cada uno: nombre, quien (quién es y su carácter, menos de 20 palabras; \
si ya existe, cópialo), aspecto (edad aproximada, género, complexión, pelo y rostro, ropa completa (qué lleva en el torso y encima) y un rasgo reconocible, menos de 35 palabras; si ya existe, cópialo), aparenta, quiere, oculta \
y pronombres (solo «ella», «él» o «elle»; si ya existe, los suyos). {ages}
- arranque: objetivo, motivo y ubicacion con los que empieza el protagonista esta aventura.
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
NEXT_FIELDS = ["situacion", "amenaza_vigente", "amenaza_acecho", "objetivo", "motivo", "ubicacion", "mision",
               "rostro_mision", "secreto", "objetivo_final", "resumen", "localizaciones"]


def generate_next(client, setup: dict, story: str, people: list[str], change: dict, spread: list[dict] = (),
                  used: list[str] = (), seeded: list[str] = ()) -> tuple[dict, list[dict], str]:
    """La siguiente aventura en el mismo mundo: (mundo actualizado, rostros, qué ha cambiado). `story`: lo que ha
    pasado; `people`: «Nombre (papel)» de los personajes que ya existen; `change`: la carta de «El mundo cambia».
    Lanza OSError si Ollama falla y ValueError si no responde JSON."""
    old = setup["mundo"]
    props = schema(False, [c["posicion"] for c in spread])["properties"]
    keep = [*ROLES, "arranque", "mision", "localizaciones", "secreto", "objetivo_final", "resumen", "situacion", "amenaza_vigente",
            "amenaza_acecho", *(["lecturas"] if spread else [])]
    props = {k: props[k] for k in keep} | {"cambio": _TEXT}
    prompt = NEXT_PROMPT.format(
        genres=kinds(setup), tone=tone_line(setup), scale=scale_rule(setup) + " " + seeds(setup),
        fantasy=FANTASY.get(setup.get("fantasia"), FANTASY["contenida"]), world=narrator_view(old),
        cliches=(cliches(setup, seeded) + "\n" + elements.seed_line(list(seeded))).strip(),
        premise=premise(setup),
        story=story or "(sin resumen)", people=", ".join(people) or "ninguno", player=player_line(setup),
        change=label(change["carta"], change["invertida"]), names=old.get("estilo_nombres", ""),
        cards=(CARDS_RULE + "\n".join(f"- {c['posicion']}{omens.story_hint(c['posicion'])}: "
                                     f"{label(c['carta'], c['invertida'])}" + conflict_hint(c)
                                       for c in spread)
               + "\n") if spread else "",
        banned=", ".join([*BANNED_NAMES, *used]), language=LANGUAGE, ages=age_rule(setup), **names_fields(setup),
        places=places_rule(setup, first_places(setup), plots.main(setup)["roles"], " nuevos"), **plot_fields(setup))
    data = client.chat_json([Message("user", prompt)], {"type": "object", "properties": props, "required": list(props)},
                            temperature=0.8, max_tokens=WORLD_TOKENS)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    fresh, faces = parse(data, plots.main(setup)["roles"])
    fresh["localizaciones"] = fresh["localizaciones"][:first_places(setup)]
    readings = data.get("lecturas") if isinstance(data.get("lecturas"), dict) else {}
    for c in spread:
        c["lectura"] = _text(readings.get(c["posicion"], ""), 30)
    world = dict(old) | {k: fresh[k] for k in NEXT_FIELDS} | {"tirada": spread_lines(spread, titles(setup))}
    return world, faces, _text(data.get("cambio", ""), 45)


# --- nombres prohibidos o ya usados: Gemma a veces ignora la lista, así que se revisa después ---

RENAME_SCHEMA = {"type": "object", "properties": {"nombres": {"type": "array", "items": {
    "type": "object", "properties": {"viejo": _TEXT, "nuevo": _TEXT}, "required": ["viejo", "nuevo"]}}},
    "required": ["nombres"]}


NAMES_PROMPT = """\
Propón {n} nombres de pila para el protagonista de una historia de rol.
Tipo de historia: {kinds}.{tone} Pronombres del protagonista: {pron}.
- Que encajen con la época, el lugar y la cultura de esa historia.
- Variados entre sí: distintos sonidos, largos y orígenes. Fáciles de leer y poco gastados.
- {gender}
- Prohibidos: {banned}.
Solo el nombre de pila, sin apellidos ni títulos."""


LOOKS_PROMPT = """\
Describe el aspecto del protagonista de una historia de rol, para que el narrador y el retratista lo recuerden igual \
toda la partida. Dos o tres frases, como mucho 45 palabras, en tercera persona y sin su nombre: rasgos físicos \
concretos (edad aparente, cara, pelo, complexión), ropa propia de este mundo y un detalle que lo distinga.
Tipo de historia: {kinds}. Mundo: {world}.
Protagonista: {player}. Pronombres: {pron}: concuerda el género gramatical.
Respeta lo que ya diga de su aspecto y complétalo. Nada de metáforas ni adjetivos vacíos («misterioso», «enigmático»).
{language}"""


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


def describe_protagonist(client, setup: dict) -> str:
    """Una descripción del aspecto del protagonista que encaja con el mundo (el botón «Proponer descripción»):
    queda en historia.md como su aspecto, la referencia del narrador y de su retrato. Lanza OSError si la IA falla."""
    world = setup.get("mundo") or {}
    prompt = LOOKS_PROMPT.format(kinds=kinds(setup), world=f"{world.get('nombre', '')}. {world.get('situacion', '')}",
                                 player=player_line(setup) or "aún sin describir", pron=setup.get("pronombres") or "ella",
                                 language=LANGUAGE)
    return _text(_ask(client, prompt, "descripcion", {"type": "string"}, 0.9, 300) or "", 60)


# Ideas para las tres frases del protagonista (el dado ⚄ de «Tu personaje»): salían siempre las mismas (Miguel
# pidió agrandarlas). Sirven para cualquier ambientación y son SOLO inspiración: la IA las adapta al mundo y a la carta
DEFINER_SEEDS = {
    "eres": [
        "remiendas lo que otros rompen", "llevas mensajes que no puedes leer", "cobras deudas ajenas",
        "curas sin título ni permiso", "sabes abrir lo que está cerrado", "cuentas historias por unas monedas",
        "falsificas sellos y firmas", "cuidas de los muertos antes del entierro", "guías a quien se pierde",
        "trabajas de noche cuando nadie mira", "recuerdas todo lo que oyes", "hablas cinco lenguas y ninguna bien",
        "vendes lo que otros tiran", "eres la mano derecha de alguien peor que tú", "arreglas máquinas o artefactos viejos",
        "cocinas para gente que no paga", "enseñas a niños que no quieren aprender", "encuentras cosas perdidas",
        "eres el último aprendiz de un oficio que muere", "vigilas una puerta que nadie cruza", "apuestas y casi siempre ganas",
        "negocias en nombre de otros", "notas cuando alguien miente", "tienes buena mano con los animales",
        "sobrevives a lo que mata a otros", "copias libros, archivos o datos", "pintas retratos por encargo",
        "haces de intermediario en lo turbio", "construyes con lo que encuentras", "trabajas para quien paga más",
        "duermes poco y oyes mucho", "eres bueno escondiéndote a plena vista", "cantas donde haga falta",
        "conoces los atajos de la ciudad o del bosque", "tienes un don que prefieres no usar", "llevas las cuentas de otros",
        "eres hijo o hija de alguien famoso", "te ganas la vida peleando", "inventas cosas que casi funcionan",
        "cuidas de alguien que no puede valerse",
    ],
    "pesa": [
        "dejaste a alguien atrás para salvarte", "una deuda que no puedes pagar", "una promesa rota a quien ya no está",
        "te echaron de tu casa o de tu gremio", "firmaste algo sin leerlo", "un error tuyo costó una vida",
        "mentiste una vez y la mentira creció", "no estabas cuando te necesitaron", "alguien cargó con tu culpa",
        "perdiste lo único que te dejaron", "traicionaste a tu mejor amigo", "huiste de una boda, de un juicio o de una guerra",
        "nunca supiste quiénes eran tus padres", "tu hermano o hermana te odia, con razón", "robaste algo que no debías",
        "tienes un nombre que no es el tuyo", "te creyeron muerto y no lo desmentiste", "sobreviviste cuando otros no",
        "hiciste un trato con quien no debías", "callaste algo que habría cambiado todo", "te persigue alguien de tu pasado",
        "fallaste a tu maestro o maestra", "una enfermedad o una marca que escondes", "vendiste a alguien por dinero",
        "te enamoraste de quien no debías", "rompiste una ley que creías justa", "dejaste un trabajo a medias que aún hace daño",
        "te avergüenzas de dónde vienes", "aún sueñas con lo que pasó aquella noche", "alguien murió creyendo en ti",
        "elegiste mal entre dos personas", "tu silencio protegió a un culpable", "perdiste la fe en lo que más querías",
        "te quitaron algo y no te defendiste", "le debes la vida a tu enemigo",
    ],
    "buscas": [
        "saldar una deuda antes de que te cobren", "encontrar a alguien que desapareció", "volver a casa con la cabeza alta",
        "un lugar donde nadie te conozca", "que alguien te perdone", "demostrar que no fuiste tú",
        "recuperar lo que te robaron", "aprender lo que te negaron", "proteger a alguien que no sabe que lo necesita",
        "dinero suficiente para empezar de cero", "la verdad sobre tu familia", "vengarte, aunque ya no estás seguro",
        "un nombre propio, no el de tu familia", "que tu trabajo importe", "cumplir la promesa que rompiste",
        "una cura para alguien querido", "salir de un trato que te ata", "ser libre de quien te manda",
        "terminar lo que empezó tu maestro", "que te dejen en paz", "un hogar, aunque sea pequeño",
        "ganarte el respeto de quien te despreció", "descubrir qué eres capaz de hacer", "deshacer tu mayor error",
        "encontrar a quien te salvó y no dijo su nombre", "llegar a un lugar del que solo has oído hablar",
        "una segunda oportunidad con alguien", "olvidar, o que te olviden", "entender por qué te eligieron a ti",
        "que la persona que quieres esté a salvo", "probar que tus ideas funcionan", "devolver lo que te llevaste",
        "una vida tranquila que nunca has tenido", "saber si aquello fue real",
    ],
}


DEFINERS_PROMPT = """\
Escribe quién es el protagonista de una historia de rol a partir de una tirada de tarot: una carta para cada una \
de sus tres frases. Frases cortas en primera persona (menos de 18 palabras), cada una con dos caras (lo que le ayuda \
también le complica), sin describir su aspecto ni nombrar las cartas:
- eres: su oficio o su don.
- pesa: su pasado o su herida.
- buscas: su deseo.
Tipo de historia: {kinds}. Mundo: {world}.
Protagonista: {player}.
{cards}{keep}{seeds}{language}"""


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
        seeds="".join(f"Ideas para {k}: {ideas(DEFINER_SEEDS[k], 4, rng)}.\n" for k in DEFINERS
                      if any(c["posicion"] == k for c in cards)),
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
    gender = {"ella": "Nombres femeninos.", "él": "Nombres masculinos."}.get(pron, "Nombres que no marquen género.")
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


def rename_repeated(client, world: dict, faces: list[dict], forbidden: list[str]) -> tuple[dict, list[dict]]:
    """Si el mundo trae nombres prohibidos o ya usados, pide otros nuevos en una llamada corta y los sustituye.
    Si esa llamada falla, se queda como estaba (mejor un nombre repetido que no poder empezar)."""
    names = [world["nombre"], *(f["nombre"] for f in faces), *(p.partition(":")[0].strip() for p in world["localizaciones"])]
    repeated = [n for n in dict.fromkeys(names) if n and _clashes(n, forbidden)]
    if not repeated:
        return world, faces
    prompt = (f"Estos nombres de una historia ya están usados o prohibidos: {', '.join(repeated)}. Para cada uno, "
              f"inventa otro nuevo del mismo tipo (persona, lugar o mundo), con este estilo: {world['estilo_nombres']}. "
              f"No uses ninguno de estos, ni variantes parecidas: {', '.join([*forbidden, *names])}. Devuelve solo JSON.")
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
        if old in repeated and new and not _clashes(new, [*forbidden, *names]):
            mapping[old] = new
    return _replace_names(world, mapping), _replace_names(faces, mapping)


# --- lo que ve cada uno ---

def _place_names(world: dict) -> list[str]:
    return [p.partition(":")[0].strip() for p in world.get("localizaciones", [])]


def public_view(world: dict, faces: list[dict], names: dict[str, str] = POSITIONS) -> str:
    """El mundo en Markdown para enseñarlo al jugador: sin el secreto ni lo que ocultan los rostros.
    `names`: cómo se llama cada parte según la trama (ver titles)."""
    lines = [f"### {world['nombre']}", *([f"*{world['resumen']}*", ""] if world.get("resumen") else []),
             world["situacion"], "",
             f"**{names['amenaza_vigente']}:** {world['amenaza_vigente']}", "",
             f"**{names['amenaza_acecho']}:** {world['amenaza_acecho']}", "", "**Rostros**"]
    for p in faces:  # quién es, como en su ficha: su papel, sus motivos y lo que oculta se descubren jugando
        lines.append(f"- **{p['nombre']}**" + (f": {p['quien']}" if p.get("quien") else ""))
    lines += ["", f"**Empiezas en** {world['ubicacion'].rstrip('. ')}: {world['objetivo']}", "",
              f"**Misión:** {world['mision']}", "",
              *([f"**Objetivo final:** {world['objetivo_final']}", ""] if world.get("objetivo_final") else []),
              "**Lugares de la misión:** " + ", ".join(_place_names(world)), "",
              "*El narrador guarda un secreto sobre este mundo.*"]
    return "\n".join(lines)


def world_card(world: dict, faces: list[dict], names: dict[str, str] = POSITIONS) -> dict:
    """Lo mismo que public_view, por partes, para que la página lo enseñe ordenado (sin el secreto)."""
    return {"nombre": world["nombre"], "resumen": world.get("resumen", ""), "situacion": world["situacion"],
            "amenazas": [{"titulo": names["amenaza_vigente"], "texto": world["amenaza_vigente"]},
                         {"titulo": names["amenaza_acecho"], "texto": world["amenaza_acecho"]}],
            # de los rostros, quién es (lo mismo que su ficha): su papel, sus motivos y lo que oculta se descubren jugando
            "rostros": [{"nombre": p["nombre"], "quien": p.get("quien", ""),
                         "romance": p["papel"].endswith(ROMANCE_ROLE[1])} for p in faces],
            "inicio": f"{world['ubicacion'].rstrip('. ')}: {world['objetivo']}", "mision": world["mision"],
            "objetivo_final": world.get("objetivo_final", ""), "lugares": _place_names(world)}


def narrator_view(world: dict, names: dict[str, str] = POSITIONS) -> str:
    """La parte fija del mundo para el narrador: no cambia de un turno a otro, así Ollama la reutiliza (caché).
    Los rostros le llegan como fichas de personaje; el lugar actual y el paso de la aventura, aparte."""
    return "\n".join([
        f"Mundo: {world['nombre']}. {world['situacion']}",
        f"{names['amenaza_vigente']}: {world['amenaza_vigente']}",
        f"{names['amenaza_acecho']} (aún no ha estallado; anúncialo con señales): {world['amenaza_acecho']}",
        f"Estilo de nombres (úsalo para cualquier personaje nuevo): {world['estilo_nombres']}",
        f"Misión: {world['mision']}",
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


# --- la aventura, paso a paso ---

def first_places(setup: dict) -> int:
    """Lugares que se piden al crear la aventura: los de la misión (3) o, con duración, los del acto I."""
    return DURATIONS[setup["duracion"]][0] if setup.get("duracion") in DURATIONS else 3


# Cómo empieza el prólogo. Antes era siempre «vida diaria → cómo le afecta la amenaza → arranque», y todas las
# introducciones se parecían. Cada mundo tiene la suya (fija para ese mundo: los pasos se recalculan cada turno)
OPENINGS = [
    "en mitad de una acción que ya está pasando, sin presentar antes el lugar",
    "con una conversación ya empezada: alguien le pide, le reprocha o le cuenta algo",
    "con algo que se rompe, se pierde o sale mal en su día",
    "con un detalle pequeño y raro que nadie más ha notado",
    "con una noticia que llega: una carta, un rumor, alguien que viene corriendo",
    "con lo que hace siempre a esa hora, y lo que hoy no encaja",
    "con una visita que no esperaba",
    "con una frase de un recuerdo que la escena desmiente enseguida",
    "con un sonido que lo cambia todo, y luego el lugar",
    "con una pequeña victoria o una buena noticia que la amenaza estropea",
]


# las del estilo de narrador elegido se suman a las generales: un noir no abre como un bardo
STYLE_OPENINGS = {
    "noir": ["con un detalle sucio o cansado del lugar, antes que nada", "con una réplica seca de alguien que no se fía"],
    "bardo": ["dirigiéndote al oyente, como quien empieza un cuento en una taberna",
              "con una frase de leyenda que promete más de lo que cuenta"],
    "cronista": ["con un dato preciso del lugar (cuántos viven allí, de qué viven, qué se paga)", "con una costumbre del lugar que hoy se rompe"],
    "acogedor": ["con un pequeño ritual cotidiano (el desayuno, abrir la tienda, una visita de siempre)",
                 "con alguien que te pide un favor pequeño"],
    "romántico": ["con alguien que está más cerca de lo normal", "con una mirada que se sostiene un segundo de más"],
}


# Cuánto se describe el lugar al empezar y al llegar a uno nuevo, según el narrador (idea de Miguel); la prosa lo
# mueve un punto: directa, uno menos; elaborada, uno más
PLACE_DETAIL = [
    "del lugar, solo una o dos pinceladas y enseguida a la acción",
    "sitúa el lugar en dos o tres frases antes de la acción",
    "dedica un párrafo entero a pintar el lugar (cómo es, quién anda por allí, qué se oye) antes de la acción",
]
STYLE_DETAIL = {"noir": 1, "bardo": 2, "cronista": 1, "acogedor": 1, "romántico": 0}


def place_detail(style: str = "", prose: str = "") -> str:
    level = STYLE_DETAIL.get(style, 1) + {"directa": -1, "elaborada": 1}.get(prose, 0)
    return PLACE_DETAIL[max(0, min(level, len(PLACE_DETAIL) - 1))]


def opening(world: dict, style: str = "") -> str:
    """La forma de abrir el prólogo de este mundo: al azar entre mundos, siempre la misma para el mismo."""
    pool = STYLE_OPENINGS.get(style, []) * 2 + OPENINGS  # las del estilo, con más peso
    return pool[zlib.crc32((world.get("nombre", "") + world.get("ubicacion", "")).encode()) % len(pool)]


def adventure_steps(world: dict, player: str, romance_name: str = "", plot_keys: list = (),
                    cards: list[dict] = (), duration: str = "", style: str = "",
                    prose: str = "") -> list[tuple[str, str]]:
    """Los pasos de la aventura: (título, guía para el narrador). Python lleva la cuenta de por cuál va.
    Con duración, las 9Qs (ver DURATIONS); sin ella (partidas de antes), la aventura clásica:
    Prólogo → rostro y misión → una escena por lugar → el giro → clímax → después.
    La trama principal pone los títulos y los giros; la segunda, un hilo en cada escena; la tercera, en el giro y el
    clímax (ver plots.py). `cards`: las cartas de los pasos; la de cada lugar decide qué pasa por el camino."""
    return [(title, guide) for title, guide, _ in _steps(world, player, romance_name, plot_keys, cards, duration, style,
                                                         prose)]


def step_goal(title: str, guide: str, kind: str, happens: str = "") -> str:
    """Lo que el analista comprueba para dar el paso por cumplido, en una frase clara. Antes recibía la guía entera
    del narrador («Viaje hasta…; por el camino…; cobra protagonismo…»), y no sabía qué mirar (Miguel: «revisamos cómo
    funciona checkear objetivos»). Misión: su objetivo y su lugar; suceso o clímax: que haya ocurrido."""
    if kind == "mision":
        goal = guide.partition("Objetivo: ")[2].partition(".")[0].strip()
        if goal:
            return f"{goal} (en {title})"
        return f"conseguir lo que pide esta parte de la misión ({title})"
    what = happens or guide.partition(". ")[0]
    return f"que haya ocurrido esto: {what.strip().rstrip('.')}" if what else ""


def adventure_kinds(world: dict, duration: str = "") -> list[str]:
    """El tipo de cada paso: prologo, mision, suceso (lo mueve el mundo: Q3, Q5, Q6 o el giro), climax o despues."""
    return [kind for *_, kind in _steps(world, "", "", (), (), duration)]


def step_faces(world: dict, duration: str = "") -> dict[int, str]:
    """{paso: clave del rostro que protagoniza esa mini-misión} (ver mission_faces); vacío en la aventura clásica."""
    if duration not in DURATIONS:
        return {}
    missions = [i for i, kind in enumerate(adventure_kinds(world, duration)) if kind == "mision"]
    return dict(zip(missions, mission_faces(duration, world.get("rotacion", ""))))


def mission_index(kinds: list[str], step: int) -> int:
    """Qué mini-misión es el paso `step` (0 la primera), contando solo los pasos de misión anteriores."""
    return kinds[:step].count("mision")


def _steps(world, player, romance_name, plot_keys, cards, duration, style="", prose="") -> list[tuple[str, str, str]]:
    # las tramas llegan como plantillas (plots.resolve) o, en las comprobaciones, como claves de plots.PLOTS
    chosen = [p if isinstance(p, dict) else plots.PLOTS.get(p) for p in plot_keys]
    main, *threads = [p for p in chosen if p] or [plots.PLOTS[plots.DEFAULT]]
    adversary = face_name(world, main["roles"], "rostro_aprovecha")
    fill = lambda text: plots.fill(text, romance_name, world["amenaza_acecho"], adversary)
    scene_thread = f" Además, {fill(threads[0]['hilo'])}." if threads else ""
    end_thread = f" Que también asome {fill(threads[1]['hilo'])}." if len(threads) > 1 else ""
    if not romance_name:
        meet = ""
    elif romance_name.lower() == world.get("rostro_mision", "").lower():  # el rostro de la misión es el romántico
        meet = f" Que este primer encuentro con {romance_name} deje huella: es también el interés romántico del protagonista."
    else:
        meet = f" Presenta también a {romance_name} en un primer encuentro que deje huella."
    steps = [("Prólogo", f"Este turno, 120-160 palabras. Abre {opening(world, style)}; {place_detail(style, prose)}. Que se vea la vida de "
                         f"{player or 'el protagonista'} en {world['ubicacion']} y cómo le toca esto: "
                         f"{world['amenaza_vigente']} Termina con el arranque: {world['objetivo']} ({world['motivo']}).",
              "prologo")]
    propose = (f"Haz que {world['rostro_mision'] or 'un rostro'} entre en escena y proponga o provoque la misión: "
               f"{world['mision']}.{meet}")
    final = f" Lo que está en juego: {world['objetivo_final'].rstrip('.')}." if world.get("objetivo_final") else ""
    climax = (main["pasos"][2], fill(main["climax"]) + final + end_thread + ending_hint(world) + " Cuando se resuelva, cierra la historia "
                                                                            "con sus consecuencias.", "climax")
    after = ("Después", "La aventura principal ha terminado. La historia sigue libre: consecuencias, relaciones, "
                        "nuevos rumbos.", "despues")
    places = world.get("localizaciones", [])

    def road(card_index: int) -> str:
        card = cards[card_index] if card_index < len(cards) else None
        return fill(plots.road(main, card))

    if duration not in DURATIONS:  # la aventura clásica
        steps.append((main["pasos"][0], propose, "mision"))
        for entry in places:
            name, _, rest = entry.partition(":")
            goal = rest.partition("| Objetivo:")[2].strip()
            steps.append((name.strip(), f"Viaje hasta {name.strip()}; por el camino, {road(len(steps))}. Luego, escena "
                                        "allí." + (f" Objetivo: {goal}." if goal else "") + scene_thread, "mision"))
        return steps + [(main["pasos"][1], fill(main["giro"]) + end_thread, "suceso"), climax, after]

    act1, act2, act3 = DURATIONS[duration]
    faces = mission_faces(duration, world.get("rotacion", ""))
    count = 0  # mini-misiones ya puestas

    def missions(n: int, extra_last: str = "") -> None:
        nonlocal count
        for k in range(n):
            i, key = count, faces[count]
            face = face_name(world, main["roles"], key) or "un rostro"
            focus = f" En esta parte cobra protagonismo {face} ({main['roles'][key]})."
            if i < len(places):
                name, _, rest = places[i].partition(":")
                title, goal = name.strip(), rest.partition("| Objetivo:")[2].strip()
                guide = (f"Viaje hasta {title}; por el camino, {road(len(steps))}. Luego, escena allí (al llegar, " + place_detail(style, prose) + ")."
                         + (f" Objetivo: {goal}." if goal else ""))
            else:  # aún no preparada (se prepara al llegar a su acto): el narrador improvisa
                title = f"Misión {i + 1}"
                guide = (f"Una nueva parte de la misión, en un lugar nuevo y con un objetivo que acerque al final; por "
                         f"el camino, {road(len(steps))}.")
            guide = (propose + " Después: " if i == 0 else "") + guide + focus + scene_thread
            if k == n - 1 and extra_last:
                guide += " " + extra_last
            steps.append((title, guide, "mision"))
            count += 1

    missions(act1)  # lo extraño del final del acto I lo añade el narrador al llegar (ChatController._odd_event)
    steps.append((main["enlace"][0], fill(main["enlace"][1]), "suceso"))
    before = world.get("revelacion_en", "")
    before = min(int(before), act2) if str(before).isdigit() else (act2 + 1) // 2  # mundos de antes: a la mitad
    reveal = REVELATIONS.get(world.get("revelacion", ""), main["revelacion"])
    missions(before)
    steps.append((reveal[0], fill(reveal[1]), "suceso"))
    missions(act2 - before)
    steps.append((main["pasos"][1], fill(main["giro"]) + end_thread, "suceso"))
    missions(act3, f"Es la preparación del golpe final: que el protagonista elija cómo y dónde enfrentarse a "
                   f"{adversary or 'su adversario'}.")
    return steps + [climax, after]


# --- las mini-misiones de los actos II y III: se preparan al llegar, con lo que ya ha pasado ---

MISSIONS_PROMPT = """Continúas una historia interactiva. Prepara las siguientes partes de la misión.
Tipo de historia: {genres}. {tone}
EL TIPO DE HISTORIA MARCA EL TONO Y LA ESCALA, por encima de todo lo demás. {scale}
{plot}
{premise}Protagonista: {player}. Lo que busca y lo que le pesa tienen que notarse en los momentos y en el objetivo de \
cada parte.
El mundo:
{world}
Lugares que ya han salido: {old_places}.
Personajes que existen: {people}. No inventes personajes con nombre: si hace falta alguien nuevo, sin nombre.
Lo que ha pasado en la historia:
{story}
Momento de la aventura: {moment}
{event}Devuelve solo JSON con localizaciones: {places} Lugares nuevos, distintos de los anteriores, coherentes con lo que \
ha pasado. {places_names}, sin repetir ninguno ya usado ni estos: {banned}. En los nombres evita palabras gastadas: {banned_words}.
{language}
"""
# el gran momento al que se acaba de llegar (enlace, revelación, giro o clímax): su plantilla es la intención; la IA
# la concreta con lo que ha pasado de verdad, para que no parezca escrito antes de empezar
EVENT_PROMPT = """El gran momento al que llega ahora la historia: {title}. Lo que debe ocurrir, en general: {guide}
{final}Escribe en «momento» cómo ocurre en ESTA historia (máximo 50 palabras): concreto, con los personajes, lugares y \
decisiones que ya han salido, y que sea consecuencia de lo que el protagonista ha hecho. Respeta la intención de lo \
que debe ocurrir; no lo resuelvas ni cierres la historia.
"""
# al empezar una parte nueva de la aventura (tras el enlace, la revelación o el giro): cómo acabó la anterior y qué
# persigue el protagonista en esta. Así la parte nueva tira de lo vivido en la anterior sin estar escrita de antemano
PART_PROMPT = """Empieza una parte nueva de la aventura. Escribe también:
- cierre: cómo terminó la parte anterior (máximo 50 palabras): lo que el protagonista consiguió y decidió, y lo que \
quedó abierto.
- objetivo_parte: lo que el protagonista persigue ahora, en esta parte (máximo 15 palabras, empezando por un verbo \
en infinitivo): concreto, consecuencia de lo que hizo y de lo que quedó abierto, y que le acerque al objetivo final. \
Si lo que ha hecho el protagonista no encaja con lo previsto, manda lo que ha hecho.
"""
# la carta del acto que empieza (la tirada de la historia, omens.py): el rumbo de esta parte, sin fijar lo que pasa
ACT_RULE = ("La tirada de la historia marca el rumbo de este acto con esta carta: {card}. Interprétala de forma "
            "concreta (sin nombrarla) para el objetivo de esta parte y el momento, siempre a partir de lo vivido.\n")
MOMENTS = {"enlace": "acaban de descubrir que lo extraño y la amenaza están unidos; ahora toca llevar la lucha al "
                     "adversario y ganar terreno.",
           "revelacion": "se acaba de descubrir algo que lo cambia todo y lo ganado se tambalea; toca "
                         "recuperarse y seguir avanzando.",
           "crisis": "acaba de estallar lo que acechaba y todo está en juego; toca preparar el golpe final."}


def prepare_event(client, setup: dict, story: str, start: int, count: int, moment: str, used: list[str] = (),
                  event: tuple[str, str] = (), part: dict | None = None, act: str = "") -> tuple[list[str], str]:
    """Al llegar a un gran momento: (lugares de las mini-misiones `start`..`start+count-1`, «Nombre: descripción | Objetivo: …»; cómo
    ocurre ese momento en esta historia, según lo vivido). `event`: (título, guía de la plantilla); sin él, "".
    Con count 0 solo se escribe el momento. `part`: si llega (un dict), se pide además el cierre de la parte anterior y
    el objetivo de la nueva, y se guardan en él («cierre», «objetivo»).
    Lanza OSError si la IA falla y ValueError si no responde JSON."""
    world, main = setup["mundo"], plots.main(setup)
    prompt = MISSIONS_PROMPT.format(
        genres=kinds(setup), tone=tone_line(setup), scale=scale_rule(setup),
        plot=plot_fields(setup)["plot"], world=narrator_view(world, titles(setup)), premise=premise(setup),
        player=player_line(setup),
        old_places=", ".join(_place_names(world)) or "ninguno", story=story or "(sin resumen)",
        moment=MOMENTS.get(moment, ""), places=places_rule(setup, count, main["roles"], start=start) if count else
        "una lista vacía (no hacen falta lugares).",
        event=EVENT_PROMPT.format(title=event[0], guide=event[1], final=(
            f"El objetivo final de la aventura, que no cambia: {world['objetivo_final']} Que este momento acerque o "
            "complique el camino hacia él.\n") if world.get("objetivo_final") else "")
        + (PART_PROMPT if part is not None else "")
        + (ACT_RULE.format(card=act) if part is not None and act else "") if event else "",
        people=", ".join(r.partition(":")[0].strip() for r in world.get("rostros", [])) or "ninguno",
        banned=", ".join([*BANNED_NAMES, *used]), banned_words=", ".join(BANNED_WORDS), language=LANGUAGE,
        **names_fields(setup))
    place = {"type": "object", "properties": {k: _TEXT for k in ("nombre", "descripcion", "objetivo")},
             "required": ["nombre", "descripcion", "objetivo"]}
    properties = {"localizaciones": {"type": "array", "items": place}} | ({"momento": _TEXT} if event else {})
    if event and part is not None:
        properties |= {"cierre": _TEXT, "objetivo_parte": _TEXT}
    data = client.chat_json([Message("user", prompt)], {"type": "object", "properties": properties,
                                                        "required": list(properties)},
                            temperature=0.8, max_tokens=EVENT_TOKENS)
    if not isinstance(data, dict):
        raise ValueError("la respuesta no es un objeto JSON")
    known = {n.lower() for n in _place_names(world)}
    happens = _text(data.get("momento"), 60) if event else ""
    if event and part is not None:
        part["cierre"] = _text(data.get("cierre") or "", 60)
        part["objetivo"] = _text(data.get("objetivo_parte") or "", 18).rstrip(".")
    return [p for p in _places(data.get("localizaciones"), count) if p.partition(":")[0].strip().lower() not in known
            and not any(_clashes(word, [*BANNED_NAMES, *used]) for word in p.partition(":")[0].split()
                        if word[:1].isupper())][:count], happens  # «Torre Vark»: cuenta cada nombre propio
