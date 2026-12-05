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
    "fiesta": ("Una fiesta o celebración", "un rato de respiro (un banquete, un baile, una feria) que se complica",
               "trae un vínculo nuevo o un rumor útil", "se convierte en trampa o en escándalo", "cualquiera"),
}
NAMES = {key: value[0] for key, value in ELEMENTS.items()}  # para el formulario
MODES = ("sorpresa", "elegir")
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
    """Qué elementos salen en esta aventura: sorteados («sorpresa»), los marcados («elegir») o ninguno."""
    mode = setup.get("elementos_modo", "")
    if mode == "sorpresa":
        count = SURPRISE_COUNT.get(setup.get("duracion", ""), SURPRISE_DEFAULT)
        return rng.sample(list(ELEMENTS), count)
    if mode == "elegir":
        return keys_from(setup.get("elementos", []))
    return []  # partidas de antes de los elementos


def deal(keys: list[str], kinds: list[str], decks: dict, rng: random.Random) -> list[dict]:
    """Reparte los elementos por los pasos de la aventura y les da su carta. `kinds`: el tipo de cada paso
    (world.adventure_kinds). Cada elemento va al tercio de la aventura que mejor le encaja, a un paso libre si queda;
    si hay más elementos que pasos, alguno comparte paso."""
    slots = [i for i, kind in enumerate(kinds) if kind in SLOT_KINDS]
    if not slots:
        return []
    third = max(1, len(slots) // 3)
    zones = {"pronto": slots[:third], "medio": slots[third:len(slots) - third] or slots,
             "tarde": slots[len(slots) - third:], "cualquiera": slots}
    used, dealt = set(), []
    for key in keys:
        zone = zones[ELEMENTS[key][4]]
        free = [s for s in zone if s not in used] or [s for s in slots if s not in used] or zone
        step = rng.choice(free)
        used.add(step)
        dealt.append({"clave": key, "paso": step} | draw_vision(decks, rng))
    return sorted(dealt, key=lambda e: e["paso"])


def reveal_line(element: dict) -> str:
    """Lo que se ve en el chat al llegar a su paso: «**Elemento: Un mentor** · El Ermitaño — …»."""
    return f"**Elemento: {NAMES[element['clave']]}** · {label(element['carta'], element['invertida'])}"


def narrator_lines(elements: list[dict], step: int) -> list[str]:
    """Para el narrador: los elementos que entran en este paso (con su carta) y, en una línea, los que ya entraron."""
    lines = []
    for e in elements:
        if e["paso"] == step and e["clave"] in ELEMENTS:
            name, what, upright, reversed_, _ = ELEMENTS[e["clave"]]
            # su carta solo decide a favor o en contra: el significado lo pone la del paso (una sola carta tiñe)
            lines.append(f"Elemento de la historia que entra en este paso: {name.lower()} ({what}); "
                         f"{reversed_ if e['invertida'] else upright}. "
                         "Introdúcelo con naturalidad, ligado a lo que ya pasa.")
    past = [NAMES[e["clave"]].lower() for e in elements if e["paso"] < step and e["clave"] in ELEMENTS]
    if past:
        lines.append("Elementos que ya han entrado en la historia (que sigan pesando cuando encaje): "
                     + ", ".join(past) + ".")
    return lines


def panel(elements: list[dict], step: int, mode: str, spoilers: bool) -> list[dict]:
    """Para el panel: {"titulo", "carta"}. Los que aún no han llegado van boca abajo; con «sorpresa», ni el nombre."""
    rows = []
    for e in elements:
        if e["clave"] not in ELEMENTS:
            continue
        seen = e["paso"] <= step or spoilers
        rows.append({"titulo": NAMES[e["clave"]] if seen or mode != "sorpresa" else "Elemento sorpresa",
                     "carta": label(e["carta"], e["invertida"]) if seen else ""})
    return rows
