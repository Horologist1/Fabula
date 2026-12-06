"""Las tiradas del principio: la historia sale de las cartas, no de opciones predefinidas.

1. «Echar las cartas» (formulario): cada opción que el jugador no ha tocado (trama, ambientación, tono, fantasía) sale
   de una carta. La carta decide la opción por su arcano y su palo, y su sentido explica por qué salió.
2. La tirada de la historia (en el formulario): tres cartas, una por acto. La del acto I la lee el creador del mundo
   (el mundo de partida y la misión) y la del acto III inspira el objetivo final; cada una se vuelve a leer al empezar
   su acto, para escribir el objetivo de esa parte con lo vivido (steps.prepare_event). Se tiran las tres a la vez.
"""
import random

from fabula.models.tarot import MAJORS, VALUES, COURT, label, meaning

# --- 1. Echar las cartas en el formulario ---
# Trama por arcano mayor (el del derecho; invertida, la segunda si la hay) y por palo para las demás
MAJOR_PLOTS = {
    "El Loco": ["Aventura"], "El Mago": ["Golpe o atraco"], "La Sacerdotisa": ["Misterio"],
    "La Emperatriz": ["Cozy / slice of life"], "El Emperador": ["Intriga política"],
    "El Sumo Sacerdote": ["Secretos de familia"], "Los Enamorados": ["Romance"], "El Carro": ["Competición"],
    "La Fuerza": ["Supervivencia"], "El Ermitaño": ["Misterio"], "La Rueda de la Fortuna": ["Golpe o atraco"],
    "La Justicia": ["Venganza"], "El Colgado": ["Secretos de familia"], "La Muerte": ["Terror"],
    "La Templanza": ["Cozy / slice of life"], "El Diablo": ["Thriller"], "La Torre": ["Supervivencia"],
    "La Estrella": ["Aventura"], "La Luna": ["Terror", "Misterio"], "El Sol": ["Cozy / slice of life"],
    "El Juicio": ["Venganza"], "El Mundo": ["Aventura"],
}
SUIT_PLOTS = {"Copas": ["Romance", "Secretos de familia"], "Espadas": ["Intriga política", "Thriller", "Venganza"],
              "Bastos": ["Aventura", "Competición", "Supervivencia"], "Oros": ["Golpe o atraco", "Cozy / slice of life"]}
SUIT_SETTINGS = {"Copas": ["Pueblo o vida rural", "Cuento de hadas"],
                 "Espadas": ["Contemporánea urbana", "Cyberpunk", "Ciencia ficción"],
                 "Bastos": ["Fantasía", "Postapocalíptica", "Guerra"],
                 "Oros": ["Histórica", "Instituto o universidad", "Contemporánea urbana"]}
MAJOR_SETTINGS = ["Fantasía", "Cuento de hadas", "Histórica", "Ciencia ficción"]
FIELDS = {"trama": "La trama", "ambientacion": "La ambientación", "registro": "El tono", "fantasia": "La fantasía"}


def _suit(card: str) -> str:
    return card.partition(" de ")[2]


def _number(card: str) -> int:
    """1-10 en las numeradas, 11-14 en las figuras, 0-21 en los arcanos mayores (su orden)."""
    if card in MAJORS:
        return list(MAJORS).index(card)
    head = card.partition(" de ")[0]
    values = {v: k for k, v in VALUES.items()} | {f: 11 + i for i, f in enumerate(COURT)}
    return values.get(head, 0)


def option_for(field: str, card: str, reversed_: bool, minor: bool = False) -> str:
    """La opción del formulario que decide una carta."""
    n = _number(card)
    if field == "trama":
        pool = MAJOR_PLOTS.get(card) or SUIT_PLOTS[_suit(card)]
        pick = pool[(1 if reversed_ else 0) % len(pool)] if card in MAJORS else pool[n % len(pool)]
        return "Aventura" if minor and pick == "Romance" else pick
    if field == "ambientacion":
        pool = MAJOR_SETTINGS if card in MAJORS else SUIT_SETTINGS[_suit(card)]
        return pool[n % len(pool)]
    if field == "registro":  # del derecho, luz; invertida, sombra. Los mayores, más extremos
        if reversed_:
            tone = "oscuro" if card in MAJORS or _suit(card) in ("Espadas", "Bastos") else "melancolico"
            return "drama" if minor and tone == "oscuro" else tone
        return "amable" if _suit(card) in ("Copas", "Oros") or card in ("El Sol", "La Estrella", "La Templanza") \
            else "drama"
    if field == "fantasia":
        if card in MAJORS:
            return "desbordante" if reversed_ else "equilibrada"
        return {"Copas": "contenida", "Bastos": "equilibrada", "Espadas": "ninguna", "Oros": "ninguna"}[_suit(card)]
    raise ValueError(field)


def cast_form(fields: list[str], rng: random.Random, minor: bool = False, deck: list[str] | None = None) -> list[dict]:
    """Una carta por campo: [{"campo", "titulo", "carta", "invertida", "valor", "lectura"}]."""
    from fabula.models.tarot import VISIONS
    cards = rng.sample(deck or VISIONS, len(fields))
    out = []
    for field, card in zip(fields, cards):
        reversed_ = rng.random() < 0.5
        value = option_for(field, card, reversed_, minor)
        out.append({"campo": field, "titulo": FIELDS[field], "carta": card + (", invertida" if reversed_ else ""),
                    "invertida": reversed_, "valor": value,
                    "lectura": f"{value}: {meaning(card, reversed_)}"})
    return out


# --- 2. La tirada de la historia: tres cartas antes del mundo ---
STORY_CARDS = {
    "acto1": ("Acto I · Planteamiento", "el primer acto: el mundo de partida, la misión y el primer paso"),
    "acto2": ("Acto II · Nudo", "el segundo acto, que aún no ha llegado: no lo uses ahora, solo como rumbo lejano"),
    "acto3": ("Acto III · Desenlace", "el tercer acto, que aún no ha llegado: inspira solo el objetivo final"),
}
# qué acto empieza en cada parte de la aventura (las partes las separan el enlace, la revelación y la crisis)
PART_ACTS = {1: "acto1", 2: "acto2", 3: "acto2", 4: "acto3"}
SETUP_KEY = "carta_{}"  # en historia.md: «Carta del acto I: La Luna, invertida»


def stored(setup: dict) -> list[dict]:
    """Las cartas de la historia guardadas en el setup, como en una tirada: [{"posicion", "carta", "invertida"}]."""
    cards = []
    for key in STORY_CARDS:
        text = setup.get(SETUP_KEY.format(key), "")
        if text:
            name = text.removesuffix(", invertida")
            cards.append({"posicion": key, "carta": name, "invertida": name != text})
    return cards


def draw_story(setup: dict, rng: random.Random, only: str = "") -> dict:
    """Saca las tres cartas (o vuelve a sacar una, `only`) sin repetir las que ya están. Devuelve lo que hay que
    guardar en el setup: {"carta_tema": "La Luna, invertida", …}."""
    from fabula.models.tarot import VISIONS
    current = {c["posicion"]: c for c in stored(setup)}
    taken = {c["carta"] for k, c in current.items() if k != only}
    result = {}
    for key in STORY_CARDS:
        if only and key != only and key in current:
            continue
        card = rng.choice([v for v in VISIONS if v not in taken])
        taken.add(card)
        result[SETUP_KEY.format(key)] = card + (", invertida" if rng.random() < 0.5 else "")
    return result


def story_view(setup: dict) -> list[dict]:
    """Para la página: [{"posicion", "titulo", "carta", "lectura"}], con el sentido tradicional de cada carta."""
    return [{"posicion": c["posicion"], "titulo": STORY_CARDS[c["posicion"]][0],
             "carta": c["carta"] + (", invertida" if c["invertida"] else ""),
             "lectura": meaning(c["carta"], c["invertida"])} for c in stored(setup)]


def act_card(setup: dict, part: int) -> str:
    """La carta del acto en el que empieza la parte `part` de la aventura, con su sentido; "" si no hay tirada."""
    key = PART_ACTS.get(part, "acto3")
    card = next((c for c in stored(setup) if c["posicion"] == key), None)
    return f"{STORY_CARDS[key][0]}: {label(card['carta'], card['invertida'])}" if card else ""


def act_start(setup: dict, part: int) -> str:
    """«Acto II · Nudo, con La Luna, invertida» si la parte `part` abre un acto (2 y 4; la 1 ya se vio al crear el
    mundo); "" si no abre ninguno o no hay tirada. Para enseñar en la partida qué carta toma el relevo (Miguel)."""
    key = PART_ACTS.get(part)
    if part < 2 or not key or key == PART_ACTS.get(part - 1):
        return ""
    card = next((c for c in stored(setup) if c["posicion"] == key), None)
    return f"{STORY_CARDS[key][0]}, con {card['carta']}" + (", invertida" if card["invertida"] else "") if card else ""


def story_hint(position: str) -> str:
    """Qué significa la posición, para el creador del mundo («tema (de qué trata en el fondo…)»)."""
    return f" ({STORY_CARDS[position][1]})" if position in STORY_CARDS else ""


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.omens
    rng = random.Random(3)
    cast = cast_form(list(FIELDS), rng)
    assert [c["campo"] for c in cast] == list(FIELDS) and all(c["valor"] for c in cast)
    assert option_for("trama", "Los Enamorados", False, minor=True) == "Aventura"
    saved = draw_story({}, rng)
    assert len(saved) == 3 and len({v.removesuffix(", invertida") for v in saved.values()}) == 3
    again = draw_story(saved, rng, only="acto2")
    assert list(again) == ["carta_acto2"]
    assert act_card(saved, 4).startswith("Acto III") and act_card({}, 2) == ""
    print("ok", label(stored(saved)[0]["carta"], stored(saved)[0]["invertida"]))
