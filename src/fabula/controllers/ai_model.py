import re
from collections.abc import Iterator
from dataclasses import asdict

from fabula.models import anthropic_client
from fabula.models.api_client import API_CONTEXT_TOKENS, PROVIDERS, AIClient, ApiClient, infomaniak_url, make_client
from fabula.models.conversation import Message
from fabula.models.llm_client import OllamaClient
from fabula.models.model_catalog import DEFAULT_OPTIONS, ModelOption, find_option, recommended_option
from fabula.models.settings import Settings


# un nombre de modelo de Ollama («qwen3:8b», «usuario/modelo:etiqueta», «hf.co/usuario/repo:Q4_K_M»): solo se
# descarga uno que no es de la lista si el jugador lo escribe en «Otro modelo» y tiene esta forma
MODEL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*(/[A-Za-z0-9][A-Za-z0-9._-]*)*(:[A-Za-z0-9][A-Za-z0-9._-]*)?")
# los de Ollama que no sirven para narrar (solo convierten texto en vectores)
NOT_FOR_CHAT = ("embed", "bge-", "minilm")


# modelos que se proponen en la casilla «Modelo» de cada servicio, el primero por defecto: [{"id", "name"}]
SUGGESTED = {"anthropic": [{"id": i, "name": n} for i, n in anthropic_client.SUGGESTED]}

TEST_SCHEMA = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}


class AIModelController:
    """Elegir, descargar y recordar el modelo de IA: uno de Ollama en este ordenador o uno en internet (API)."""

    def __init__(self, client: OllamaClient, settings: Settings, gpu_memory_gb: float | None,
                 override: str | None = None, options: tuple[ModelOption, ...] = DEFAULT_OPTIONS,
                 ai: AIClient | None = None, make_api=make_client, find_infomaniak=infomaniak_url,
                 ram_gb: float | None = None):
        self.client = client      # Ollama
        self.settings = settings
        self.gpu_memory_gb = gpu_memory_gb
        self.ram_gb = ram_gb
        self.override = override  # FABULA_MODEL: fija el modelo y no se pregunta
        self.options = options    # Ligero y Potente (FABULA_MODEL_LIGERO / FABULA_MODEL_POTENTE)
        self.ai = ai              # lo que usan el narrador y el analista: Ollama o la API
        self.make_api = make_api  # en los tests se cambia por uno falso
        self.find_infomaniak = find_infomaniak  # la dirección de Infomaniak a partir de la clave (falsa en los tests)
        client.model = override or settings.get("model")
        api = settings.get("api")
        if ai and api and settings.get("usar_api") and not override:
            ai.remote = make_api(api["url"], api["key"], api["model"], API_CONTEXT_TOKENS)

    def status(self) -> dict:
        try:
            installed = set(self.client.installed_models())
        except OSError:
            installed = None
        api = self.settings.get("api") or {}
        using_api = bool(self.ai and self.ai.remote)
        return {
            "model": self.client.model,
            "ready": using_api or (installed is not None and self.client.model in installed),
            "usar_api": using_api,
            # la clave nunca vuelve a la página: solo el final, para reconocerla
            "api": {k: api.get(k) for k in ("provider", "url", "model")} | {"key_hint": "…" + api["key"][-4:]}
            if api.get("key") else None,
            "providers": [{"id": k, "name": n, "url": u, "keys": keys, "suggested": SUGGESTED.get(k, [])}
                          for k, (n, u, keys) in PROVIDERS.items()],
            "ollama": installed is not None,
            "fixed": self.override is not None,
            "gpu_memory_gb": round(self.gpu_memory_gb, 1) if self.gpu_memory_gb else None,
            "ram_gb": round(self.ram_gb, 1) if self.ram_gb else None,
            # sin tarjeta NVIDIA suficiente, el modelo va con el procesador: el mundo puede tardar muchos minutos
            "lento": not self.gpu_memory_gb or self.gpu_memory_gb < self.options[0].min_vram_gb,
            "recommended": recommended_option(self.gpu_memory_gb, self.options).id,
            "options": [asdict(o) | {"installed": installed is not None and o.id in installed}
                        for o in self.options],
            # los demás modelos que ya hay en Ollama: se pueden usar, pero no se han probado con Fábula
            "others": self.others(installed or ()),
        }

    def others(self, installed) -> list[str]:
        """Los modelos descargados en Ollama que no son de la lista, sin los que no sirven para chatear."""
        ours = {o.id for o in self.options}
        return sorted(m for m in installed if m not in ours and not any(w in m.lower() for w in NOT_FOR_CHAT))

    def choose(self, model_id: str, remove_previous: bool = False, custom: bool = False) -> Iterator[dict]:
        """Descarga el modelo si hace falta y lo deja como elegido. Va informando del progreso.

        Vale uno de la lista, uno que ya esté en Ollama o, con custom (el campo «Otro modelo»), cualquier nombre
        de Ollama bien escrito: así nadie más que el jugador puede pedir que se descargue algo fuera de la lista.

        Con remove_previous, borra el modelo anterior DESPUÉS de que el nuevo esté listo:
        si la descarga fallara, el usuario no se queda sin ninguno."""
        previous = self.client.model
        if self.override:
            yield {"error": "El modelo está fijado con la variable FABULA_MODEL."}
            return
        model_id = model_id.strip()
        try:
            installed = self.client.installed_models()
        except OSError as e:
            yield {"error": f"Ollama no responde: {e}"}
            return
        if find_option(model_id, self.options) is None and model_id not in installed:
            if not custom:  # fuera de la lista, solo lo que el jugador escribe en «Otro modelo»
                yield {"error": f"Modelo desconocido: {model_id}"}
                return
            if not MODEL_NAME.fullmatch(model_id):
                yield {"error": f"«{model_id}» no parece un nombre de modelo de Ollama (por ejemplo, qwen3:8b)."}
                return
            if ":" not in model_id:  # Ollama lo guarda como «qwen3:latest»: así se reconoce luego como descargado
                model_id += ":latest"
        try:
            if model_id not in installed:
                for status, percent in self.client.pull(model_id):
                    yield {"status": status, "percent": percent}
        except OSError as e:
            yield {"error": f"No se pudo descargar el modelo: {e}"}
            return
        self.client.model = model_id
        self.settings.set("model", model_id)
        if self.ai:  # elegir un modelo de este ordenador deja de usar la API (su clave se queda guardada)
            self.ai.remote = None
            self.settings.set("usar_api", False)
        # solo se borran modelos de nuestra lista: otros modelos de Ollama pueden usarse fuera de Fábula
        old = find_option(previous, self.options) if remove_previous and previous != model_id else None
        if old:
            yield {"status": f"Borrando {old.name} para liberar espacio…"}
            try:
                self.client.delete(previous)
            except OSError as e:
                yield {"status": f"No se pudo borrar {previous}: {e}"}  # no es grave: el nuevo ya funciona
        yield {"done": True, "model": model_id}

    def _api(self, provider: str, url: str, key: str, model: str | None = None) -> ApiClient:
        """El cliente para esa API. Sin clave, usa la guardada (si es la misma API). Lanza ValueError si falta algo."""
        if provider not in PROVIDERS:
            raise ValueError(f"Proveedor desconocido: {provider}")
        saved = self.settings.get("api") or {}
        if provider == "infomaniak":  # la dirección depende de la clave (lleva el número de producto)
            key = key.strip() or (saved.get("key", "") if saved.get("provider") == provider else "")
            if not key:
                raise ValueError("Escribe tu clave de la API.")
            same = saved.get("provider") == provider and saved.get("key") == key
            url = saved["url"] if same else self.find_infomaniak(key)  # OSError si la clave no vale
            return self.make_api(url, key, model, API_CONTEXT_TOKENS)
        url = PROVIDERS[provider][1] or url.strip()
        if not url.startswith(("https://", "http://")):
            raise ValueError("Escribe la dirección de la API (empieza por https://).")
        key = key.strip() or (saved.get("key", "") if saved.get("url") == url else "")
        if not key:
            raise ValueError("Escribe tu clave de la API.")
        return self.make_api(url, key, model, API_CONTEXT_TOKENS)

    def api_models(self, provider: str, url: str = "", key: str = "") -> dict:
        """Los modelos que ofrece la API con esa clave: {"models": [...]} o {"error": ...}."""
        try:
            return {"models": self._api(provider, url, key).models()}
        except (OSError, ValueError) as e:
            return {"error": f"No se pudo consultar la API: {e}"}

    def use_api(self, provider: str, url: str, key: str, model: str) -> dict:
        """Prueba la API con una pregunta mínima y, si responde, la deja elegida. {"done": True} o {"error": ...}."""
        if self.override or not self.ai:
            return {"error": "El modelo está fijado con la variable FABULA_MODEL."}
        try:
            api = self._api(provider, url, key, model.strip())
        except ValueError as e:
            return {"error": str(e)}
        except OSError as e:
            return {"error": f"No se pudo consultar la API: {e}"}
        if not api.model:
            return {"error": "Elige un modelo."}
        try:
            # margen amplio: los modelos que piensan (Gemini 2.5, algunos de OpenRouter) gastan parte pensando, y con
            # poco se cortaban a medias aunque la clave y el modelo estuvieran bien
            api.chat_json([Message("user", "Responde {\"ok\": true}")], TEST_SCHEMA, max_tokens=300)
        except (OSError, ValueError, KeyError, IndexError) as e:
            return {"error": f"La API no respondió bien: {e}"}
        self.settings.set("api", {"provider": provider, "url": api.base_url, "key": api.key, "model": api.model})
        self.settings.set("usar_api", True)
        self.ai.remote = api
        return {"done": True, "model": api.model}
