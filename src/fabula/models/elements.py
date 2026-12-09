"""Los elementos de la historia: piezas sueltas (un mentor, una traición, una cuenta atrás…) que se reparten por los
pasos de la aventura, cada una con su carta de Visión. Así cada partida se siente distinta aunque la estructura sea la
misma.

- Al crear la partida se elige el modo: «sorpresa» (Fábula sortea unos pocos y no se ven hasta que llegan) o
  «elegir» (el jugador marca los que quiere; si no marca ninguno, no hay elementos).
- Python decide qué elementos salen, en qué paso entra cada uno y su carta; la IA solo los narra (PLAN.md, principio 1).
- La carta da el color: del derecho, el elemento va a favor; invertida, se tuerce. Además, sus palabras clave tiñen
  cómo es (un mentor con La Luna invertida no es igual que uno con el Sol).
- Se guardan en estado.json («elementos»: [{"clave", "carta", "invertida", "paso"}]). En cada aventura nueva se
  vuelven a repartir.
"""
import random
import re

from fabula.models.tarot import draw_vision, label

# clave → (nombre, qué es, del derecho, invertida, cuándo encaja mejor: pronto, medio, tarde o cualquiera)
ELEMENTS = {
    "mentor": ("Un mentor", "alguien que enseña o aconseja al protagonista",
               "su ayuda es sincera y valiosa", "esconde algo, o su consejo tiene un precio", "pronto"),
    "traicion": ("Una traición", "un aliado o alguien de confianza cambia de bando",
                 "duele, pero deja una pista o una salida", "llega en el peor momento y cuesta caro", "tarde"),
    "rival": ("Un rival", "alguien que quiere lo mismo que el protagonista",
              "una rivalidad noble, quizá con respeto", "una rivalidad sucia, sin escrúpulos", "pronto"),
    "pasado": ("Un secreto de tu pasado", "lo que le pesa al protagonista vuelve: una persona, un objeto o una noticia",
               "una ocasión de reparar algo", "lo empeora o lo saca a la luz", "medio"),
    "objeto": ("Un objeto misterioso", "algo que varios quieren y cuyo valor no está claro",
               "ayuda a quien lo entiende", "trae problemas a quien lo lleva", "cualquiera"),
    "profecia": ("Una profecía o presagio", "se anuncia algo que puede cumplirse de forma inesperada",
                 "promete esperanza", "anuncia una desgracia", "pronto"),
    "cuenta_atras": ("Una cuenta atrás", "algo tiene un plazo concreto y el tiempo se nota en cada escena",
                     "el plazo es justo, pero se puede lograr", "el plazo se acorta de golpe", "pronto"),
    "dilema": ("Un dilema", "el protagonista debe elegir entre dos cosas que le importan; no hay opción perfecta",
               "elija lo que elija, gana algo", "elija lo que elija, pierde algo", "tarde"),
    "perdida": ("Una pérdida", "algo o alguien querido se pierde (no tiene por qué ser una muerte)",
                "deja una lección o un recuerdo que fortalece", "deja una herida o ganas de revancha", "medio"),
    "aliado": ("Un aliado inesperado", "ayuda alguien de quien no se esperaba",
               "ayuda de corazón", "ayuda por su propio interés", "medio"),
    "persecucion": ("Una persecución o huida", "alguien persigue al protagonista o hay que escapar a toda prisa",
                    "se escapa con algo ganado", "se escapa, pero dejando algo atrás", "cualquiera"),
    "protegido": ("Alguien a quien proteger", "una persona frágil o perseguida que depende del protagonista",
                  "te da una razón para luchar y algo de ayuda", "te frena o te pone en peligro", "pronto"),
    "fiesta": ("Una fiesta o celebración", "un rato de respiro (un banquete, un baile, una feria) que se complica",
               "trae un vínculo nuevo o un rumor útil", "se convierte en trampa o en escándalo", "cualquiera"),
}
# El elemento propio (Miguel, 7 dic: «un hueco para escribir libremente»): lo escribe el jugador en el formulario
# (setup "elemento_propio") y ocupa un hueco de la tirada como uno marcado. Va el primero de los marcados; su texto
# viaja en el elemento repartido ("texto"). No sale nunca de una carta ni en las casillas
OWN = "propio"
OWN_MAX = 120
ELEMENTS[OWN] = ("Tu elemento", "lo que el jugador pidió que saliera sí o sí", "llega a su favor",
                 "llega torcido o le complica las cosas", "medio")
# Los elementos de la tirada (nueva estructura, Miguel, 9 dic): cada carta se convierte en una pieza concreta de esta
# historia, inventada por la IA al crear el mundo (world.generate, «elementos»). Se guardan como un dict ampliable:
# {"clave": STORY, "n", "posicion" (el hueco), "carta", "invertida", "tipo", "nombre", "que_es", "lado"} (+ "paso" al
# repartir). La lista fija de arriba queda solo para lo que marca el jugador
STORY = "carta"
ELEMENTS[STORY] = ("Un elemento de tu tirada", "una pieza de esta historia que sale de una carta", "va a tu favor",
                   "va en tu contra", "cualquiera")
TYPES = ("persona", "lugar", "objeto", "suceso", "dilema")
NAMES = {key: value[0] for key, value in ELEMENTS.items() if key not in (OWN, STORY)}  # para el formulario (las casillas)


def side(element: dict) -> str:
    """Cómo juega este elemento según la orientación de su carta: en los huecos de la tirada nueva, el matiz de su
    hueco (omens.SLOT_SIDES: «un enemigo duro, sin escrúpulos…»); si no, «a tu favor» o «en tu contra»."""
    from fabula.models.omens import slot_side
    against = element["invertida"] if "invertida" in element else element.get("lado") == "en contra"
    return slot_side(element.get("posicion", ""), bool(against)) or ("en tu contra" if against else "a tu favor")


def story_text(element: dict) -> str:
    """«el margrave Oslo (persona: cobra un peaje desesperado), en tu contra» para los prompts."""
    what = ": ".join(t for t in (element.get("tipo", ""), element.get("que_es", "")) if t)
    return f"{element.get('nombre', '')}" + (f" ({what})" if what else "") + f", {side(element)}"


def tell_key(element: dict) -> str:
    """La clave con la que se apunta en state "contado" que el elemento ya ha salido en el relato."""
    if element.get("clave") == STORY or element.get("nombre"):
        return f"elemento:carta{element.get('n', 0)}"
    return f"elemento:{element.get('paso', 0)}:{element.get('clave', '')}"


def own(setup: dict) -> str:
    """El elemento que escribió el jugador; "" si no escribió ninguno."""
    return " ".join(str(setup.get("elemento_propio") or "").split())[:OWN_MAX]


def name(element: dict) -> str:
    """El nombre de un elemento repartido: el que le dio la IA (tirada), el suyo, o lo que escribió el jugador."""
    if element.get("nombre"):
        return element["nombre"]
    if element.get("clave") == OWN:
        return element.get("texto") or ELEMENTS[OWN][0]
    return NAMES.get(element.get("clave", ""), "")

# Dos clases de elementos (idea de Miguel, para que pesen): los de PERSONAJE son uno de los tres rostros desde el
# principio (le dan su papel, ver cast_roles) y llegan a su momento en su paso; los de GIRO se siembran en el mundo
# desde el principio (seed_line) y estallan en su paso. Papel de cada uno según el hueco, por orden de preferencia
CHARACTER_ROLES = {
    "mentor": [("rostro_cambia", "te enseña y aconseja, aunque calla parte de lo que sabe"),
               ("rostro_acecho", "te enseña lo que sabe, pero espera algo a cambio de lo que se avecina")],
    "traicion": [("rostro_cambia", "parece tu mejor aliado, pero tiene un precio"),
                 ("rostro_acecho", "te ayuda mientras le conviene; lo que se avecina le conviene más")],
    "rival": [("rostro_acecho", "quiere lo mismo que tú y no piensa ceder"),
              ("rostro_aprovecha", "compite contigo por lo mismo y usa lo que pasa para ganarte")],
    "aliado": [("rostro_acecho", "nadie lo diría, pero acabará ayudándote por su propio interés"),
               ("rostro_cambia", "no se fía de ti, pero quiere lo mismo que tú")],
    "pasado": [("rostro_aprovecha", "conoce tu pasado y lo usa en tu contra"),
               ("rostro_acecho", "viene de tu pasado y lo que se avecina le dará su ocasión"),
               ("rostro_cambia", "viene de tu pasado y quiere arreglar algo contigo")],
    "protegido": [("rostro_cambia", "depende de ti y quiere hacer algo por cambiar las cosas"),
                  ("rostro_acecho", "depende de ti, y lo que se avecina va a por él")],
}
CHARACTERS = tuple(CHARACTER_ROLES)
TWISTS = tuple(k for k in ELEMENTS if k not in CHARACTER_ROLES and k not in (OWN, STORY))
NOT_IN_SURPRISE = ("fiesta",)  # salía demasiado (Miguel): en «sorpresa», nunca; se puede marcar con «elegir»


def cast_roles(keys: list[str]) -> dict[str, tuple[str, str]]:
    """Los elementos de personaje que han salido, cada uno en un rostro: {clave del rostro: (elementos, papel)}
    («mentor» o «aliado+pasado»). Si dos quieren el mismo, el segundo va a su siguiente preferencia; si no queda
    ninguno libre, se combina con el que ya está en su primera preferencia (como mucho dos por rostro: Miguel, «un
    mentor puede ser love interest y así»)."""
    cast = {}
    for key in dict.fromkeys(keys):
        prefs = CHARACTER_ROLES.get(key, [])
        slot = next(((s, text) for s, text in prefs if s not in cast), None)
        if slot:
            cast[slot[0]] = (key, slot[1])
        elif shared := next(((s, text) for s, text in prefs if "+" not in cast[s][0]), None):
            held, role = cast[shared[0]]
            cast[shared[0]] = (f"{held}+{key}", f"{role}; además, {shared[1]}")
    return cast


def cast_keys(keys: list[str]) -> dict[str, str]:
    """{elemento: clave del rostro que lo es} para los elementos de personaje que han caído en un rostro."""
    return {key: slot for slot, (held, _) in cast_roles(keys).items() for key in held.split("+")}


def seed_line(keys: list[str]) -> str:
    """Para el creador del mundo: los giros que tienen que estar sembrados desde el principio."""
    twists = [k for k in keys if k in TWISTS]
    if not twists:
        return ""
    return ("Elementos de la historia que estallarán más adelante: siembra cada uno desde ya en el mundo (en la "
            "situación, una amenaza, un lugar o lo que oculta un rostro), sin resolverlo ni anunciarlo: "
            + "; ".join(f"{ELEMENTS[k][0].lower()} ({ELEMENTS[k][1]})" for k in twists) + ".")
SURPRISE_COUNT = {"corta": 2}  # cuántos sortea «sorpresa» según la duración; el resto, 3
SURPRISE_DEFAULT = 3
# los pasos donde puede entrar un elemento: las mini-misiones y lo que mueve el mundo (no el prólogo ni el final)
SLOT_KINDS = ("mision", "suceso")


def keys_from(names: list[str]) -> list[str]:
    """Las claves de los elementos marcados, aceptando la clave o el nombre («Un mentor»); los desconocidos, fuera."""
    by_name = {name.lower(): key for key, name in NAMES.items()}
    keys = [n if n in NAMES else by_name.get(n.strip().lower(), "") for n in names]
    return list(dict.fromkeys(k for k in keys if k))  # sin repetidos, en orden


def choose(setup: dict, rng: random.Random) -> list[str]:
    """Qué elementos salen en esta aventura: los de la tirada de la historia (con los marcados dentro), o en las
    partidas de antes, sorteados («sorpresa»), los marcados («elegir») o ninguno."""
    from fabula.models.omens import spread
    if spread(setup):  # nueva estructura: los de las cartas los inventa la IA; aquí, solo los que marcó el jugador
        return list(dict.fromkeys(marked(setup)))
    mode = setup.get("elementos_modo", "")
    if mode == "sorpresa":
        count = SURPRISE_COUNT.get(setup.get("duracion", ""), SURPRISE_DEFAULT)
        return rng.sample([k for k in ELEMENTS if k not in NOT_IN_SURPRISE], count)
    if mode == "elegir":
        return keys_from(setup.get("elementos", []))
    return []  # partidas de antes de los elementos


def deal(keys: list[str], kinds: list[str], decks: dict, rng: random.Random,
         faces: dict[int, str] | None = None) -> list[dict]:
    """Reparte los elementos por los pasos de la aventura y les da su carta. `kinds`: el tipo de cada paso
    (steps.adventure_kinds). Cada elemento va al tercio de la aventura que mejor le encaja, a un paso libre si queda;
    si hay más elementos que pasos, alguno comparte paso."""
    slots = [i for i, kind in enumerate(kinds) if kind in SLOT_KINDS]
    if not slots:
        return []
    third = max(1, len(slots) // 3)
    zones = {"pronto": slots[:third], "medio": slots[third:len(slots) - third] or slots,
             "tarde": slots[len(slots) - third:], "cualquiera": slots}
    used, dealt = set(), []
    slot_of = cast_keys(keys)
    cast_keys_ = set(slot_of)
    for key in keys:
        zone = zones[ELEMENTS[key][4]]
        if key in slot_of and faces:  # un elemento de personaje, en la mini-misión que protagoniza su rostro
            own = [s for s, face in faces.items() if face == slot_of[key] and s in slots]
            zone = [s for s in own if s in zone] or own or zone
        free = [s for s in zone if s not in used] or [s for s in slots if s not in used] or zone
        step = rng.choice(free)
        used.add(step)
        dealt.append({"clave": key, "paso": step} | draw_vision(decks, rng))
        if key in cast_keys_:  # es uno de los rostros: en su paso llega su momento, no aparece de la nada
            dealt[-1]["rostro"] = True
    return sorted(dealt, key=lambda e: e["paso"])


# --- La tirada de la historia trae los elementos (Miguel): cada carta, el de su mini-misión ---
# arcano mayor → elemento; figuras por su rango; numeradas por su palo (del As al Cinco, el primero; del Seis al Diez,
# el segundo). «fiesta» no sale de ninguna carta (salía demasiado): solo si el jugador la marca
MAJOR_ELEMENTS = {
    "El Loco": "persecucion", "El Mago": "objeto", "La Sacerdotisa": "profecia", "La Emperatriz": "protegido",
    "El Emperador": "rival", "El Sumo Sacerdote": "mentor", "Los Enamorados": "dilema", "El Carro": "persecucion",
    "La Fuerza": "protegido", "El Ermitaño": "mentor", "La Rueda de la Fortuna": "cuenta_atras",
    "La Justicia": "dilema", "El Colgado": "perdida", "La Muerte": "perdida", "La Templanza": "aliado",
    "El Diablo": "traicion", "La Torre": "traicion", "La Estrella": "aliado", "La Luna": "profecia",
    "El Sol": "objeto", "El Juicio": "pasado", "El Mundo": "pasado",
}
COURT_ELEMENTS = {"Sota": "protegido", "Caballo": "rival", "Reina": "mentor", "Rey": "aliado"}
SUIT_ELEMENTS = {"Espadas": ("traicion", "dilema"), "Bastos": ("persecucion", "rival"),
                 "Copas": ("pasado", "perdida"), "Oros": ("objeto", "cuenta_atras")}
LOW = ("As", "Dos", "Tres", "Cuatro", "Cinco")


# cuántos puede marcar el jugador según la duración (Miguel); el resto lo traen las cartas
MARKED_MAX = {"corta": 1, "media": 2, "larga": 3}


def marked(setup: dict) -> list[str]:
    """Los elementos que marcó el jugador, sin pasar del tope de su duración. El que escribió él (OWN), el primero:
    también ocupa uno de esos huecos."""
    keys = ([OWN] if own(setup) else []) + keys_from(setup.get("elementos", []))
    return keys[:MARKED_MAX.get(setup.get("duracion", ""), MARKED_MAX["media"])]


def from_card(card: str) -> str:
    """El elemento que trae una carta de la tirada."""
    if card in MAJOR_ELEMENTS:
        return MAJOR_ELEMENTS[card]
    figure, _, suit = card.partition(" de ")
    if figure in COURT_ELEMENTS:
        return COURT_ELEMENTS[figure]
    low, high = SUIT_ELEMENTS.get(suit, ("objeto", "dilema"))
    return low if figure in LOW else high


def element_cards(duration: str, count: int) -> list[int]:
    """Las posiciones de la tirada (desde 0) que traen elemento: las que abren los actos (omens.ACT_CARDS), uno por
    acto (Miguel, 7 dic: un elemento por carta eran 10 en la larga, sueltos y repetidos); las demás cartas solo tiñen
    su misión. Sin duración conocida, todas."""
    from fabula.models.omens import ACT_CARDS
    return [i for i in ACT_CARDS.get(duration, range(count)) if i < count]


def _zones(count: int) -> dict:
    third = max(1, count // 3)
    return {"pronto": range(0, third), "medio": range(third, max(third + 1, count - third)),
            "tarde": range(count - third, count), "cualquiera": range(count)}


def marked_slots(count: int, picked: list[str], own_text: str = "", held: list[str] = ()) -> dict[int, str]:
    """En qué hueco de la tirada cae cada elemento que marcó el jugador: {índice desde 0: clave}. Cada uno va al que
    mejor le encaja según ELEMENTS[…][4] (o al que ya lo trae, en las partidas de antes: `held`, la clave de cada
    hueco). El propio (OWN) va el primero."""
    zones, taken, out = _zones(count), set(), {}
    picked = [k for k in picked if k != OWN or own_text]
    for key in list(dict.fromkeys([k for k in picked if k == OWN] + keys_from(picked)))[:count]:
        if key in held and any(h == key and i not in taken for i, h in enumerate(held)):  # ya lo trae una carta
            spot = next(i for i, h in enumerate(held) if h == key and i not in taken)
        else:
            free = [i for i in zones[ELEMENTS[key][4]] if i not in taken] or [i for i in range(count) if i not in taken]
            spot = free[0] if ELEMENTS[key][4] != "tarde" else free[-1]
        taken.add(spot)
        out[spot] = key
    return out


def spread_marks(setup: dict) -> dict[int, str]:
    """Los elementos marcados en la tirada de esta partida, por número de carta (desde 1): {n: clave}. Para decirle
    al creador del mundo qué tiene que ser ese hueco."""
    from fabula.models.omens import spread
    cards = spread(setup)
    return {cards[i]["n"]: key for i, key in marked_slots(len(cards), marked(setup), own(setup)).items()}


def from_spread(cards: list[dict], marked: list[str] = (), duration: str = "", own_text: str = "",
                made: list[dict] = ()) -> list[dict]:
    """Los elementos de la tirada (omens.spread), en orden: [{"clave", "n", "carta", "invertida", …}].
    Nueva estructura (`made`: world["elementos"], los que inventó la IA): uno por carta, con su tipo, nombre y qué es;
    si a alguna carta le falta, el de la lista fija que trae (from_card). Partidas de antes: solo las cartas que abren
    acto (element_cards), con el de la lista fija. Los que marcó el jugador ocupan un hueco cada uno (marked_slots),
    mantienen la carta de ese hueco (que decide si va a favor o en contra) y se marcan con "elegido"."""
    by_n = {e.get("n"): e for e in made or () if isinstance(e, dict) and e.get("nombre")}
    if by_n:
        out = []
        for c in cards:
            base = {"n": c["n"], "carta": c["carta"], "invertida": c["invertida"], "posicion": c.get("posicion", "")}
            e = by_n.get(c["n"])
            out.append(base | ({"clave": STORY} | {k: e[k] for k in ("tipo", "nombre", "que_es") if e.get(k)}
                               if e else {"clave": from_card(c["carta"])}))
    else:
        chosen = set(element_cards(duration, len(cards)))
        out = [{"clave": from_card(c["carta"]), "n": c["n"], "carta": c["carta"], "invertida": c["invertida"]}
               for i, c in enumerate(cards) if i in chosen]
    held = [] if by_n else [e["clave"] for e in out]
    for spot, key in marked_slots(len(out), list(marked), own_text, held).items():
        out[spot] = out[spot] | {"clave": key, "elegido": True} | ({"texto": own_text} if key == OWN else {})
    return out


def deal_spread(dealt: list[dict], kinds: list[str], faces: list[str] = ()) -> list[dict]:
    """Coloca los elementos de la tirada en las mini-misiones, en orden (la carta 1 en la primera…). Si hay más cartas
    que misiones, alguna comparte; si hay menos, se reparten a lo largo (la última carta, en la última). El primero de cada papel de personaje que
    tenga rostro (cast_roles) es ese rostro: en su paso llega su momento. Si un elemento se repite, el segundo
    «vuelve»: el mismo personaje o lo mismo de antes, con más fuerza (Miguel). Los de la tirada nueva (con nombre) son
    un rostro si se llaman como uno de `faces`, y «vuelven» si otra carta anterior ya los trajo (mismo nombre)."""
    missions = [i for i, kind in enumerate(kinds) if kind == "mision"] or \
        [i for i, kind in enumerate(kinds) if kind in SLOT_KINDS]
    if not missions or not dealt:
        return []
    cast = set(cast_keys([e["clave"] for e in dealt]))
    out = []
    for i, e in enumerate(dealt):
        if len(dealt) < len(missions) and 0 < e.get("n", 0) <= len(missions):  # la misión de su carta
            step = missions[e["n"] - 1]
        else:
            step = missions[round(i * (len(missions) - 1) / (len(dealt) - 1)) if len(dealt) > 1 else 0]  # la última, al final
        item = {"clave": e["clave"], "paso": step, "carta": e["carta"], "invertida": e["invertida"], "n": e["n"]}
        item |= {k: e[k] for k in ("posicion", "tipo", "nombre", "que_es") if e.get(k)}
        if e.get("nombre"):  # de la tirada nueva: rostro por su nombre, «vuelve» si ya salió
            if is_face(e["nombre"], faces, e.get("tipo", "")):
                item["rostro"] = True
            elif any(_same(o.get("nombre", ""), e["nombre"]) or (_proper(o.get("nombre", "")) & _proper(e["nombre"]))
                     for o in out):  # «el margrave Oslo» y luego «Oslo»: el mismo
                item["vuelve"] = True
            if e.get("elegido"):
                item["elegido"] = True
            if e.get("texto"):
                item["texto"] = e["texto"]
            out.append(item)
            continue
        if e.get("elegido"):
            item["elegido"] = True
        if e.get("texto"):
            item["texto"] = e["texto"]
        if e["clave"] in cast:
            item["rostro"] = True
            cast.discard(e["clave"])
        elif any(o["clave"] == e["clave"] for o in out):  # repetido (Miguel): vuelve el mismo, con más fuerza
            item["vuelve"] = True
        out.append(item)
    return out


def _same(a: str, b: str) -> bool:
    return bool(a) and a.strip().lower() == b.strip().lower()


_ARTICLES = {"el", "la", "los", "las", "un", "una", "unos", "unas", "del", "de", "y"}


def _proper(name_: str) -> set[str]:
    """Los nombres propios de un nombre: las palabras con mayúscula que no son artículos («el margrave Oslo» →
    {"oslo"}; «La Tejedora» → {"tejedora"}; «la llave de plata» → nada). Sin lo que va entre paréntesis."""
    text = re.sub(r"\(.*?\)", " ", name_).replace(",", " ").replace(":", " ")
    return {w.strip(".;«»\"'").lower() for w in text.split()
            if w[:1].isupper() and w.strip(".;«»\"'").lower() not in _ARTICLES}


def is_face(name_: str, faces: list[str], kind: str = "") -> bool:
    """¿Este elemento es uno de los rostros? Solo si es una persona (o no se sabe) y comparte un nombre propio con
    él, en los dos sentidos: «el margrave Oslo» y «Oslo» son el rostro «Oslo Vane», o al revés. Antes se miraba la
    primera palabra del rostro, y con un rostro llamado «La Tejedora», «la llave de plata» también lo era."""
    if kind and kind != "persona":
        return False
    mine = _proper(name_)
    return any(_same(re.sub(r"\(.*?\)", "", f), name_) or (mine & _proper(f)) for f in faces if f)


def reveal_line(element: dict) -> str:
    """Lo que se ve en el chat al llegar a su paso: «**Elemento: Un mentor** · El Ermitaño — …». Los de la tirada
    nueva, cuando el relato ya los ha sacado: «**Tu carta 2 (El antagonista) es el margrave Oslo** · …»."""
    if element.get("nombre"):
        return (f"**Tu carta {element.get('n', '')} ({element.get('posicion', '')}) es {element['nombre']}** · "
                f"{element.get('que_es', '')}{' · ' if element.get('que_es') else ''}{side(element)}")
    return f"**Elemento: {name(element)}** · {label(element['carta'], element['invertida'])}"


# Los elementos son recursos, no tramas (Miguel, 7 dic: «un mentor o un rival o un love interest no deberían ser una
# trama en sí, solo elementos que el jugador puede usar; la prioridad es el objetivo final»). El de personaje es uno de
# los rostros, y queda a mano: (lo que sabe el narrador, lo que ve el jugador en «Lo que tienes»)
USES = {
    "mentor": ("si el protagonista le pide consejo, le da una pista de la misión, o la respuesta si ya lo ha intentado",
               "Pídele consejo: te da una pista"),
    "aliado": ("si el protagonista le pide ayuda, le ayuda una vez de verdad, aunque sea por su propio interés",
               "Pídele ayuda: te echa una mano una vez"),
    "rival": ("va detrás de lo mismo que el protagonista: si se retrasa, se adelanta; se le puede ganar, engañar o "
              "convencer de pactar", "Va detrás de lo mismo que tú: gánale o pacta"),
    "protegido": ("depende del protagonista: protegerle le da fuerzas y, a veces, una ayuda pequeña",
                  "Depende de ti: protegerle te da fuerzas"),
    "pasado": ("sabe algo del pasado del protagonista: puede ser una llave o un arma en su contra",
               "Sabe algo de tu pasado: puede abrirte puertas o usarlo en tu contra"),
    "traicion": ("ayuda de verdad mientras le conviene; su ayuda tiene un precio",
                 "Te ayuda mientras le conviene: su ayuda tiene precio"),
}


def character_elements(role: str, dealt: list[dict]) -> list[dict]:
    """Los elementos de personaje que es este rostro (por su papel, el de CHARACTER_ROLES), si salieron en la tirada.
    Uno o dos: un mentor puede ser además el interés romántico, o un aliado venir de tu pasado (Miguel)."""
    role = (role or "").lower()
    return [e for e in dealt if e.get("rostro")
            and any(text.lower() in role for _, text in CHARACTER_ROLES.get(e["clave"], []))]


def use_line(name: str, dealt: list[dict], role: str, step: int) -> str:
    """Para el narrador, junto a la ficha de quien está en escena: cómo puede usarle el protagonista (desde el paso en
    que ha llegado su momento). "" si no es un elemento o aún no ha llegado."""
    uses = [USES[e["clave"]][0] for e in character_elements(role, dealt) if e["paso"] <= step and e["clave"] in USES]
    return f"Recurso del protagonista: {name} " + "; y ".join(uses) + "." if uses else ""


def resources(dealt: list[dict], step: int, faces: dict[str, str]) -> list[dict]:
    """«Lo que tienes» (panel): los rostros que son elemento y ya han llegado, con su uso. `faces`: {nombre: papel}."""
    rows = []
    for name, role in faces.items():
        for e in character_elements(role, dealt):
            if e["paso"] <= step and e["clave"] in USES:
                rows.append({"titulo": f"{name} · {NAMES[e['clave']]}", "uso": USES[e["clave"]][1],
                             "carta": label(e["carta"], e["invertida"])})
    return rows


def _story_line(e: dict) -> str:
    """La línea del narrador para un elemento de la tirada nueva (con nombre), en la misión en que debuta."""
    slot = (e.get("posicion") or "").lower()
    side_ = side(e)
    what = e.get("que_es", "")
    if e.get("clave") == OWN and e.get("texto"):
        what = f"{what}; el jugador lo pidió sí o sí: «{e['texto']}»" if what else f"el jugador lo pidió: «{e['texto']}»"
    if e.get("rostro"):
        return (f"En esta misión {e['nombre']}, uno de los rostros, toma su papel en la historia: {what} "
                f"({slot}, {side_}). Es algo que el protagonista puede usar o tiene que superar, no una historia aparte.")
    if e.get("vuelve"):
        return (f"Vuelve {e['nombre']} ({what}), que ya salió antes: ahora como {slot}, {side_}, con más fuerza. "
                "Dentro de esta misión, sin abrir otra historia.")
    return (f"Entra en esta misión {e['nombre']} ({e.get('tipo', 'elemento')}: {what}), {slot} de esta historia, "
            f"{side_}. Que cambie el camino hacia el objetivo de la misión (da ventaja, mete prisa o cierra una "
            "puerta), sin abrir una historia aparte.")


def pending(elements: list[dict], step: int, told: list[str] = ()) -> list[dict]:
    """Los elementos de la tirada de misiones anteriores que aún no han salido en el relato (state "contado"): el
    juego, no la IA, lleva la cuenta, y entran en la misión siguiente con prioridad. Los rostros ya están en escena."""
    return [e for e in elements if e.get("nombre") and e.get("paso", 0) < step and not e.get("rostro")
            and tell_key(e) not in told]


def narrator_lines(elements: list[dict], step: int, told: list[str] = ()) -> list[str]:
    """Para el narrador, solo en el paso al que llega cada elemento (uno por acto): qué entra y con qué carta. Después
    no se le recuerda cada turno: el de personaje queda como recurso en la ficha de su rostro (use_line) y el de giro
    ya ha cambiado el camino. Nada de tramas aparte: todo sirve al objetivo de la misión."""
    lines = [f"Aún no ha salido {e['nombre']} ({e.get('que_es', '')}), de una misión anterior: que entre ya, en esta, "
             "con prioridad." for e in pending(elements, step, told)[:1]]
    for e in elements:
        if e["paso"] == step and e.get("nombre"):
            lines.append(_story_line(e))
            continue
        if e["paso"] == step and e["clave"] in ELEMENTS:
            name, what, upright, reversed_, _ = ELEMENTS[e["clave"]]
            # su carta solo decide a favor o en contra: el significado lo pone la del paso (una sola carta tiñe)
            side = reversed_ if e["invertida"] else upright
            if e["clave"] == OWN:  # lo escribió el jugador: tal cual, como algo de esta misión
                lines.append(f"Entra en esta misión algo que el jugador pidió sí o sí: «{e.get('texto', '')}»; "
                             f"{side}. Que pese en el camino hacia el objetivo de la misión, sin abrir una historia "
                             "aparte.")
                continue
            if e.get("vuelve"):  # ya salió antes en la tirada: no es otro nuevo
                who = "el mismo personaje (nadie nuevo)" if e["clave"] in CHARACTERS else "lo mismo de antes"
                lines.append(f"Vuelve un elemento que ya entró en la historia: {name.lower()}. Es {who}, que regresa "
                             f"con más fuerza; {side}. Dentro de esta misión, sin abrir otra historia.")
            elif e.get("rostro"):  # ya está en la historia: es uno de los rostros
                use = USES.get(e["clave"], ("", ""))[0]
                lines.append(f"En esta misión se ve que uno de los rostros (el de ese papel) es {name.lower()} "
                             f"({what}); {side}." + (f" Desde ahora, {use}." if use else "")
                             + " Es algo que el protagonista puede usar, no una historia aparte.")
            else:
                lines.append(f"Entra en esta misión: {name.lower()} ({what}); {side}. Que cambie el camino hacia el "
                             "objetivo de la misión (da ventaja, mete prisa o cierra una puerta), sin abrir una "
                             "historia aparte (si ya estaba sembrado, que estalle).")
    return lines


def panel(elements: list[dict], step: int, mode: str, spoilers: bool, told: list[str] = ()) -> list[dict]:
    """Para el panel: {"titulo", "carta"}. Los que aún no han llegado van boca abajo; con «sorpresa», ni el nombre.
    Los de la tirada nueva se destapan cuando el relato ya los ha sacado (state "contado")."""
    rows = []
    for e in elements:
        if e["clave"] not in ELEMENTS:
            continue
        seen = (tell_key(e) in told or e.get("rostro") and e["paso"] <= step) if e.get("nombre") else e["paso"] <= step
        seen = seen or spoilers
        known = seen or e.get("elegido") or mode == "elegir"  # de la tirada o sorteados: se descubren al llegar
        rows.append({"titulo": name(e) if known else "Elemento sorpresa",
                     "carta": label(e["carta"], e["invertida"]) if seen else ""})
    return rows
