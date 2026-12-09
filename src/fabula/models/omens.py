"""Las tiradas del principio: la historia sale de las cartas, no de opciones predefinidas.

1. «Echar las cartas» (formulario): cada opción que el jugador no ha tocado (trama, ambientación, tono, fantasía) sale
   de una carta. La carta decide la opción por su arcano y su palo, y su sentido explica por qué salió.
2. La tirada de la historia (en el formulario): 3, 5 o 10 cartas según la duración, una por mini-misión. Cada carta se
   convierte en un elemento de la historia (elements.py) que debuta en su misión. Tres de ellas abren los actos y se
   vuelven a leer al empezar su acto (steps.prepare_event); la última da forma al objetivo final y vuelve en el clímax.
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


# --- 2. La tirada de la historia: una sola, al final del formulario, del tamaño de la aventura ---
# (Miguel) La duración elige la tirada, con la forma del tarot: corta, tres cartas en fila; media, la cruz (5); larga,
# la cruz celta (10). Nueva estructura (9 dic): cada carta se convierte en un elemento de esta historia (persona, lugar,
# objeto, suceso o dilema), inventado por la IA al crear el mundo: el hueco dice su papel, la carta cómo es, y la
# orientación si va a favor (del derecho) o en contra (invertida). La carta N debuta en la misión N; el esqueleto
# (spine.py) escribe una línea por misión con sus elementos. Tres de ellas abren los actos.
SPREADS = {  # (Miguel, 9 dic) la forma viene del tarot (fila, cruz y cruz celta), pero cada hueco se llama por la
    # pieza de historia que crea, no por su lectura de tarot: «el consejo» no le decía a la IA qué tenía que inventar
    "corta": [("El detonante", "lo que pone todo en marcha"), ("El obstáculo", "lo que se interpone ahora"),
              ("Lo que está en juego", "lo que se gana o se pierde al final")],
    "media": [("El aliado", "quién o qué te ayuda"), ("El antagonista", "quién o qué se opone"),
              ("La llave", "lo que hay que encontrar, aprender o convencer para avanzar"),
              ("El precio", "lo que cuesta llegar o lo que puede perderse por el camino"),
              ("El corazón", "el dilema o la verdad que se decide en el clímax")],
    "larga": [("El detonante", "lo que pone todo en marcha"), ("El antagonista", "quién o qué se cruza en tu camino"),
              ("El secreto", "lo oculto que lo explica todo"), ("La herida", "algo que acaba de pasar y aún pesa"),
              ("La promesa", "la recompensa que se ve a lo lejos"), ("La amenaza", "lo que se acerca, a menudo con plazo"),
              ("Tu carga", "lo que el protagonista arrastra"), ("Tu gente", "un aliado o una comunidad"),
              ("La tentación", "lo que deseas y te puede perder"), ("El desenlace", "cómo puede acabar")],
}
# qué tipo de elemento suele salir de cada hueco (elements.TYPES): una guía para la IA, no una regla
SLOT_TYPES = {
    "corta": ["suceso, persona u objeto", "persona, lugar o suceso", "objeto, persona o dilema"],
    "media": ["persona u objeto", "persona", "lugar, objeto o persona", "suceso u objeto", "dilema"],
    "larga": ["suceso o persona", "persona", "objeto, lugar o persona", "suceso", "objeto o lugar", "suceso",
              "dilema u objeto", "persona o lugar", "dilema", "dilema o suceso"],
}
# (auditoría, 9 dic) Del derecho o invertida no le da la vuelta al hueco: lo matiza. Antes, «El antagonista» del
# derecho se pedía «a favor del protagonista» (y con intensidad suave salen del derecho 3 de cada 4 cartas).
# hueco → (del derecho, invertida), en pocas palabras y sin persona: valen para el narrador y para la página
SLOT_SIDES = {
    "El detonante": ("abre una oportunidad", "llega como una desgracia que obliga a moverse"),
    "El obstáculo": ("tiene una grieta que se puede aprovechar", "es duro y solo cae pagando un precio"),
    "Lo que está en juego": ("se puede ganar algo valioso", "se puede perder algo querido"),
    "El aliado": ("ayuda de verdad", "ayuda, pero a medias, con un precio o por su propio interés"),
    "El antagonista": ("un rival con un punto débil, con quien se puede negociar",
                       "un enemigo duro, sin escrúpulos, que va un paso por delante"),
    "La llave": ("se encuentra si se busca bien", "está escondida, rota o en manos de quien no la quiere dar"),
    "El precio": ("asumible: se paga con algo que se puede recuperar", "alto: duele y no tiene vuelta atrás"),
    "El corazón": ("deja una salida que salva lo importante", "obliga a renunciar a algo querido"),
    "El secreto": ("descubrirlo da ventaja", "descubrirlo pone en peligro o salpica"),
    "La herida": ("deja una lección o fuerzas para seguir", "sigue abierta y estorba"),
    "La promesa": ("la recompensa es real y alcanzable", "la recompensa es engañosa o tiene trampa"),
    "La amenaza": ("llega con aviso y hay tiempo para prepararse", "llega antes de lo esperado, con un plazo que aprieta"),
    "Tu carga": ("se puede soltar o convertir en fuerza", "pesa cada vez más y complica las cosas"),
    "Tu gente": ("respalda", "necesita ayuda, frena o está dividida"),
    "La tentación": ("se puede resistir, y resistirla fortalece", "es casi irresistible y ceder tiene un coste"),
    "El desenlace": ("puede acabar bien si se paga lo justo", "puede acabar mal si no se elige con cuidado"),
}


def slot_side(slot: str, reversed_: bool) -> str:
    """Cómo matiza la orientación este hueco (SLOT_SIDES); "" si el hueco no es de la tirada nueva."""
    pair = SLOT_SIDES.get(slot)
    return pair[1 if reversed_ else 0] if pair else ""


SPREAD_NAMES = {"corta": "Tirada de tres cartas", "media": "Tirada de la cruz", "larga": "Cruz celta"}
SPREAD_DEFAULT = "media"  # partidas sin duración
MAX_CARDS = 10
CARD_KEY = "carta_{}"  # en historia.md: «Carta 1 de la tirada: La Luna, invertida»
# qué carta de la tirada abre cada acto (posición, desde 0)
# (forma 3, Miguel: un acto en la corta, dos en la media, tres en la larga; la carta de cada misión, en orden: la
# media abre su acto II en la 3.ª misión, la larga el II en la 4.ª y el III en la 9.ª). Solo estas traen elemento
ACT_CARDS = {"corta": (0,), "media": (0, 2), "larga": (0, 3, 8)}
STORY_CARDS = {
    "acto1": ("Acto I · Planteamiento", "el primer acto: el mundo de partida, la misión y el primer paso"),
    "acto2": ("Acto II · Nudo", "el segundo acto, que aún no ha llegado: no lo uses ahora, solo como rumbo lejano"),
    "acto3": ("Acto III · Desenlace", "el tercer acto, que aún no ha llegado: inspira solo el objetivo final"),
}
# qué acto empieza en cada parte de la aventura (las partes las separan el enlace, la revelación y la crisis)
PART_ACTS = {1: "acto1", 2: "acto2", 3: "acto2", 4: "acto3"}
SETUP_KEY = "carta_{}"  # partidas de antes: «Carta del acto I: La Luna, invertida» (carta_acto1…)


def positions(setup: dict) -> list[tuple[str, str]]:
    """Las posiciones de la tirada de esta partida, según su duración: [(nombre, qué significa)]."""
    return SPREADS.get(setup.get("duracion", ""), SPREADS[SPREAD_DEFAULT])


def _parse(text: str) -> dict:
    name = text.removesuffix(", invertida")
    return {"carta": name, "invertida": name != text}


def spread(setup: dict) -> list[dict]:
    """La tirada de la historia guardada: [{"n", "posicion", "sentido", "carta", "invertida"}], en orden."""
    out = []
    for i, (name, sense) in enumerate(positions(setup)):
        text = setup.get(CARD_KEY.format(i + 1), "")
        if text:
            out.append({"n": i + 1, "posicion": name, "sentido": sense} | _parse(text))
    return out


def stored(setup: dict) -> list[dict]:
    """Las cartas que abren los actos, como en una tirada: [{"posicion": "acto1", "carta", "invertida"}]. Salen de la
    tirada de la historia; en las partidas de antes, de carta_acto1…3."""
    cards = spread(setup)
    if cards:
        acts = ACT_CARDS.get(setup.get("duracion", ""), ACT_CARDS[SPREAD_DEFAULT])
        return [{"posicion": key, "carta": cards[i]["carta"], "invertida": cards[i]["invertida"]}
                for key, i in zip(STORY_CARDS, acts) if i < len(cards)]
    return [{"posicion": key} | _parse(setup[SETUP_KEY.format(key)])
            for key in STORY_CARDS if setup.get(SETUP_KEY.format(key))]


# cuántas cartas de la tirada salen invertidas (en contra) según la intensidad (Miguel, 7 dic): antes, la mitad siempre,
# y en una partida corta el único elemento iba en tu contra una de cada dos veces
REVERSED = {"suave": 0.25, "media": 0.4, "intensa": 0.5}


def draw_story(setup: dict, rng: random.Random, only: int = 0) -> dict:
    """Saca la tirada entera (o vuelve a sacar la carta `only`, desde 1) sin repetir cartas. Devuelve lo que hay que
    guardar en el setup: {"carta_1": "La Luna, invertida", …, y vacías las que sobran de una tirada más larga}."""
    from fabula.models.tarot import VISIONS
    count = len(positions(setup))
    current = {c["n"]: c["carta"] for c in spread(setup)}
    taken = {card for n, card in current.items() if n != only}
    result = {}
    for n in range(1, MAX_CARDS + 1):
        key = CARD_KEY.format(n)
        if n > count:
            result[key] = ""
        elif not only or n == only or n not in current:
            card = rng.choice([v for v in VISIONS if v not in taken])
            taken.add(card)
            result[key] = card + (", invertida" if rng.random() < REVERSED.get(setup.get("intensidad"), 0.4) else "")
    return result


def slots(setup: dict) -> list[dict]:
    """Los huecos de la tirada de esta duración, vacíos: [{"n", "titulo", "sentido", "acto"}]."""
    acts = dict(zip(ACT_CARDS.get(setup.get("duracion", ""), ACT_CARDS[SPREAD_DEFAULT]), STORY_CARDS))
    return [{"n": i + 1, "titulo": name, "sentido": sense, "acto": STORY_CARDS[acts[i]][0] if i in acts else ""}
            for i, (name, sense) in enumerate(positions(setup))]


def spread_view(setup: dict) -> list[dict]:
    """Para la página: [{"n", "titulo", "carta", "lectura", "sentido", "acto"}], con el sentido de cada carta."""
    acts = dict(zip(ACT_CARDS.get(setup.get("duracion", ""), ACT_CARDS[SPREAD_DEFAULT]), STORY_CARDS))
    return [{"n": c["n"], "posicion": f"t{c['n']}", "titulo": c["posicion"], "sentido": c["sentido"],
             "carta": c["carta"] + (", invertida" if c["invertida"] else ""),
             "acto": STORY_CARDS[acts[c["n"] - 1]][0] if c["n"] - 1 in acts else "",
             "lectura": meaning(c["carta"], c["invertida"])} for c in spread(setup)]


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


def story_hint(position: str, setup: dict | None = None) -> str:
    """Qué significa la posición, para el creador del mundo: el acto que abre y, con `setup`, de qué va su misión."""
    act = STORY_CARDS[position][1] if position in STORY_CARDS else ""
    card = next((c for c in world_spread(setup) if c["posicion"] == position), None) if setup else None
    mission = f"misión {card['n']}: {card['titulo'].lower()}, {card['sentido']}" if card else ""
    text = "; ".join(t for t in (mission, act) if t)
    return f" ({text})" if text else ""


def world_spread(setup: dict) -> list[dict]:
    """Toda la tirada de la historia para el creador del mundo (Miguel: una sola tirada, el mundo también sale de
    ella): [{"posicion", "n", "titulo", "sentido", "carta", "invertida"}]. Las que abren un acto se llaman como el
    acto (acto1…, así las ve el paso Mundo); las demás, t2, t3… Partidas de antes: solo las de los actos."""
    cards = spread(setup)
    if not cards:
        return stored(setup)
    acts = dict(zip(ACT_CARDS.get(setup.get("duracion", ""), ACT_CARDS[SPREAD_DEFAULT]), STORY_CARDS))
    return [{"posicion": acts.get(c["n"] - 1, f"t{c['n']}"), "n": c["n"], "titulo": c["posicion"],
             "sentido": c["sentido"], "carta": c["carta"], "invertida": c["invertida"]} for c in cards]


def slot_types(setup: dict) -> list[str]:
    """Qué tipo de elemento suele salir de cada hueco de esta tirada (SLOT_TYPES)."""
    return SLOT_TYPES.get(setup.get("duracion", ""), SLOT_TYPES[SPREAD_DEFAULT])


def final_card(setup: dict) -> dict | None:
    """La última carta de la tirada (Lo que está en juego, El corazón o El desenlace): da forma al objetivo final y
    vuelve en el clímax. None sin tirada."""
    cards = spread(setup)
    return cards[-1] if cards else None


def mission_lines(setup: dict, start: int, count: int, plan: list[str] = ()) -> list[str]:
    """Para pedir los lugares: de qué va cada mini-misión. Con los elementos de la tirada (world["elementos"]), el que
    debuta en ella; con el plan del esqueleto (spine.py), además su línea. Si no, el sentido de su hueco."""
    from fabula.models import elements
    cards = spread(setup)
    made = {e.get("n"): e for e in (setup.get("mundo") or {}).get("elementos", []) if isinstance(e, dict)}
    out = []
    for k, c in enumerate(cards[start:start + count]):
        e = made.get(c["n"])
        line = (f"{c['posicion'].lower()}: entra {elements.story_text(e)}" if e and e.get("nombre")
                else f"{c['posicion'].lower()} ({c['sentido']})")
        if start + k < len(plan) and plan[start + k]:
            line += f"; plan: {plan[start + k]}"
        out.append(line)
    return out


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.omens
    rng = random.Random(3)
    cast = cast_form(list(FIELDS), rng)
    assert [c["campo"] for c in cast] == list(FIELDS) and all(c["valor"] for c in cast)
    assert option_for("trama", "Los Enamorados", False, minor=True) == "Aventura"
    saved = draw_story({"duracion": "corta"}, rng) | {"duracion": "corta"}
    assert len(spread(saved)) == 3
    again = draw_story(saved, rng, only=2)
    assert [k for k, v in again.items() if v] == ["carta_2"]
    assert act_card(saved, 1).startswith("Acto I") and act_card({}, 2) == ""
    long = draw_story({"duracion": "larga"}, rng) | {"duracion": "larga"}
    assert len(spread(long)) == 10 and stored(long)[1]["carta"] == spread(long)[3]["carta"]
    assert final_card(long)["posicion"] == "El desenlace" and len(slot_types(long)) == 10
    print("ok", label(stored(saved)[0]["carta"], stored(saved)[0]["invertida"]))
