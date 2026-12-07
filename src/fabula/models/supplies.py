"""Provisiones (Miguel, 7 dic: «¿algo que mejorar en la trama survival? … que sea simple»). La regla de la trama
Supervivencia decía «los recursos cuentan», pero nada los llevaba: dependía de que el narrador se acordara.

Ahora, solo cuando la trama principal es Supervivencia, un contador de 0 a 5 (state "provisiones"):
- empieza en START; baja uno cada vez que empieza una nueva parte de la misión (pasa el tiempo, se gasta);
- sube uno en el turno en que consigues comida, agua o algo para comer o beber (el analista, campo «consigues»);
- si toca bajar y ya está a 0, una consecuencia leve «Hambre y sed» (con mecánicas), hasta que lo repongas.
Al narrador solo le llega una palabra («vais justos»), y en tu ficha se ve como puntos.
"""
import re

START, TOP = 3, 5
WORDS = ["no os queda nada", "se acaba", "vais justos", "vais justos", "tenéis para unos días", "vais bien servidos"]
FOOD = re.compile(r"\b(agua|comida|víveres|viveres|provision\w*|racion\w*|conserva\w*|latas?|carne|pan|fruta\w*|"
                  r"pescado|caza|grano|harina|arroz|alubias|legumbres|cantimplora\w*|bidón|bidon|garrafa\w*|"
                  r"cecina|galletas|bayas|setas|huevos|leche|queso|semillas|medicinas?)\b", re.IGNORECASE)
HUNGER = "Hambre y sed"


def active(setup: dict) -> bool:
    """¿Esta partida lleva provisiones? Solo si la trama principal es Supervivencia (y no es el modo libre)."""
    return (setup.get("trama") or [""])[0] == "supervivencia" and setup.get("libre") != "sí"


def level(state: dict) -> int:
    return state.get("provisiones", START)


def found(items: list[str]) -> bool:
    """¿Algo de lo conseguido se come o se bebe?"""
    return any(FOOD.search(i) for i in items)


def gain(state: dict, items: list[str]) -> bool:
    """Suma una si has conseguido comida o agua este turno. Devuelve si ha subido."""
    if not found(items) or level(state) >= TOP:
        return False
    state["provisiones"] = level(state) + 1
    return True


def spend(state: dict) -> bool:
    """Gasta una al empezar una nueva parte de la misión. Devuelve True si ya no quedaba nada (toca pasar hambre)."""
    if level(state) <= 0:
        state["provisiones"] = 0
        return True
    state["provisiones"] = level(state) - 1
    return False


def narrator_line(state: dict) -> str:
    n = level(state)
    tail = " Que se note en lo que hacen y deciden." if n <= 2 else ""
    return f"Provisiones: {WORDS[n]}.{tail}"


def view(state: dict) -> str:
    """Para la ficha: «●●●○○ · vais justos»."""
    n = level(state)
    return "●" * n + "○" * (TOP - n) + f" · {WORDS[n]}"


# una decisión dura por misión (Miguel eligió «las tres»): va en la guía de cada misión de supervivencia (steps.py)
HARD_CHOICE = (" Una vez en esta parte, lo que encontráis no llega para todos: el protagonista decide quién se lo "
               "queda, y el grupo lo recordará.")
