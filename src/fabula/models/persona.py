"""La personalidad de partida del protagonista: una carta de los Arcanos Mayores.

El jugador la elige en «Tu personaje» o la saca al azar (entonces puede salir invertida: la cara de sombra). No es una
lista de opciones con una por defecto: sin carta, el personaje empieza sin personalidad fijada y se define jugando.
Es un punto de partida, no una jaula: el analista anota cuándo el jugador actúa en contra o muestra algo nuevo
(estado «caracter»), y el narrador lo tiene en cuenta. La edad y el género cambian cómo se expresa.
Las frases describen lo que hace, no adjetivos: así valen para ella, él o elle. Todas valen para un menor.
"""
import random

from fabula.models.tarot import MAJORS

# carta → (del derecho, invertida)
PERSONALITIES = {
    "El Loco": ("se lanza sin mirar, todo le despierta curiosidad y disfruta de lo nuevo",
                "corre riesgos absurdos, huye de los compromisos y no mide las consecuencias"),
    "El Mago": ("tiene ingenio y recursos para todo, y sabe convencer",
                "enreda, manipula y promete más de lo que puede dar"),
    "La Sacerdotisa": ("observa y calla, se fía de su intuición y sabe más de lo que dice",
                       "guarda secretos que le alejan de todos y no se abre a nadie"),
    "La Emperatriz": ("cuida de los suyos, comparte lo que tiene y disfruta de la vida",
                      "se desvive por los demás hasta asfixiarlos y le cuesta soltar"),
    "El Emperador": ("toma el mando, pone orden y cumple su palabra",
                     "necesita controlarlo todo y no soporta que le lleven la contraria"),
    "El Sumo Sacerdote": ("vive según sus principios, respeta lo que le enseñaron y da buenos consejos",
                          "o juzga a los demás con sus normas o desprecia cualquier norma"),
    "Los Enamorados": ("se guía por el corazón y por la lealtad a quien quiere",
                       "duda entre dos caminos y le aterra elegir mal"),
    "El Carro": ("va a por lo que quiere sin descanso y le encanta ganar",
                 "arrolla a quien se cruza y no sabe parar a tiempo"),
    "La Fuerza": ("tiene coraje y paciencia, y domina su genio con calma",
                  "el miedo o la ira se le escapan cuando más falta hace la calma"),
    "El Ermitaño": ("prefiere la soledad, piensa antes de actuar y busca la verdad",
                    "se aísla, desconfía de todo el mundo y no deja entrar a nadie"),
    "La Rueda de la Fortuna": ("se adapta a todo, confía en la suerte y fluye con los cambios",
                               "cree que nada depende de sus actos y se deja llevar"),
    "La Justicia": ("necesita la verdad y lo justo, aunque le cueste",
                    "juzga con dureza a los demás y se perdona sus propias faltas"),
    "El Colgado": ("ve las cosas desde otro ángulo y se sacrifica por los demás",
                   "aplaza las decisiones y se sacrifica por quien no lo merece"),
    "La Muerte": ("cierra etapas sin mirar atrás y cambia cuando hace falta",
                  "no suelta lo que perdió y le aterra cambiar"),
    "La Templanza": ("busca el equilibrio, media en las peleas y tiene paciencia",
                     "va de un extremo a otro y se impacienta por todo"),
    "El Diablo": ("ambiciona mucho sin disimularlo y sabe ganarse a los demás con lo que desean",
                  "le atan sus vicios, sus miedos o lo que desea, y lo sabe"),
    "La Torre": ("dice las verdades que nadie quiere oír y no teme romper lo establecido",
                 "estalla cuando se siente sin salida y lo rompe todo"),
    "La Estrella": ("tiene esperanza contra todo y contagia ganas de seguir",
                    "ha perdido la fe en sí y en los demás, aunque aún la busca"),
    "La Luna": ("sueña, intuye y sabe moverse entre sombras y medias verdades",
                "vive entre miedos y fantasías, y le cuesta distinguir lo real"),
    "El Sol": ("tiene una alegría sincera y confianza en sí, y anima allí donde llega",
               "su entusiasmo le ciega y presume más de la cuenta"),
    "El Juicio": ("escucha su vocación, no huye de su pasado y sabe empezar de nuevo",
                  "no se perdona un error del pasado y lo revive una y otra vez"),
    "El Mundo": ("tiene los pies en la tierra, termina lo que empieza y se siente en su sitio",
                 "le falta cerrar algo para estar en paz y nunca acaba de llegar"),
}
CHANGES_KEPT = 3  # los últimos cambios de carácter que recibe el narrador


def parse(text: str) -> tuple[str, bool] | None:
    """«El Loco, invertida» → ("El Loco", True); None si no es una carta de personalidad."""
    text = " ".join(str(text or "").split())
    name = text.removesuffix(", invertida")
    return (name, name != text) if name in PERSONALITIES else None


def clean(text: str) -> str:
    """Lo que se guarda: la carta tal cual si es válida; "" si no."""
    card = parse(text)
    return (card[0] + (", invertida" if card[1] else "")) if card else ""


def draw(rng=random) -> str:
    """Una carta al azar, del derecho o invertida."""
    return rng.choice(list(PERSONALITIES)) + (", invertida" if rng.random() < 0.5 else "")


def meaning(text: str) -> str:
    card = parse(text)
    return PERSONALITIES[card[0]][card[1]] if card else ""


def line(setup: dict) -> str:
    """«El Loco: se lanza sin mirar…» para la ficha del protagonista; "" sin carta."""
    text = clean(setup.get("personalidad", ""))
    return f"{text}: {meaning(text)}" if text else ""


def rule(setup: dict, changes: list[str] = ()) -> str:
    """Cómo usa el narrador la personalidad de partida (la carta va en la ficha del protagonista, world.player_line)
    y lo que ha ido cambiando; "" sin carta ni cambios."""
    out = []
    if line(setup):
        out.append("Su personalidad de partida (su carta) es un punto de partida, no una jaula, y nunca decides por el "
                   "jugador: se nota en cómo le ven y le tratan los demás, en lo que le resulta fácil o le tienta, y "
                   "en los detalles. Se expresa según su edad y su género. Si el jugador actúa en contra de ella, los "
                   "demás lo notan (sorpresa, recelo, un comentario) y su forma de ser va cambiando.")
    if changes:
        out.append("Cómo ha cambiado su forma de ser con lo que ha hecho: " + "; ".join(changes) + ".")
    return " ".join(out)


def options() -> list[dict]:
    """Para la página: [{"carta", "derecho", "invertida"}]."""
    return [{"carta": k, "derecho": v[0], "invertida": v[1]} for k, v in PERSONALITIES.items()]


assert set(PERSONALITIES) == set(MAJORS), "una personalidad por arcano mayor"

if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.persona
    assert parse("El Loco, invertida") == ("El Loco", True) and parse("Reina de Copas") is None
    assert clean(" El  Mago ") == "El Mago" and clean("cualquier cosa") == ""
    assert parse(draw(random.Random(2)))
    assert "no una jaula" in rule({"personalidad": "El Sol"}) and rule({}) == ""
    print("ok", line({"personalidad": draw()}))
