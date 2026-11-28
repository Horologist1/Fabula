"""Los modelos de IA que se ofrecen al usuario: uno ligero y uno potente.

Se cambian editando DEFAULT_OPTIONS o, sin recompilar, con FABULA_MODEL_LIGERO / FABULA_MODEL_POTENTE.
Para narrar interesan modelos generales de chat, no los *-coder (escriben con poca gracia).
"""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class ModelOption:
    id: str                 # nombre exacto en Ollama
    name: str
    size_gb: float | None   # lo que ocupa la descarga (None si no se sabe)
    min_vram_gb: int        # memoria de tarjeta gráfica a partir de la que se recomienda
    description: str


DEFAULT_OPTIONS = (
    # Gemma 4 (Google): multilingüe, buen español y sigue bien instrucciones y JSON (narrador, analista y mundo)
    ModelOption("gemma4:e4b", "Ligero", 6.6, 6,
                "Rápido. Para ordenadores con poca tarjeta gráfica; narra algo más simple."),
    ModelOption("gemma4:12b", "Potente", 7.7, 10,
                "Narra con más estilo y recuerda mejor a los personajes. Recomendado con 10 GB de tarjeta o más."),
)


def build_options(light: str | None = None, powerful: str | None = None) -> tuple[ModelOption, ...]:
    """Las opciones por defecto, sustituyendo el modelo ligero y/o el potente si se indican.
    De un modelo puesto a mano no se conoce el tamaño, así que no se muestra."""
    options = []
    for option, custom in zip(DEFAULT_OPTIONS, (light, powerful)):
        options.append(replace(option, id=custom, size_gb=None) if custom and custom != option.id else option)
    return tuple(options)


def find_option(model_id: str, options=DEFAULT_OPTIONS) -> ModelOption | None:
    return next((o for o in options if o.id == model_id), None)


def recommended_option(vram_gb: float | None, options=DEFAULT_OPTIONS) -> ModelOption:
    """El modelo más grande que cabe en la tarjeta gráfica; el ligero si no se sabe."""
    fitting = [o for o in options if vram_gb is not None and vram_gb >= o.min_vram_gb]
    return fitting[-1] if fitting else options[0]
