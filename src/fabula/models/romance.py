"""Tipos de trama romántica (Miguel: «en romántico, ¿qué tramas pueden darse?»). Antes el romance era una sola
plantilla (plots.PLOTS["romance"]) y todas las historias de amor seguían el mismo arco. Ahora cada partida con trama
romántica tiene un tipo, que cambia lo que os separa, lo que se avecina, el giro, la revelación, el clímax, la
tensión y la actitud de los demás, y añade las fases del vínculo por misión y los finales posibles.

- Sin botones (Miguel no los quiere): el tipo sale de lo que el jugador escribe en «interés romántico» («mi ex»,
  «mi enemigo»…) y, si no dice nada que lo delate, se sortea. Se guarda en historia.md («Tipo de romance»), así que
  no cambia a mitad de partida, y se ve en «Estructura de la historia».
- Todo es guía para la IA, no una jaula: lo vivido manda.
"""
import random

# clave → nombre, palabras que lo delatan en lo que escribe el jugador, y los campos de la plantilla que cambia
TYPES = {
    "enemigos": {
        "nombre": "Enemigos a amantes",
        "palabras": ("enemig", "rival", "odio", "detest", "no soporto", "nos odiamos"),
        "vigente": "estáis en lados opuestos y os la tenéis jurada: un agravio, una competición o un bando",
        "acecho": "algo que os obligará a aliaros contra un mal mayor, o a destruiros",
        "giro": "La alianza forzosa: {acecho} Tenéis que confiar el uno en el otro, y el odio empieza a no ser odio.",
        "revelacion": ("Lo que de verdad pasó", "El agravio que os enfrentaba no fue como creías: {romance} tenía sus "
                                                 "razones, o alguien os enfrentó a propósito."),
        "climax": "Elegir: rendirte a lo que sientes por {romance} o volver a tu bando, con un precio.",
        "meta": "dejar de ser enemigos con {romance} y decidir si estáis juntos",
        "tension": "pullas, orgullo, competir por lo mismo, una tregua que se rompe; nada de peligro físico",
        "actitud": "toman partido: unos te llaman traidor, otros apuestan por vosotros",
    },
    "segunda": {
        "nombre": "Segunda oportunidad",
        "palabras": ("mi ex", "ex ", "antigu", "segunda oportunidad", "volver con", "reencuentro", "nos dejamos",
                     "hace años"),
        "vigente": "ya hubo algo entre vosotros y acabó mal; lo que lo rompió sigue ahí",
        "acecho": "algo del pasado que vuelve y os obligará a decidir si lo intentáis otra vez",
        "giro": "El pasado vuelve: {acecho} La misma herida que os separó se abre otra vez.",
        "revelacion": ("Por qué se rompió", "Sale a la luz por qué se rompió de verdad: algo que {romance} calló, o "
                                            "algo que tú no viste."),
        "climax": "Intentarlo otra vez con {romance}, sabiendo lo que costó la primera, o dejarlo ir del todo.",
        "meta": "cerrar lo que os separó y decidir si lo intentáis otra vez con {romance}",
        "tension": "recuerdos que duelen, reproches a medias, lo que pudo ser; nada de peligro físico",
        "actitud": "os conocen de antes: opinan, recuerdan, avisan o empujan a que lo arregléis",
    },
    "prohibido": {
        "nombre": "Amor prohibido",
        "palabras": ("prohibid", "bando", "noble", "prometid", "imposible", "no deberíamos", "clase", "familia enemiga"),
        "vigente": "un deber, una clase, un bando o una promesa que hace imposible lo vuestro",
        "acecho": "el día en que alguien lo descubra, o en que tengáis que cumplir con lo que se espera",
        "giro": "Os descubren: {acecho} Lo vuestro deja de ser secreto y tiene consecuencias.",
        "revelacion": ("El precio", "Se ve lo que de verdad costaría estar juntos: a quién dañaría y qué perderíais."),
        "climax": "Elegir entre {romance} y el deber, la familia o el bando, con un precio que no se puede evitar.",
        "meta": "encontrar la manera de estar con {romance} pese a lo que lo prohíbe, o elegir otra cosa",
        "tension": "encuentros a escondidas, casi os pillan, alguien sospecha; el peligro es social, no físico",
        "actitud": "vigilan y juzgan: el deber y el qué dirán pesan; algún cómplice os cubre",
    },
    "amigos": {
        "nombre": "De amigos a algo más",
        "palabras": ("amig", "de toda la vida", "confidente", "a fuego lento", "slow burn", "compañero de piso"),
        "vigente": "sois amigos y nadie quiere estropearlo, pero algo concreto lo pone a prueba (otra persona, un "
                   "compromiso, una marcha)",
        "acecho": "algo que hará imposible seguir fingiendo que solo sois amigos",
        "giro": "Ya no se puede callar: {acecho} Algo os obliga a miraros de otra forma.",
        "revelacion": ("Lo que sentía", "Sale a la luz que {romance} también lo sentía (o que alguien más lo sabía)."),
        "climax": "Arriesgar la amistad con {romance} por algo más, o protegerla y quedarte con la duda.",
        "meta": "decirle a {romance} lo que sientes sin perder lo que ya teníais",
        "tension": "lo que no se dice, celos que no tocan, un casi beso, alguien más que se interesa; nada de peligro",
        "actitud": "todos lo ven menos vosotros: bromean, empujan o se interponen sin saberlo",
    },
    "fingido": {
        "nombre": "Trato fingido",
        "palabras": ("fingid", "falso", "conveniencia", "trato", "matrimonio", "fingir", "pareja falsa", "tapadera"),
        "vigente": "un acuerdo: fingís ser pareja o estáis comprometidos por conveniencia",
        "acecho": "el día en que el trato termine, o en que alguien descubra que es mentira",
        "giro": "El trato se rompe: {acecho} La mentira sale a la luz, o deja de ser mentira.",
        "revelacion": ("Lo que no era fingido", "Algo de lo que fingíais era verdad; o {romance} aceptó el trato por "
                                                "una razón que no te dijo."),
        "climax": "Seguir con {romance} sin trato de por medio, o cumplir lo pactado y separaros.",
        "meta": "acabar el trato con {romance} y decidir si lo vuestro era fingido",
        "tension": "mantener la mentira delante de los demás, gestos que se escapan, reglas del trato que se rompen",
        "actitud": "se lo creen (o casi): felicitan, sospechan; alguien quiere desenmascararos",
    },
    "triangulo": {
        "nombre": "Triángulo",
        "palabras": ("triángulo", "entre dos", "dos personas", "no sé a quién", "dos amores"),
        "vigente": "dos personas, dos vidas posibles: {romance} y otra que también te importa",
        "acecho": "el momento en que tendrás que elegir y alguien saldrá herido",
        "giro": "Las dos vidas chocan: {acecho} Ya no puedes estar con un pie en cada una.",
        "revelacion": ("Lo que ocultaban", "Una de las dos personas oculta algo que cambia la elección."),
        "climax": "Elegir entre {romance} y la otra vida (o ninguna), sabiendo que alguien sale herido.",
        "meta": "elegir con quién estar, sabiendo lo que pierdes",
        "tension": "celos, comparaciones, citas que se cruzan; el rival no es malo, solo es otra opción",
        "actitud": "cada cual tiene su favorito: aconsejan, presionan o guardan secretos de uno a otro",
    },
    "companeros": {
        "nombre": "Compañeros a la fuerza",
        "palabras": ("viaje", "compañer", "forzad", "convivir", "encerrad", "atrapad", "misión juntos"),
        "vigente": "estáis obligados a ir juntos (un viaje, un encargo, un encierro) y no os elegisteis",
        "acecho": "el final del viaje o del encargo, cuando cada uno vuelva a su vida",
        "giro": "El camino se tuerce: {acecho} Os separan, u os quedáis solos y sin plan.",
        "revelacion": ("Por qué está aquí", "Sale a la luz por qué {romance} aceptó este viaje o encargo de verdad."),
        "climax": "Al llegar el final: seguir con {romance} o volver cada uno a su vida.",
        "meta": "terminar juntos lo que os obligó a ir juntos y decidir qué sois",
        "tension": "convivir a la fuerza: manías, roces, noches en vela, un contratiempo que os obliga a estar cerca",
        "actitud": "os ven como pareja aunque no lo seáis: lo dan por hecho y comentan",
    },
    "identidad": {
        "nombre": "Identidad oculta",
        "palabras": ("identidad", "disfraz", "no es quien", "doble vida", "incógnito", "secreta", "oculta"),
        "vigente": "uno de los dos no es quien dice ser, y lo vuestro empieza sobre esa mentira",
        "acecho": "el día en que la verdad salga, por las buenas o por las malas",
        "giro": "La máscara cae: {acecho} Se descubre quién es en realidad, y todo lo vivido se pone en duda.",
        "revelacion": ("Quién eres", "Asoma la verdadera identidad de {romance} (o la tuya), aún sin estallar."),
        "climax": "Querer a {romance} tal como es de verdad, o no poder perdonar la mentira.",
        "meta": "que la verdad salga y decidir si se puede querer a quien {romance} es de verdad",
        "tension": "casi descubrir el secreto, mentiras que crecen, alguien que reconoce a quien no debería",
        "actitud": "cada uno conoce una cara distinta: unos creen la mentira, otros la sospechan",
    },
}

# el vínculo, por fases a lo largo de las misiones (la crisis llega con el giro y la elección en el clímax)
PHASES = ("chispa, un roce que nadie admite", "acercamiento, un momento a solas",
          "duda, alguien da un paso atrás")

# los finales posibles: manda lo vivido (las decisiones, cómo le has tratado)
ENDINGS = ("juntos, con lo que haya costado", "separados, por lo que eligió cada uno",
           "agridulce: juntos pero con una herida, o separados pero en paz")


def detect(text: str) -> str:
    """El tipo que delata lo que escribió el jugador («mi ex» → segunda); "" si no se ve ninguno."""
    from fabula.models.plot_types import best
    return best(TYPES, text)


def choose(setup: dict, rng=random) -> str:
    """El tipo de romance de esta partida: el que se lee en «interés romántico» o, si no, uno al azar."""
    return detect(setup.get("interes", "")) or list(TYPES)[rng.randrange(len(TYPES))]


def overlay(plot: dict, kind: str) -> dict:
    """La plantilla de romance con lo de su tipo encima (y las fases y finales); igual si no hay tipo."""
    t = TYPES.get(kind)
    if not t:
        return plot
    # lo que va al prompt del mundo y a la escena sin rellenar ({romance} solo se rellena en los pasos)
    plain = {k: t[k].replace("{romance}", "el interés romántico") for k in ("vigente", "acecho", "actitud", "meta")}
    return dict(plot, **plain, **{k: t[k] for k in ("giro", "revelacion", "climax", "tension")},
                tipo=t["nombre"], fases=PHASES, finales=ENDINGS)


def phase(i: int, total: int) -> str:
    """La fase del vínculo en la mini-misión i de total (0, 1… total-1)."""
    return PHASES[min(i * len(PHASES) // max(total, 1), len(PHASES) - 1)]


# --- Romance como trama principal (Miguel, 7 dic: «¿se sube la intensidad o la importancia?»). No se sube la
# intensidad (la elige el jugador); sube el peso: las escenas románticas hacen avanzar la historia, llegan a la
# intensidad elegida (sin quedarse un escalón por debajo, como un respiro) y tienen sitio; el vínculo se ve en la ficha
# Al crear el mundo (Miguel, 7 dic: «Lo que os separa» salió como «la amistad entre tú y quien te conoce sin
# armadura funciona… con un conjuro de distancia mal lanzado»: copió la guía y la mezcló con una situación ajena)
WORLD_NOTE = (" Es una historia de amor: la situación del mundo es el escenario del vínculo (lo que pasa en el mundo es "
              "lo que junta o separa a la pareja), sin magia ni peligros que no tengan que ver con ellos.")
VIGENTE_NOTE = (". Escríbelo como algo concreto de este mundo, con palabras sencillas y el nombre del interés "
                "romántico; no copies esta guía")
MAIN_START = 5.0  # atracción inicial del interés romántico cuando el romance es la trama principal (si no, 4)
MAIN_SCENE = ("Es una historia de amor: este momento con {name} es la trama principal, no un paréntesis. Si encaja, "
              "puede cumplir el objetivo del paso, y que deje huella en el vínculo.")
STAGES = {"crisis": "crisis, algo os separa", "eleccion": "la elección"}


def is_main(setup: dict) -> bool:
    """¿El romance es la trama principal de la partida (la primera)?"""
    return (setup.get("trama") or [])[:1] == ["romance"]


def stage(steps: list[tuple[str, str]], kinds: list[str], i: int, crisis_title: str) -> str:
    """En qué punto está el vínculo en el paso i: la fase de la mini-misión (chispa, acercamiento, duda), la crisis
    tras el giro o la elección en el clímax. "" antes de la primera fase (prólogo) o sin pasos."""
    for j in range(min(i, len(steps) - 1), -1, -1):
        title, guide = steps[j]
        if j < len(kinds) and kinds[j] in ("climax", "despues"):
            return STAGES["eleccion"]
        if title == crisis_title:
            return STAGES["crisis"]
        for p in PHASES:
            if f": {p}." in guide:
                return p
    return ""
