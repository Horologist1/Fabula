"""Consecuencias: las marcas que dejan los fallos y los precios (PLAN.md, apartado 5). Python las lleva; la IA las cuenta.

Seis casillas, de menos a más grave: 1-2 leves, 3-4 moderadas, 5-6 graves. Cada consecuencia es física, mental o
social, según la aptitud con que se intentó la prueba. Las leves se curan a los cinco turnos o al cambiar de paso
de la aventura (lo que llegue antes), las
moderadas al acabarla y las graves nunca. Se guardan en estado.json como una lista de 6 casillas (None si está libre).
"""
SLOTS = 6
SEVERITIES = ["leve", "leve", "moderada", "moderada", "grave", "grave"]  # la gravedad de cada casilla
LIGHT_TURNS = 5  # turnos que dura, como mucho, una consecuencia leve (antes se cura si la aventura cambia de paso)
KIND = {"Bastos": "física", "Copas": "social", "Espadas": "mental", "Oros": "mental"}  # Vigor, Empatía, Ingenio, Saber


def severity(world_value: int, my_value: int, intensity: str = "media") -> str:
    """Cuánto has perdido: la carta del mundo menos la tuya. 1-3 (o si la tuya era más alta), leve; 4-6, moderada;
    7 o más, grave. La intensidad pesa (Miguel): intensa, cuesta más (3-5 moderada, 6 o más grave); suave, nunca
    grave (contratiempos que se arreglan)."""
    diff = world_value - my_value
    hard, mid = (6, 3) if intensity == "intensa" else (7, 4)
    gravity = "grave" if diff >= hard else "moderada" if diff >= mid else "leve"
    return "moderada" if intensity == "suave" and gravity == "grave" else gravity


def empty() -> list:
    return [None] * SLOTS


def add(slots: list, gravity: str, kind: str, can_die: bool, turn: int = 0) -> tuple[int | None, bool]:
    """Pone una consecuencia en la primera casilla libre de su gravedad o, si están ocupadas, de las siguientes.
    Devuelve (casilla, muerte). Si no queda ninguna libre desde su gravedad: con muerte, es el final (casilla None);
    sin muerte, sustituye a la más leve que haya (empeora), y la historia sigue.
    Llenar la sexta casilla con la muerte activada también es el final."""
    first = SEVERITIES.index(gravity)
    entry = {"gravedad": gravity, "tipo": kind, "texto": "", "turno": turn}
    free = next((i for i in range(first, SLOTS) if slots[i] is None), None)
    if free is None:
        if can_die:
            return None, True
        free = next(i for i in range(SLOTS) if slots[i] is not None)  # la más leve: se sustituye
    entry["gravedad"] = SEVERITIES[free]  # si ha subido de casilla, es tan grave (y dura tanto) como ella
    slots[free] = entry
    return free, can_die and free == SLOTS - 1


def heal(slots: list, gravity: str, before_turn: int | None = None) -> list[dict]:
    """Libera las casillas de esa gravedad (las leves, LIGHT_TURNS turnos después; las moderadas, al acabar la
    aventura). `before_turn`: solo las recibidas antes de ese turno. Devuelve las que se han curado."""
    healed = []
    for i, entry in enumerate(slots):
        if entry and SEVERITIES[i] == gravity and (before_turn is None or entry.get("turno", 0) < before_turn):
            healed.append(entry)
            slots[i] = None
    return healed


def label(entry: dict) -> str:
    """«costilla rota (física, moderada)»; si aún no tiene texto, «consecuencia física moderada»."""
    if entry.get("texto"):
        return f"{entry['texto']} ({entry['tipo']}, {entry['gravedad']})"
    return f"consecuencia {entry['tipo']} {entry['gravedad']}"


def active(slots: list | None) -> list[dict]:
    return [e for e in (slots or []) if e]


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.consequences
    assert severity(10, 9) == "leve" and severity(11, 2) == "grave" and severity(3, 9) == "leve"
    assert severity(9, 5) == "moderada" and severity(9, 2) == "grave"
    s = empty()
    assert add(s, "leve", "física", True) == (0, False) and add(s, "leve", "social", True) == (1, False)
    assert add(s, "leve", "mental", True) == (2, False)  # leves llenas: sube a moderada
    assert s[2]["gravedad"] == "moderada"  # ha subido de casilla: ahora es moderada
    assert add(s, "grave", "física", True) == (4, False) and add(s, "grave", "física", True) == (5, True)  # la sexta
    full = [{"gravedad": g, "tipo": "física", "texto": "x"} for g in SEVERITIES]
    assert add(list(full), "moderada", "social", True) == (None, True)  # sin hueco y con muerte: final
    survivor = list(full)
    assert add(survivor, "grave", "social", False) == (0, False) and survivor[0]["tipo"] == "social"  # sin muerte
    assert survivor[0]["gravedad"] == "leve"
    s[1]["turno"] = 7
    assert [e["tipo"] for e in heal(s, "leve", before_turn=7)] == ["física"] and s[1] is not None  # la de este turno, no
    assert [e["tipo"] for e in heal(s, "leve")] == ["social"] and s[1] is None and s[2] is not None
    assert severity(9, 3, "intensa") == "grave" and severity(5, 2, "intensa") == "moderada"
    assert severity(11, 2, "suave") == "moderada"
    assert label({"gravedad": "leve", "tipo": "física", "texto": "un tobillo torcido"}) == "un tobillo torcido (física, leve)"
    print("ok")
