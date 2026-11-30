"""Sentimientos de cada personaje hacia el protagonista, del 0 al 10. Se guardan en su ficha:

    ## Contigo
    - afinidad: 4.5
    - confianza: 3
    - atracción: 0
    - obsesión: 0
    - miedo: 1          ← sentimiento propio de esta historia (lo propone el mundo)

Idea traída del motor LW: Python lleva los números y la IA solo dice si cada uno sube, baja o se queda igual.
Al narrador nunca le llegan números, sino palabras («recela de ti»), y lo oscuro llega como «lo que se le escapa»:
los personajes esconden lo que sienten (subtexto) y solo se les nota en detalles, más cuanto más intenso es.
"""
BASE = ["afinidad", "confianza", "atracción", "obsesión"]
HIDDEN = {"obsesión"}       # solo se ven en el panel con «Ver secretos»
STEP = 0.5                  # cuánto se mueve un sentimiento por turno: nadie pasa del odio al amor de golpe
LOW, HIGH = 0.0, 10.0

START = {"afinidad": 4.5, "confianza": 3.0, "atracción": 0.0, "obsesión": 0.0}
ROMANCE_START = {"afinidad": 4.5, "confianza": 2.5, "atracción": 4.0, "obsesión": 0.0}
CUSTOM_START = 1.0

# palabras para cada tramo: 0-1.9, 2-3.9, 4-5.9, 6-7.9, 8-10
WORDS = {
    "afinidad": ["te detesta", "no le caes bien", "indiferente", "le caes bien", "te aprecia de verdad"],
    "confianza": ["desconfía por completo", "recela de ti", "se fía lo justo", "confía en ti", "confiaría su vida en ti"],
    "atracción": ["ninguna", "cierta curiosidad", "le atraes", "le atraes mucho", "no puede dejar de pensar en ti"],
    "obsesión": ["ninguna", "una atención excesiva", "fijación clara", "obsesión", "obsesión peligrosa"],
}
GENERIC_WORDS = ["nada", "poco", "algo", "bastante", "muchísimo"]

# lo que el narrador deja que se note de un sentimiento oculto, según su tramo (el primero, nada)
LEAKS = {
    "obsesión": ["", "Lo disimula bien; como mucho, una atención excesiva a tus detalles.",
                 "Le cuesta disimular: celos que no puede justificar, aparece donde estás.",
                 "Apenas puede ocultarlo: vigila, controla, se adelanta a tus pasos.",
                 "Ya no puede ocultarlo del todo; si se siente amenazado, actúa."],
}
GENERIC_LEAKS = ["", "Lo oculta bien; apenas un detalle suelto.", "Se le nota en pequeños gestos si te fijas.",
                 "Le cuesta ocultarlo.", "Ya no puede ocultarlo."]


def band(value: float) -> int:
    return min(4, max(0, int(value // 2)))


def word(name: str, value: float) -> str:
    return WORDS.get(name, GENERIC_WORDS)[band(value)]


def apply(feelings: dict[str, float], signals: dict[str, str], steady: set[str] = frozenset()) -> dict[str, float]:
    """Mueve cada sentimiento STEP hacia arriba («+») o hacia abajo («-»); los de `steady` suben siempre
    (el obsesivo secreto: su obsesión crece trate como le trate el protagonista). Devuelve el resultado."""
    result = dict(feelings)
    for name, value in feelings.items():
        sign = "+" if name in steady else signals.get(name, "=")
        delta = STEP if sign == "+" else -STEP if sign == "-" else 0
        result[name] = min(HIGH, max(LOW, round(value + delta, 1)))
    return result


def narrator_line(feelings: dict[str, float], hidden: set[str]) -> str:
    """Lo que siente de verdad, en palabras, y lo que se le escapa de lo oculto. Sin números."""
    shown = [f"{name}: {word(name, value)}" for name, value in feelings.items()
             if name not in hidden and not (name == "atracción" and value < 2)]
    leaks = []
    for name in feelings:  # en el orden de la ficha (un set no tiene orden fijo)
        if name in hidden and band(feelings[name]) > 0:
            leak = LEAKS.get(name, GENERIC_LEAKS)[band(feelings[name])]
            leaks.append(f"{name} ({word(name, feelings[name])}): {leak}")
    parts = []
    if shown:
        parts.append("Siente por ti (que no se le note más de la cuenta): " + "; ".join(shown) + ".")
    if leaks:
        parts.append("Oculta: " + " ".join(leaks))
    if "atracción" not in hidden and band(feelings.get("atracción", 0)) >= 3:  # el subtexto no frena el romance para siempre
        parts.append("La atracción ya no la esconde del todo: se le escapa en lo que dice o hace.")
    return " ".join(parts)


def for_panel(feelings: dict[str, float], hidden: set[str], spoilers: bool) -> list[dict]:
    """Barras para el panel de fichas. Lo oculto solo con spoilers. La atracción, en todos: cualquiera es romanceable."""
    out = []
    for name, value in feelings.items():
        if name in hidden and not spoilers:
            continue
        out.append({"nombre": name, "valor": value, "palabra": word(name, value), "oculto": name in hidden})
    return out


if __name__ == "__main__":
    f = apply(START, {"afinidad": "+", "confianza": "-"}, steady={"obsesión"})
    assert f == {"afinidad": 5.0, "confianza": 2.5, "atracción": 0.0, "obsesión": 0.5}
    assert apply({"afinidad": 10.0}, {"afinidad": "+"}) == {"afinidad": 10.0}
    assert "recela de ti" in narrator_line({"confianza": 3, "obsesión": 5}, {"obsesión"})
    assert "Le cuesta disimular" in narrator_line({"obsesión": 5}, {"obsesión"})
    assert for_panel({"obsesión": 5}, {"obsesión"}, spoilers=False) == []
    assert "se le escapa" in narrator_line({"atracción": 6}, set()) and "se le escapa" not in narrator_line({"atracción": 5}, set())
    print("ok")
