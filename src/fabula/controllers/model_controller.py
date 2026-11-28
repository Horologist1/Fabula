from collections.abc import Iterator
from dataclasses import asdict

from fabula.models.llm_client import OllamaClient
from fabula.models.model_catalog import DEFAULT_OPTIONS, ModelOption, find_option, recommended_option
from fabula.models.settings import Settings


class ModelController:
    """Elegir, descargar y recordar el modelo de IA."""

    def __init__(self, client: OllamaClient, settings: Settings, gpu_memory_gb: float | None,
                 override: str | None = None, options: tuple[ModelOption, ...] = DEFAULT_OPTIONS):
        self.client = client
        self.settings = settings
        self.gpu_memory_gb = gpu_memory_gb
        self.override = override  # FABULA_MODEL: fija el modelo y no se pregunta
        self.options = options    # Ligero y Potente (FABULA_MODEL_LIGERO / FABULA_MODEL_POTENTE)
        client.model = override or settings.get("model")

    def status(self) -> dict:
        try:
            installed = set(self.client.installed_models())
        except OSError:
            installed = None
        return {
            "model": self.client.model,
            "ready": installed is not None and self.client.model in installed,
            "ollama": installed is not None,
            "fixed": self.override is not None,
            "gpu_memory_gb": round(self.gpu_memory_gb, 1) if self.gpu_memory_gb else None,
            "recommended": recommended_option(self.gpu_memory_gb, self.options).id,
            "options": [asdict(o) | {"installed": installed is not None and o.id in installed}
                        for o in self.options],
        }

    def choose(self, model_id: str, remove_previous: bool = False) -> Iterator[dict]:
        """Descarga el modelo si hace falta y lo deja como elegido. Va informando del progreso.

        Con remove_previous, borra el modelo anterior DESPUÉS de que el nuevo esté listo:
        si la descarga fallara, el usuario no se queda sin ninguno."""
        previous = self.client.model
        if self.override:
            yield {"error": "El modelo está fijado con la variable FABULA_MODEL."}
            return
        if find_option(model_id, self.options) is None:  # solo modelos de la lista: nadie puede pedir descargar cualquier cosa
            yield {"error": f"Modelo desconocido: {model_id}"}
            return
        try:
            if model_id not in self.client.installed_models():
                for status, percent in self.client.pull(model_id):
                    yield {"status": status, "percent": percent}
        except OSError as e:
            yield {"error": f"No se pudo descargar el modelo: {e}"}
            return
        self.client.model = model_id
        self.settings.set("model", model_id)
        # solo se borran modelos de nuestra lista: otros modelos de Ollama pueden usarse fuera de Fábula
        old = find_option(previous, self.options) if remove_previous and previous != model_id else None
        if old:
            yield {"status": f"Borrando {old.name} para liberar espacio…"}
            try:
                self.client.delete(previous)
            except OSError as e:
                yield {"status": f"No se pudo borrar {previous}: {e}"}  # no es grave: el nuevo ya funciona
        yield {"done": True, "model": model_id}
