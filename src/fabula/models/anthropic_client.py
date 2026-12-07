"""Claude (Anthropic) como IA en internet, con la clave del jugador y el SDK oficial `anthropic`.

Tiene los mismos métodos que ApiClient (models, chat_json, stream_chat, last_usage), así que el resto de Fábula no
nota la diferencia. La clave se guarda solo en settings.json, en este ordenador, como las de los demás servicios.
"""
import json
import re
import threading
from collections.abc import Iterator

try:
    import anthropic
except ImportError:  # un .venv de antes de añadir Claude: el resto de Fábula sigue funcionando sin ella
    anthropic = None

from fabula.models.api_client import parse_json
from fabula.models.conversation import Message

ANTHROPIC_URL = "https://api.anthropic.com"
# Claude lee hasta 1M de tokens, pero cada turno se paga por lo que lee: con 65.536 el narrador ve muchos más turnos
# anteriores que con los 32.768 de las otras APIs sin que una partida larga salga cara
ANTHROPIC_CONTEXT_TOKENS = 65536
# los que se proponen en la casilla «Modelo» (el primero, por defecto): (id, para qué)
SUGGESTED = [
    ("claude-sonnet-5-5", "Claude Sonnet 5.5 · recomendado: buena calidad y precio"),
    ("claude-haiku-5-5", "Claude Haiku 5.5 · el más barato y rápido"),
    ("claude-opus-5-5", "Claude Opus 5.5 · el mejor, más caro"),
]
# modelos que aceptan «effort» (cuánto piensan antes de responder); los antiguos dan error si se les manda
EFFORT_MODELS = re.compile(r"claude-(opus|sonnet|haiku|fable|mythos)-(5|4-[6-9])")
# los que, si se niegan a seguir por seguridad (stop_reason «refusal»), pueden pasar la petición a otro modelo
FALLBACK_MODELS = re.compile(r"claude-(opus-5-5|sonnet-5-5|fable-5-[12])")
FALLBACK_BETA = "server-side-fallback-2026-07-01"
# lo que añade Fábula entre los mensajes (escena, pruebas, voz…) va al modelo como texto marcado del juego: así vale
# para cualquier modelo de Claude y nunca se confunde con lo que escribe el jugador
NOTE = "[Indicación del juego, no la escribe el jugador]\n"


class AnthropicClient:
    """Claude por la API de Mensajes de Anthropic. Lanza OSError si la API falla, como ApiClient."""

    def __init__(self, base_url: str, key: str, model: str | None, context_tokens: int = ANTHROPIC_CONTEXT_TOKENS,
                 sdk=None):
        self.base_url = base_url.rstrip("/")
        self.key = key
        self.model = model
        self.context_tokens = context_tokens  # no se envía: lo usa el controlador para recortar el historial
        if sdk is None and anthropic is None:
            raise OSError("Falta la librería de Claude: cierra Fábula y ejecuta  .venv\\Scripts\\pip install -e .")
        # en los tests se pasa uno falso; max_retries: el SDK reintenta solo los errores pasajeros
        self.sdk = sdk or anthropic.Anthropic(api_key=key, base_url=self.base_url, max_retries=2, timeout=180)
        self._usage = threading.local()  # cada hilo, lo suyo: la revisión y el analista van a la vez

    @property
    def last_usage(self) -> dict | None:
        return getattr(self._usage, "value", None)

    @last_usage.setter
    def last_usage(self, value: dict | None) -> None:
        self._usage.value = value

    def models(self) -> list[str]:
        """Los modelos de Claude con esta clave, los recomendados primero. Lanza OSError si la clave no vale."""
        try:
            ids = [m.id for m in self.sdk.models.list(limit=100)]
        except anthropic.APIError as e:
            raise OSError(_error(e)) from None
        first = [m for m, _ in SUGGESTED if m in ids]
        return first + sorted(i for i in ids if i not in first)

    def _params(self, messages: list[Message], effort: str, max_tokens: int, cache: bool) -> dict:
        system, turns = to_anthropic(messages)
        params = {"model": self.model, "max_tokens": max_tokens, "messages": turns}
        if system:
            blocks = [{"type": "text", "text": s} for s in system]
            if cache:  # el primer bloque (las reglas del narrador) no cambia en toda la partida: se cobra a una décima
                blocks[0]["cache_control"] = {"type": "ephemeral"}
            params["system"] = blocks
        if EFFORT_MODELS.search(self.model or ""):
            params["output_config"] = {"effort": effort}
        if FALLBACK_MODELS.search(self.model or ""):
            params |= {"betas": [FALLBACK_BETA], "fallbacks": "default"}
        return params

    def _save_usage(self, usage) -> None:
        if usage is None:
            return
        read = (getattr(usage, "cache_read_input_tokens", 0) or 0) + (getattr(usage, "cache_creation_input_tokens", 0) or 0)
        self.last_usage = {"contexto": (usage.input_tokens or 0) + read, "respuesta": usage.output_tokens}

    def chat_json(self, messages: list[Message], schema: dict, temperature: float = 0, max_tokens: int = 500,
                  on_progress=None):  # temperature: los modelos nuevos de Claude no la admiten; se ignora
        """Como ApiClient.chat_json: el esquema va en el mensaje de sistema y se comprueba al leer.
        Lanza OSError si la API falla y ValueError si la respuesta no es JSON."""
        rule = ("Responde solo con un objeto JSON válido, sin texto alrededor, que siga este esquema JSON:\n"
                + json.dumps(schema, ensure_ascii=False))
        messages = list(messages) + [Message("system", rule)]
        # margen: el tope incluye lo que el modelo piensa antes de responder
        params = self._params(messages, "low", max_tokens * 3 + 2000, cache=False)
        try:
            response = self.sdk.beta.messages.create(**params)
        except anthropic.APIError as e:
            raise OSError(_error(e)) from None
        self._save_usage(response.usage)
        if response.stop_reason == "refusal":
            raise ValueError("Claude no quiso responder a esto")
        if response.stop_reason == "max_tokens":
            raise ValueError("la respuesta se cortó a medias")
        return parse_json("".join(b.text for b in response.content if b.type == "text"))

    def stream_chat(self, messages: list[Message]) -> Iterator[str]:
        """La narración trozo a trozo. Lanza OSError si la API falla."""
        params = self._params(messages, "medium", 16000, cache=True)
        self.last_usage = None
        try:
            with self.sdk.beta.messages.stream(**params) as stream:
                yield from stream.text_stream
                final = stream.get_final_message()
        except anthropic.APIError as e:
            raise OSError(_error(e)) from None
        self._save_usage(final.usage)
        if final.stop_reason == "refusal":
            raise OSError("Claude se ha negado a seguir con este turno; prueba a reescribir tu acción")


def to_anthropic(messages: list[Message]) -> tuple[list[str], list[dict]]:
    """Los mensajes de Fábula en la forma de Claude: los de sistema del principio van aparte (system), los demás
    pasan al turno del jugador como indicación del juego; se juntan los seguidos del mismo papel, el primero es del
    jugador y el último no es del narrador (Claude no admite empezarle la respuesta)."""
    system, i = [], 0
    while i < len(messages) and messages[i].role == "system":
        system.append(messages[i].content)
        i += 1
    turns: list[dict] = []
    for m in messages[i:]:
        role = "assistant" if m.role == "assistant" else "user"
        text = NOTE + m.content if m.role == "system" else m.content
        if not text.strip():
            continue
        if turns and turns[-1]["role"] == role:
            turns[-1]["content"] += "\n\n" + text
        else:
            turns.append({"role": role, "content": text})
    if not turns or turns[0]["role"] != "user":
        turns.insert(0, {"role": "user", "content": NOTE + "Empieza."})
    if turns[-1]["role"] == "assistant":
        turns.append({"role": "user", "content": NOTE + "Sigue."})
    return system, turns


def _error(e: "anthropic.APIError") -> str:  # entre comillas: sin el paquete instalado, Fábula arranca igual
    """Un mensaje que se entienda, como api_client._api_error."""
    message = getattr(e, "message", "") or str(e)
    if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
        return f"La clave no es válida o no tiene permiso ({message})"
    if isinstance(e, anthropic.RateLimitError):
        return f"Has llegado al límite de uso de tu cuenta; espera un poco o cambia de modelo ({message})"
    if isinstance(e, anthropic.NotFoundError):
        return f"Ese modelo no existe o tu clave no lo puede usar ({message})"
    if isinstance(e, anthropic.APIConnectionError):
        return "No se pudo conectar con Anthropic; mira tu conexión a internet"
    if isinstance(e, anthropic.APIStatusError):
        if e.status_code == 400 and "credit" in message.lower():
            return f"Tu cuenta de Anthropic no tiene saldo: añádelo en console.anthropic.com ({message})"
        return f"Error {e.status_code} de la API: {message}"
    return message
