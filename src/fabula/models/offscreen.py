"""El mundo se mueve aunque el protagonista no mire: los rostros avanzan sus planes fuera de escena, la amenaza al
acecho se acerca y el secreto deja pistas antes de desvelarse. Python lleva las cuentas; la IA lo cuenta.

- **Movimientos:** al empezar cada mini-misión, un rostro que no está en escena (el que más tiempo lleva sin moverse)
  da un paso en sus planes, en el sentido de una carta de Visión. El protagonista se entera por un rumor, una
  noticia o una señal. Se guarda en estado.json («movimientos»).
- **Reloj de la amenaza** (PLAN.md, apartado 7): 6 casillas. Avanza una al terminar cada mini-misión y otra con
  cada prueba fallida. Al narrador le llega en palabras («se acerca»), no en números, hasta que estalla en el giro.
- **Pistas del secreto:** el analista dice si un turno ha dejado ver una pista del secreto. Mientras haya menos de
  CLUES_NEEDED antes de la revelación, en los turnos de tensión el narrador siembra una.
"""
import random

from fabula.models.tarot import draw_vision, label, meaning

THREAT_SLOTS = 6
THREAT_WORDS = ["", "da sus primeras señales", "se nota cada vez más", "se acerca", "se acerca deprisa",
                "es inminente", "está a punto de estallar"]
CLUES_NEEDED = 2
KEPT_MOVES = 12


def threat_line(value: int) -> str:
    if value <= 0:
        return ""
    word = THREAT_WORDS[min(value, THREAT_SLOTS)]
    return (f"Lo que acecha {word}: que se note en el ambiente (rumores, señales, gente nerviosa) en esa medida, "
            "sin que estalle todavía.")


def oppose_line(threat: str) -> str:
    return (f"Suceso de este turno: alguien de parte de lo que amenaza ({threat.rstrip('.')}) se opone al "
            "protagonista en escena: le cierra el paso, le quita algo o se le adelanta.")


def pace(rhythm: str, mission: int) -> int:
    """Cuánto se acerca lo que acecha al pasar una misión, según su trama («amenaza» en plots.py): «rapida» (terror,
    thriller, supervivencia) el doble; «lenta» (romance, cozy) una misión sí y otra no; las demás, 1."""
    return 2 if rhythm == "rapida" else (mission + 1) % 2 if rhythm == "lenta" else 1


def advance(value: int, amount: int = 1) -> int:
    return min(THREAT_SLOTS, max(0, value + amount))


def pick_mover(faces: list[str], present: list[str], moves: list[dict], first: str = "") -> str:
    """El rostro que se mueve: uno que no está en escena, el que más tiempo lleva sin moverse (o que nunca se movió).
    `first`: el de la trama (su «mueve»: en la venganza, el culpable), que se mueve una vez sí y otra no."""
    absent = [f for f in faces if f not in present]
    if not absent:  # todos en escena (el golpe, 9 dic: el equipo iba junto y nadie se movía): el de la trama, a escondidas
        return first if first in faces else ""
    if first in absent and (not moves or moves[-1]["nombre"] != first):
        return first
    last = {m["nombre"]: i for i, m in enumerate(moves)}
    return min(absent, key=lambda f: last.get(f, -1))


def move(name: str, step: int, decks: dict, rng: random.Random, hidden: bool = False) -> dict:
    """`hidden`: el rostro está en escena con el protagonista y mueve ficha a sus espaldas."""
    return {"nombre": name, "paso": step} | ({"a_escondidas": True} if hidden else {}) | draw_vision(decks, rng)


def narrator_line(entry: dict, wants: str = "") -> str:
    aim = f" (quiere: {wants.rstrip('.')})" if wants else ""
    how = f" ({entry['como']})" if entry.get("como") else ""  # lo que suele hacer en esta trama (su «mueve»)
    way = "le sale bien: gana terreno" if not entry["invertida"] else "se le tuerce o deja un rastro que le delata"
    # solo a favor o en contra: el significado de la carta lo pone la del paso (una sola carta tiñe cada turno)
    if entry.get("a_escondidas"):
        return (f"Mientras tanto, a espaldas del protagonista (aunque esté cerca), {entry['nombre']}{aim} ha dado un paso "
                f"en sus planes{how}: {way}, y eso afecta a la misión del protagonista. Que el protagonista note solo "
                "una señal (un gesto, una ausencia breve, algo que no cuadra), sin que se cuente todo.")
    return (f"Mientras tanto, fuera de escena, {entry['nombre']}{aim} ha dado un paso en sus planes{how}: {way}, y eso afecta a la misión del protagonista (se la pone "
            f"más difícil, le abre una vía o le cambia el plan). Que el protagonista se entere este turno por un "
            "rumor, una noticia o una señal, sin que aparezca en persona ni se cuente todo.")


def reveal_line(entry: dict) -> str:
    # esta sí se saca en el momento: en tono de tirada (Miguel, 9 dic)
    card = entry["carta"] + (", invertida" if entry["invertida"] else "")
    return (f"**El mundo saca una carta por {entry['nombre']}** · *{card}* — "
            f"{meaning(entry['carta'], entry['invertida']).split(';')[0]} · Algo hace "
            + ("a tus espaldas" if entry.get("a_escondidas") else "lejos de ti") + ": lo notarás más adelante")


CLUE_LINE = ("Deja caer una pista pequeña del secreto (un detalle, una contradicción, algo fuera de sitio), "
             "ligada a la escena y sin revelarlo.")


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.offscreen
    from fabula.models.tarot import new_decks
    assert threat_line(0) == "" and "se acerca" in threat_line(3) and advance(5, 3) == THREAT_SLOTS
    moves = [{"nombre": "Brenn"}, {"nombre": "Ilse"}]
    assert pick_mover(["Brenn", "Ilse", "Odo"], [], moves) == "Odo"
    assert pick_mover(["Brenn", "Ilse"], [], moves) == "Brenn" and pick_mover(["Brenn"], ["Brenn"], moves) == ""
    rng = random.Random(1)
    m = move("Odo", 3, new_decks(rng), rng)
    assert "Odo (quiere: el trono)" in narrator_line(m, "el trono.") and "lejos de ti" in reveal_line(m)
    print("ok")
