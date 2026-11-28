import json
import urllib.request
from collections.abc import Iterator
from dataclasses import asdict

from fabula.models.conversation import Message


class OllamaClient:
    """Habla con la API HTTP de Ollama. Solo usa la librería estándar (urllib)."""

    def __init__(self, base_url: str, model: str | None, context_tokens: int = 8192):
        self.base_url = base_url.rstrip("/")
        self.url = self.base_url + "/api/chat"
        self.model = model
        self.context_tokens = context_tokens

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

    def chat_json(self, messages: list[Message], schema: dict):
        """Respuesta completa (sin streaming) obligada a seguir el esquema JSON.
        Lanza OSError si Ollama falla y ValueError si la respuesta no es JSON."""
        body = json.dumps({
            "model": self.model,
            "messages": [asdict(m) for m in messages],
            "stream": False,
            "format": schema,  # Ollama obliga al modelo a responder con esta forma
            "options": {"num_ctx": self.context_tokens, "temperature": 0},  # sin creatividad: es para analizar
        }).encode()
        req = urllib.request.Request(self.url, body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=300) as resp:
            data = json.load(resp)
        if "error" in data:
            raise OSError(data["error"])
        return json.loads(data["message"]["content"])

    def stream_chat(self, messages: list[Message]) -> Iterator[str]:
        """Devuelve la respuesta trozo a trozo. Lanza OSError si Ollama no responde."""
        body = json.dumps({
            "model": self.model,
            "messages": [asdict(m) for m in messages],
            "stream": True,
            "options": {"num_ctx": self.context_tokens},  # tamaño de contexto fijo y conocido
        }).encode()
        req = urllib.request.Request(self.url, body, {"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as resp:
            for line in resp:  # Ollama manda un JSON por línea
                part = json.loads(line)
                if "error" in part:
                    raise OSError(part["error"])
                yield part.get("message", {}).get("content", "")
