"""Ordenadores lentos: el mundo llega por partes (con su avance) y, si se agota el tiempo, un mensaje claro."""
import io
import json

from fabula.controllers.chat_controller import SLOW_WORLD
from fabula.controllers.model_controller import ModelController
from fabula.models.llm_client import OllamaClient
from fabula.models.settings import Settings
from tests.test_chat_controller import ARIA, make


def test_el_json_llega_por_partes_y_avisa_de_lo_que_va_escrito(monkeypatch):
    parts = ['{"nombre": ', '"Brumagris"', "}"]
    lines = b"".join(json.dumps({"message": {"content": p}}).encode() + b"\n" for p in parts)
    sent = {}

    def urlopen(req, timeout):
        sent["body"] = json.loads(req.data)
        return io.BytesIO(lines)

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    seen = []
    data = OllamaClient("http://x", "m").chat_json([], {}, on_progress=seen.append)
    assert data == {"nombre": "Brumagris"} and sent["body"]["stream"] is True
    assert seen == [11, 22, 23]  # caracteres acumulados


def test_si_la_ia_tarda_demasiado_el_mundo_explica_que_hacer(tmp_path):
    class SlowClient:
        model = "gemma4:12b"

        def chat_json(self, messages, schema, temperature=0, max_tokens=500, on_progress=None):
            on_progress(120)
            assert controller.world_status(cid) == 120  # mientras escribe, se puede consultar el avance
            raise TimeoutError("timed out")

    controller, _ = make(tmp_path, SlowClient())
    cid = controller.create().id
    controller.start_story(cid, ARIA | {"generos": ["Fantasía"]})
    assert controller.create_world(cid) == {"error": SLOW_WORLD}
    assert controller.world_status(cid) is None


def test_avisa_si_el_ordenador_no_tiene_tarjeta_grafica_suficiente(tmp_path):
    class Ollama:
        model = None

        def installed_models(self):
            return []

    status = lambda gpu: ModelController(Ollama(), Settings(tmp_path / "s.json"), gpu, ram_gb=8.0).status()
    assert status(None)["lento"] and status(4.0)["lento"] and not status(12.0)["lento"]
    assert status(None)["ram_gb"] == 8.0
