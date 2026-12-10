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


# Gravedad de un fallo según la dificultad de la prueba y la intensidad (Miguel, 7 dic). Antes salía de la resta entre
# la carta del mundo y la tuya, pero casi todos los fallos son porque el mundo saca triunfo y la diferencia casi nunca
# es grande: el 95 % salían leves y la intensidad apenas cambiaba nada
SEVERITY = {
    "suave": {"fácil": "leve", "media": "leve", "difícil": "leve"},  # contratiempos que se arreglan
    "media": {"fácil": "leve", "media": "leve", "difícil": "moderada"},
    "intensa": {"fácil": "leve", "media": "moderada", "difícil": "grave"},
}


def severity(difficulty: str, intensity: str = "media") -> str:
    """Cuánto cuesta un fallo: «leve», «moderada» o «grave», según la dificultad de la prueba y la intensidad."""
    return SEVERITY.get(intensity, SEVERITY["media"]).get(difficulty, "leve")


# Las consecuencias sin nombre (Miguel, 10 dic, partida de Aline: «las sociales muchas veces no tienen nombre;
# avergonzado, rechazaste a alguien…»): qué puede ser cada tipo, para el narrador y el analista, y un nombre de reserva
# si el analista no ve ninguno
KIND_HINTS = {"social": "vergüenza, un desaire, alguien que se ofende, desconfía o se aleja, un rechazo",
              "física": "un golpe, una herida, agotamiento, algo que se rompe",
              "mental": "una duda, un miedo, un despiste, la cabeza embotada"}
FALLBACK = {"social": "metiste la pata", "física": "un golpe que aún duele", "mental": "la cabeza embotada"}


def name_for(text: str, kind: str) -> str:
    """El nombre que le pone el analista o, si no ve ninguno, el de reserva de su tipo."""
    return " ".join(str(text or "").split()).strip(" .«»\"") or FALLBACK.get(kind, "un mal momento")


LASTS = {"leve": "se cura en 5 turnos o al siguiente paso", "moderada": "hasta acabar la aventura",
         "grave": "para siempre"}  # lo que dura cada una, dicho al jugador


def lasts(entry: dict, turn: int) -> str:
    """Cuánto le queda, para la página: una leve recibida en el turno t se cura al narrar el turno t+LIGHT_TURNS-1
    (ver chat.analyze_last); `turn` es el último turno narrado."""
    if entry.get("gravedad") != "leve":
        return LASTS.get(entry.get("gravedad"), "")
    left = max(1, entry.get("turno", turn) + LIGHT_TURNS - 1 - turn)
    return f"{left} turno{'s' if left > 1 else ''} o al siguiente paso"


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
    assert severity("fácil") == "leve" and severity("difícil") == "moderada" and severity("difícil", "intensa") == "grave"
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
    assert severity("media", "intensa") == "moderada" and severity("difícil", "suave") == "leve"
    assert label({"gravedad": "leve", "tipo": "física", "texto": "un tobillo torcido"}) == "un tobillo torcido (física, leve)"
    print("ok")
