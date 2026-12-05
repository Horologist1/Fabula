"""Personajes con arco: lo que cambia en ellos a lo largo de la aventura, y lo que se pone a prueba del protagonista.

- **Lazos entre personajes:** el analista dice cómo se llevan dos personajes entre sí (no con el protagonista): «le
  debe dinero», «la protege», «no se soportan». Se guardan en la ficha de cada uno, en la sección «## Lazos»
  («- Mira: le debe dinero»), y al narrador le llegan los de quienes coinciden en escena.
- **Arco de los rostros:** cada parte de la aventura empuja su arco un paso: al principio persiguen lo que quieren;
  en medio, algo les hace dudar o les cuesta caro; en la última parte llegan a su punto de no retorno. Ahí una carta
  decide hacia dónde: del derecho, cambian (se abren, eligen otra cosa); invertida, se rompen (se endurecen, caen).
  Python lleva la cuenta (estado.json, «arcos»); la IA lo cuenta.
- **Tu pasado y tu deseo, a prueba:** una vez por parte, en una mini-misión, lo que le pesa al protagonista (en las
  partes impares) o lo que busca (en las pares) se le pone delante y le obliga a elegir.
"""
LINKS = "Lazos"
LINK_WORDS = 10
LINKS_KEEP = 6
TEST_TURN = 1  # el segundo turno de la mini-misión (el primero presenta el lugar; una misión dura al menos dos)

STAGES = ["persigue lo que quiere sin dudar; aún no se le ven las grietas",
          "algo le hace dudar o le cuesta caro: se le empieza a ver la grieta",
          "llega a su punto de no retorno"]
TURN = ("hacia el cambio: se abre, se redime o elige otra cosa que lo que quería",
        "hacia la ruptura: se endurece, cae o traiciona lo que era")


def stage(part: int, parts: int) -> int:
    """El tramo del arco según la parte de la aventura: la primera, 0; la última, 2; las de en medio, 1."""
    if part <= 1:
        return 0
    return 2 if part >= parts else 1


def arc_line(name: str, step: int, card: dict | None = None) -> str:
    text = f"Arco de {name}: {STAGES[step]}"
    if step == 2 and card:
        text += f", {TURN[1 if card['invertida'] else 0]}"
    return text + "."


def clean_link(text) -> str:
    words = " ".join(str(text).split()).strip(" «»\"'.").split()
    return " ".join(words[:LINK_WORDS])


def set_link(character, other: str, text: str) -> bool:
    """Apunta (o cambia) el lazo de `character` con `other`. Devuelve True si ha cambiado algo."""
    text = clean_link(text)
    if not text or not other or other == character.name:
        return False
    items = character._items(LINKS)
    new = f"{other}: {text}"
    if new in items:
        return False
    items = [i for i in items if i.partition(":")[0].strip().lower() != other.lower()] + [new]
    character._set_items(LINKS, items[-LINKS_KEEP:])
    return True


def links_between(characters: list) -> list[str]:
    """Los lazos entre los que están en escena: «Brenn → Mira: le debe dinero»."""
    names = {c.name.lower() for c in characters}
    out = []
    for c in characters:
        for item in c._items(LINKS):
            other, _, text = item.partition(":")
            if other.strip().lower() in names:
                out.append(f"{c.name} → {other.strip()}: {text.strip()}")
    return out


def test_line(kind: str, text: str) -> str:
    """La prueba de lo que le pesa («pesa») o de lo que busca («buscas») al protagonista."""
    what = f"lo que le pesa al protagonista ({text})" if kind == "pesa" else f"lo que busca el protagonista ({text})"
    return (f"Este turno se pone a prueba {what}: alguien o algo se lo pone delante (un recuerdo, una tentación, una "
            "persona del pasado, un atajo), ligado al tema de la escena, y le obliga a elegir. No decidas por él.")


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.arcs
    from fabula.models.characters import Character
    assert [stage(p, 4) for p in (1, 2, 3, 4)] == [0, 1, 1, 2] and stage(2, 2) == 2
    assert arc_line("Brenn", 2, {"invertida": True}).endswith("traiciona lo que era.")
    brenn, mira = Character("Brenn"), Character("Mira")
    assert set_link(brenn, "Mira", "le debe dinero.") and not set_link(brenn, "Mira", "le debe dinero")
    assert set_link(brenn, "Mira", "la protege") and brenn._items(LINKS) == ["Mira: la protege"]
    assert links_between([brenn, mira]) == ["Brenn → Mira: la protege"] and links_between([brenn]) == []
    assert "lo que le pesa" in test_line("pesa", "Delaté a mi hermano")
    print("ok")
