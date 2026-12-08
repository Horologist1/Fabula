"""Capas opcionales del narrador que se pueden apagar para medir si ayudan (Miguel, 7 dic: «¿empezamos a simplificar?»).

FABULA_SIN=carta,elementos,mientras,pretendientes,raro las apaga (las tandas lo ponen con `python -m fabula.bench
--sin ...`). Sin la variable, todo como siempre."""
import os

LAYERS = {
    "carta": "la carta de cada paso tiñe el tono y lo que ocurre",
    "elementos": "los elementos de la tirada (mentor, rival, traición…) en el paso y en las fichas",
    "mientras": "«Mientras tanto»: un rostro mueve ficha fuera de escena al cambiar de misión",
    "pretendientes": "otros pretendientes que coquetean en escenas tranquilas",
    "raro": "«lo extraño» de la trama al final del acto I",
    # tanda del 8 dic: Gemma pensando sube de 8,1 a 8,9 (contradicciones, diálogos, ritmo); ~42 s por turno frente a ~30
    "piensa": "el narrador local piensa antes de escribir cada turno (más lento)",
}


def off() -> set[str]:
    return {x.strip() for x in os.environ.get("FABULA_SIN", "").split(",") if x.strip()}


def on(name: str) -> bool:
    return name not in off()


# Pruebas opcionales, apagadas salvo que se pidan: FABULA_CON=borrador (bench --con borrador)
EXTRAS = {
    "borrador": "segundo borrador de los diálogos: otra pasada que reescribe las réplicas que no se entienden",
}


def extra(name: str) -> bool:
    return name in {x.strip() for x in os.environ.get("FABULA_CON", "").split(",") if x.strip()}
