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
NAMES = {key: value[0] for key, value in ELEMENTS.items()}  # para el formulario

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
TWISTS = tuple(k for k in ELEMENTS if k not in CHARACTER_ROLES)
NOT_IN_SURPRISE = ("fiesta",)  # salía demasiado (Miguel): en «sorpresa», nunca; se puede marcar con «elegir»


def cast_roles(keys: list[str]) -> dict[str, tuple[str, str]]:
    """Los elementos de personaje que han salido, cada uno en un rostro libre: {clave del rostro: (elemento, papel)}.
    Si dos quieren el mismo, el segundo va a su siguiente preferencia; si no cabe, queda solo como elemento de su paso."""
    cast = {}
    for key in keys:
        slot = next(((s, text) for s, text in CHARACTER_ROLES.get(key, []) if s not in cast), None)
        if slot:
            cast[slot[0]] = (key, slot[1])
    return cast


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
    keys = [n if n in ELEMENTS else by_name.get(n.strip().lower(), "") for n in names]
    return list(dict.fromkeys(k for k in keys if k))  # sin repetidos, en orden


def choose(setup: dict, rng: random.Random) -> list[str]:
    """Qué elementos salen en esta aventura: los de la tirada de la historia (con los marcados dentro), o en las
    partidas de antes, sorteados («sorpresa»), los marcados («elegir») o ninguno."""
    from fabula.models.omens import spread
    if cards := spread(setup):
        return list(dict.fromkeys(e["clave"] for e in from_spread(cards, marked(setup), setup.get("duracion", ""))))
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
    cast_keys = {element for element, _ in cast_roles(keys).values()}
    slot_of = {element: slot for slot, (element, _) in cast_roles(keys).items()}
    for key in keys:
        zone = zones[ELEMENTS[key][4]]
        if key in slot_of and faces:  # un elemento de personaje, en la mini-misión que protagoniza su rostro
            own = [s for s, face in faces.items() if face == slot_of[key] and s in slots]
            zone = [s for s in own if s in zone] or own or zone
        free = [s for s in zone if s not in used] or [s for s in slots if s not in used] or zone
        step = rng.choice(free)
        used.add(step)
        dealt.append({"clave": key, "paso": step} | draw_vision(decks, rng))
        if key in cast_keys:  # es uno de los rostros: en su paso llega su momento, no aparece de la nada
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
    """Los elementos que marcó el jugador, sin pasar del tope de su duración."""
    return keys_from(setup.get("elementos", []))[:MARKED_MAX.get(setup.get("duracion", ""), MARKED_MAX["media"])]


def from_card(card: str) -> str:
    """El elemento que trae una carta de la tirada."""
    if card in MAJOR_ELEMENTS:
        return MAJOR_ELEMENTS[card]
    figure, _, suit = card.partition(" de ")
    if figure in COURT_ELEMENTS:
        return COURT_ELEMENTS[figure]
    low, high = SUIT_ELEMENTS.get(suit, ("objeto", "dilema"))
    return low if figure in LOW else high


# Qué cartas de la tirada traen elemento (posición, desde 0), según la duración: las que abren los actos y, en la
# larga, dos más (Miguel, 7 dic: un elemento por carta eran 10 en la larga, sueltos y repetidos). Las demás cartas solo
# tiñen su misión
ELEMENT_CARDS = {"corta": (0, 2), "media": (0, 2, 4), "larga": (0, 3, 5, 7, 9)}


def element_cards(duration: str, count: int) -> list[int]:
    """Las posiciones de la tirada (desde 0) que traen elemento; sin duración conocida, todas."""
    return [i for i in ELEMENT_CARDS.get(duration, range(count)) if i < count]


def from_spread(cards: list[dict], marked: list[str] = (), duration: str = "") -> list[dict]:
    """Un elemento por cada carta de la tirada que lo trae (omens.spread, ELEMENT_CARDS), en orden: [{"clave", "n",
    "carta", "invertida"}]. Los que marcó el jugador ocupan un hueco cada uno (el que mejor le encaja según
    ELEMENTS[…][4]) y mantienen la carta de ese hueco, que decide si va a favor o en contra; se marcan con "elegido"."""
    chosen = set(element_cards(duration, len(cards)))
    out = [{"clave": from_card(c["carta"]), "n": c["n"], "carta": c["carta"], "invertida": c["invertida"]}
           for i, c in enumerate(cards) if i in chosen]
    count = len(out)
    third = max(1, count // 3)
    zones = {"pronto": range(0, third), "medio": range(third, max(third + 1, count - third)),
             "tarde": range(count - third, count), "cualquiera": range(count)}
    taken = set()
    for key in keys_from(list(marked))[:count]:
        if any(e["clave"] == key for e in out if not e.get("elegido")) and key not in taken:  # ya lo trae una carta
            spot = next(i for i, e in enumerate(out) if e["clave"] == key and i not in taken)
        else:
            free = [i for i in zones[ELEMENTS[key][4]] if i not in taken] or [i for i in range(count) if i not in taken]
            spot = free[0] if ELEMENTS[key][4] != "tarde" else free[-1]
        taken.add(spot)
        out[spot] = out[spot] | {"clave": key, "elegido": True}
    return out


def deal_spread(dealt: list[dict], kinds: list[str]) -> list[dict]:
    """Coloca los elementos de la tirada en las mini-misiones, en orden (la carta 1 en la primera…). Si hay más cartas
    que misiones, alguna comparte; si hay menos, se reparten a lo largo (la última carta, en la última). El primero de cada papel de personaje que
    tenga rostro (cast_roles) es ese rostro: en su paso llega su momento. Si un elemento se repite, el segundo
    «vuelve»: el mismo personaje o lo mismo de antes, con más fuerza (Miguel)."""
    missions = [i for i, kind in enumerate(kinds) if kind == "mision"] or \
        [i for i, kind in enumerate(kinds) if kind in SLOT_KINDS]
    if not missions or not dealt:
        return []
    cast = {element for element, _ in cast_roles([e["clave"] for e in dealt]).values()}
    out = []
    for i, e in enumerate(dealt):
        if len(dealt) < len(missions) and 0 < e.get("n", 0) <= len(missions):  # la misión de su carta
            step = missions[e["n"] - 1]
        else:
            step = missions[round(i * (len(missions) - 1) / (len(dealt) - 1)) if len(dealt) > 1 else 0]  # la última, al final
        item = {"clave": e["clave"], "paso": step, "carta": e["carta"], "invertida": e["invertida"], "n": e["n"]}
        if e.get("elegido"):
            item["elegido"] = True
        if e["clave"] in cast:
            item["rostro"] = True
            cast.discard(e["clave"])
        elif any(o["clave"] == e["clave"] for o in out):  # repetido (Miguel): vuelve el mismo, con más fuerza
            item["vuelve"] = True
        out.append(item)
    return out


def reveal_line(element: dict) -> str:
    """Lo que se ve en el chat al llegar a su paso: «**Elemento: Un mentor** · El Ermitaño — …»."""
    return f"**Elemento: {NAMES[element['clave']]}** · {label(element['carta'], element['invertida'])}"


# El arco de un rostro que es un elemento de personaje (Miguel, 7 dic): en vez del arco genérico (arcs.STAGES), el del
# elemento, por partes; al final, la carta del elemento (no otra) decide si cambia o se rompe
ELEMENT_ARCS = {
    "mentor": ("te enseña y te abre puertas; su ayuda parece no tener precio",
               "lo que calla o lo que pide a cambio empieza a pesar",
               "le llega su prueba: paga el precio de haberte ayudado"),
    "traicion": ("es de tu confianza y te ayuda de verdad, o eso parece",
                 "algo no encaja: un silencio, una cita a escondidas, una mentira pequeña",
                 "cambia de bando, o elige quedarse a tu lado contra lo que le convenía"),
    "rival": ("compite contigo por lo mismo, cada uno por su lado",
              "la rivalidad sube de tono: se adelanta, te pisa o te salva por orgullo",
              "llega el choque final entre los dos por lo que ambos queréis"),
    "aliado": ("no se fía de ti ni tú de él", "os une algo concreto: una deuda, un enemigo común, un favor",
               "su ayuda llega cuando más falta, o se cobra lo que le debes"),
    "pasado": ("trae algo de tu pasado que aún no se entiende del todo", "lo que sabe de ti sale a la luz o te aprieta",
               "o se arregla lo que quedó roto entre vosotros, o te lo echa en cara para siempre"),
    "protegido": ("depende de ti y te frena", "empieza a valerse por sí mismo, o el peligro va a por él",
                  "su destino se decide: le salvas o le pierdes"),
}
ARC_TURN = ("y sale bien: se abre, cumple o se redime", "y sale mal: se rompe, falla o se pierde")


def character_element(role: str, dealt: list[dict]) -> dict | None:
    """El elemento de personaje que es este rostro (por su papel, el de CHARACTER_ROLES), si salió en la tirada."""
    role = (role or "").lower()
    for e in dealt:
        if e.get("rostro") and any(role.startswith(text.lower()) for _, text in CHARACTER_ROLES.get(e["clave"], [])):
            return e
    return None


def arc_line(name: str, element: dict, stage: int) -> str:
    """El arco de un rostro que es un elemento: su tramo y, al final, hacia dónde le lleva la carta del elemento."""
    text = f"Arco de {name} ({NAMES[element['clave']].lower()}): {ELEMENT_ARCS[element['clave']][stage]}"
    return text + (f", {ARC_TURN[1 if element['invertida'] else 0]}" if stage == 2 else "") + "."


def story_line(elements: list[dict], step: int, climax: bool = False) -> str:
    """Para preparar cada gran momento: los elementos en juego y los que faltan, atados al objetivo final."""
    known = [e for e in elements if e["clave"] in ELEMENTS]
    if not known:
        return ""
    side = lambda e: "en contra" if e["invertida"] else "a favor"
    played = list(dict.fromkeys(f"{NAMES[e['clave']].lower()} ({side(e)})" for e in known if e["paso"] <= step))
    coming = list(dict.fromkeys(NAMES[e["clave"]].lower() for e in known if e["paso"] > step))
    text = "Elementos de la historia" + (f" en juego: {', '.join(played)}" if played else "") \
        + (f"; por llegar: {', '.join(coming)}" if coming else "") + "."
    return text + (" Este momento cierra los que sigan abiertos: lo que va a favor ayuda y lo que va en contra "
                   "estorba." if climax else " Ninguno queda suelto: cada uno acerca o complica el objetivo final y "
                   "se cierra antes del clímax.")


def narrator_lines(elements: list[dict], step: int, kind: str = "", last: bool = False) -> list[str]:
    """Para el narrador: los elementos que entran en este paso (con su carta) y, en una línea, los que ya entraron.
    `kind` «climax»: los que pesan en el desenlace; `last`: la última misión, donde se cierran los abiertos."""
    lines = []
    for e in elements:
        if e["paso"] == step and e["clave"] in ELEMENTS:
            name, what, upright, reversed_, _ = ELEMENTS[e["clave"]]
            # su carta solo decide a favor o en contra: el significado lo pone la del paso (una sola carta tiñe)
            if e.get("vuelve"):  # ya salió antes en la tirada: no es otro nuevo
                who = "el mismo personaje (nadie nuevo)" if e["clave"] in CHARACTERS else "lo mismo de antes"
                lines.append(f"Vuelve un elemento que ya entró en la historia: {name.lower()}. Es {who}, que regresa "
                             f"con más fuerza; {reversed_ if e['invertida'] else upright}. Ligado a lo que ya pasa.")
            elif e.get("rostro"):  # ya está en la historia: es uno de los rostros
                lines.append(f"Elemento de la historia que llega a su momento en este paso: {name.lower()} ({what}), "
                             f"que es uno de los rostros (el de ese papel); {reversed_ if e['invertida'] else upright}. "
                             "Que se note ahora, ligado a lo que ya pasa.")
            else:
                lines.append(f"Elemento de la historia que entra en este paso: {name.lower()} ({what}); "
                             f"{reversed_ if e['invertida'] else upright}. "
                             "Introdúcelo con naturalidad, ligado a lo que ya pasa (si ya estaba sembrado, que estalle).")
    past = list(dict.fromkeys(NAMES[e["clave"]].lower() for e in elements if e["paso"] < step and e["clave"] in ELEMENTS))
    if past and kind == "climax":
        side = lambda e: "en contra" if e["invertida"] else "a favor"
        weigh = list(dict.fromkeys(f"{NAMES[e['clave']].lower()} ({side(e)})" for e in elements
                                   if e["paso"] < step and e["clave"] in ELEMENTS))
        lines.append("En el clímax pesan los elementos de la historia: " + ", ".join(weigh) + ". Lo que va a favor "
                     "ayuda al protagonista y lo que va en contra le estorba; que ninguno quede sin cerrar.")
    elif past and last:
        lines.append("Antes del clímax, que se cierren los elementos que sigan abiertos (" + ", ".join(past)
                     + "), cada uno empujando hacia el objetivo final.")
    elif past:
        lines.append("Elementos que ya han entrado en la historia (que sigan pesando y acerquen o compliquen el "
                     "objetivo final): " + ", ".join(past) + ".")
    return lines


def panel(elements: list[dict], step: int, mode: str, spoilers: bool) -> list[dict]:
    """Para el panel: {"titulo", "carta"}. Los que aún no han llegado van boca abajo; con «sorpresa», ni el nombre."""
    rows = []
    for e in elements:
        if e["clave"] not in ELEMENTS:
            continue
        seen = e["paso"] <= step or spoilers
        known = seen or e.get("elegido") or mode == "elegir"  # de la tirada o sorteados: se descubren al llegar
        rows.append({"titulo": NAMES[e["clave"]] if known else "Elemento sorpresa",
                     "carta": label(e["carta"], e["invertida"]) if seen else ""})
    return rows
