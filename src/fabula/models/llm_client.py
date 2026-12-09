import json
import threading
import urllib.request
from collections.abc import Iterator
from dataclasses import asdict

from fabula.models import layers
from fabula.models.conversation import Message


# cuánto sigue cargado el modelo sin usarse (Ollama, por defecto, 5 minutos): pensar una jugada puede llevar más, y
# volver a cargar el modelo grande tarda más de un minuto. Al cerrar Fábula se descarga (ver __main__)
KEEP_ALIVE = "30m"
# el narrador sin dar señales tanto tiempo es que Ollama se ha atascado: mejor avisar que dejar la partida colgada. Cuenta
# entre trozo y trozo (no el turno entero), y deja margen para cargar el modelo en un ordenador lento
STREAM_TIMEOUT = 300
# tope de seguridad de lo que escribe el narrador, pensamiento incluido (auditoría de velocidad, 9 dic): un turno largo
# con «piensa» ronda los 1.100 tokens; si el modelo entra en bucle, se corta aquí en vez de esperar al tiempo límite
NARRATOR_MAX_TOKENS = 3000


class OllamaClient:
    """Habla con la API HTTP de Ollama. Solo usa la librería estándar (urllib)."""

    def __init__(self, base_url: str, model: str | None, context_tokens: int = 8192):
        self.base_url = base_url.rstrip("/")
        self.url = self.base_url + "/api/chat"
        self.model = model
        self.context_tokens = context_tokens
        self._usage = threading.local()  # cada hilo, lo suyo: la revisión y el analista van a la vez (chat.analyze_last)

    @property
    def last_usage(self) -> dict | None:
        """Lo que gastó la última llamada de este hilo (usage.py)."""
        return getattr(self._usage, "value", None)

    @last_usage.setter
    def last_usage(self, value: dict | None) -> None:
        self._usage.value = value

    def installed_models(self) -> list[str]:
        """Modelos descargados en Ollama. Lanza OSError si Ollama no está encendido."""
        with urllib.request.urlopen(self.base_url + "/api/tags", timeout=5) as resp:
            return [m["name"] for m in json.load(resp)["models"]]

    def pull(self, model: str) -> Iterator[tuple[str, int | None]]:
        """Descarga un modelo. Devuelve (estado, porcentaje) según avanza. Lanza OSError si falla."""
        body = json.dumps({"model": model}).encode()
        req = urllib.request.Request(self.base_url + "/api/pull", body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as resp:
            for line in resp:
                part = json.loads(line)
                if "error" in part:
                    raise OSError(part["error"])
                done, total = part.get("completed"), part.get("total")
                yield part.get("status", ""), (done * 100 // total if done and total else None)

    def delete(self, model: str) -> None:
        """Borra un modelo descargado para liberar disco. Lanza OSError si falla."""
        body = json.dumps({"model": model}).encode()
        req = urllib.request.Request(self.base_url + "/api/delete", body, {"Content-Type": "application/json"},
                                     method="DELETE")
        urllib.request.urlopen(req, timeout=30).close()

    def unload(self) -> None:
        """Saca el modelo de la tarjeta gráfica (para dejar sitio a otro, p. ej. el de imágenes). Lanza OSError si
        Ollama no responde. La siguiente petición lo vuelve a cargar sola."""
        body = json.dumps({"model": self.model, "keep_alive": 0}).encode()
        req = urllib.request.Request(self.base_url + "/api/generate", body, {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=60).close()

    def load(self) -> None:
        """Vuelve a cargar el modelo en la tarjeta sin pedirle nada (tras pintar retratos): así la siguiente jugada no
        espera a la carga. Lanza OSError si Ollama no responde."""
        # con el mismo tamaño de contexto que las llamadas de la partida: con otro, Ollama volvería a cargarlo
        body = json.dumps({"model": self.model, "keep_alive": KEEP_ALIVE,
                           "options": {"num_ctx": self.context_tokens}}).encode()
        req = urllib.request.Request(self.base_url + "/api/generate", body, {"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=300).close()

    def chat_json(self, messages: list[Message], schema: dict, temperature: float = 0, max_tokens: int = 500,
                  on_progress=None):
        """Respuesta completa (sin streaming) obligada a seguir el esquema JSON.
        temperature 0 = siempre la misma respuesta (para analizar); más alta = más creativa (para inventar).
        max_tokens: tope de longitud. A veces el modelo entra en bucle (espacios o elementos sin fin) y sin tope
        no terminaría nunca; si se corta a medias, el JSON no es válido y se avisa con ValueError.
        on_progress(caracteres): si se da, la respuesta llega por partes y se avisa de lo que va escrito. Así se
        puede enseñar el avance, y el tiempo de espera cuenta entre trozo y trozo, no para la respuesta entera
        (en un ordenador lento, el mundo tarda más de 5 minutos).
        Lanza OSError si Ollama falla y ValueError si la respuesta no es JSON."""
        body = json.dumps({
            "model": self.model,
            "messages": [asdict(m) for m in messages],
            "stream": on_progress is not None,
            "format": schema,  # Ollama obliga al modelo a responder con esta forma
            "think": False,  # modelos que "piensan" (Gemma 4): sin esto gastan el tope pensando y el JSON llega vacío
            "keep_alive": KEEP_ALIVE,
            "options": {"num_ctx": self.context_tokens, "temperature": temperature, "num_predict": max_tokens},
        }).encode()
        req = urllib.request.Request(self.url, body, {"Content-Type": "application/json"})
        self.last_usage = None
        with urllib.request.urlopen(req, timeout=300) as resp:
            if on_progress is None:
                data = json.load(resp)
                if "error" in data:
                    raise OSError(data["error"])
                self.last_usage = _usage(data)
                return json.loads(data["message"]["content"])
            text = []
            for line in resp:
                if not line.strip():
                    continue
                part = json.loads(line)
                if "error" in part:
                    raise OSError(part["error"])
                text.append(part.get("message", {}).get("content", ""))
                if part.get("done"):
                    self.last_usage = _usage(part)
                on_progress(sum(map(len, text)))
        return json.loads("".join(text))

    def stream_chat(self, messages: list[Message]) -> Iterator[str]:
        """Devuelve la respuesta trozo a trozo. Lanza OSError si Ollama no responde."""
        body = json.dumps({
            "model": self.model,
            "messages": [asdict(m) for m in messages],
            "stream": True,
            # el razonamiento no se enseña; el narrador piensa antes de escribir (salvo FABULA_SIN=piensa)
            "think": layers.on("piensa"),
            "keep_alive": KEEP_ALIVE,
            # tamaño de contexto fijo y conocido, y un tope por si el modelo entra en bucle
            "options": {"num_ctx": self.context_tokens, "num_predict": NARRATOR_MAX_TOKENS},
        }).encode()
        req = urllib.request.Request(self.url, body, {"Content-Type": "application/json"})
        self.last_usage = None
        thinking = 0  # trozos de pensamiento (uno por token): para saber cuánto del turno se va en pensar
        with urllib.request.urlopen(req, timeout=STREAM_TIMEOUT) as resp:
            for line in resp:  # Ollama manda un JSON por línea
                part = json.loads(line)
                if "error" in part:
                    raise OSError(part["error"])
                if part.get("message", {}).get("thinking"):
                    thinking += 1
                if part.get("done"):  # el último trozo trae cuántos tokens se usaron de verdad
                    self.last_usage = _usage(part) | ({"pensamiento": thinking} if thinking else {})
                yield part.get("message", {}).get("content", "")


def _usage(part: dict) -> dict:
    """Lo que trae el último trozo de Ollama: los tokens de verdad que ha leído y escrito y, en segundos, cuánto ha
    tardado en cargar el modelo, en leer el prompt y en escribir (auditoría de velocidad, 9 dic: para saber qué pesa).
    Con la caché de Ollama, «contexto» cuenta solo lo que ha tenido que leer de nuevo."""
    def seconds(key):
        value = part.get(key)
        return round(value / 1e9, 2) if isinstance(value, (int, float)) else None
    return {"contexto": part.get("prompt_eval_count"), "respuesta": part.get("eval_count"),
            "carga": seconds("load_duration"), "lectura": seconds("prompt_eval_duration"),
            "escritura": seconds("eval_duration")}
