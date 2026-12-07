"""Claude como IA en internet, sin salir a internet: el SDK se cambia por uno falso."""
from types import SimpleNamespace as NS

import pytest

from fabula.controllers.ai_model import AIModelController
from fabula.models.anthropic_client import NOTE, AnthropicClient, to_anthropic
from fabula.models.api_client import AIClient, ApiClient, make_client
from fabula.models.conversation import Message
from fabula.models.settings import Settings
from test_ai_model import FakeOllama

USAGE = NS(input_tokens=100, output_tokens=20, cache_read_input_tokens=50, cache_creation_input_tokens=0)


class FakeStream:
    def __init__(self, parts, stop="end_turn"):
        self.text_stream = iter(parts)
        self.stop = stop

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def get_final_message(self):
        return NS(usage=USAGE, stop_reason=self.stop)


class FakeSdk:
    def __init__(self, reply='{"ok": true}', stop="end_turn"):
        self.calls = []
        create = lambda **kw: self.calls.append(kw) or NS(  # noqa: E731
            content=[NS(type="thinking", thinking=""), NS(type="text", text=reply)], usage=USAGE, stop_reason=stop)
        stream = lambda **kw: self.calls.append(kw) or FakeStream(["Llueve ", "en el puerto."], stop)  # noqa: E731
        self.beta = NS(messages=NS(create=create, stream=stream))
        self.models = NS(list=lambda limit: [NS(id="claude-opus-5-5"), NS(id="claude-a"), NS(id="claude-sonnet-5-5")])


def client(model="claude-sonnet-5-5", **kw):
    sdk = FakeSdk(**kw)
    return AnthropicClient("https://api.anthropic.com", "sk-ant-prueba", model, sdk=sdk), sdk


def test_los_mensajes_de_sistema_del_principio_van_aparte_y_los_demas_como_indicacion():
    system, turns = to_anthropic([Message("system", "Eres el narrador."), Message("system", "El mundo."),
                                  Message("assistant", "Prólogo."), Message("user", "Abro la puerta."),
                                  Message("system", "Narra el resultado.")])
    assert system == ["Eres el narrador.", "El mundo."]
    assert [t["role"] for t in turns] == ["user", "assistant", "user"]  # empieza el jugador y no acaba el narrador
    assert turns[2]["content"] == "Abro la puerta.\n\n" + NOTE + "Narra el resultado."


def test_narra_trozo_a_trozo_con_las_reglas_en_cache_y_sin_temperatura():
    api, sdk = client()
    text = "".join(api.stream_chat([Message("system", "Reglas"), Message("user", "Hola")]))
    assert text == "Llueve en el puerto."
    call = sdk.calls[0]
    assert call["model"] == "claude-sonnet-5-5" and "temperature" not in call
    assert call["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert call["output_config"] == {"effort": "medium"} and call["fallbacks"] == "default"
    assert api.last_usage == {"contexto": 150, "respuesta": 20}


def test_responde_json_y_avisa_si_se_corta():
    api, sdk = client()
    assert api.chat_json([Message("system", "Analiza"), Message("user", "x")], {"type": "object"}) == {"ok": True}
    assert "esquema JSON" in sdk.calls[0]["messages"][-1]["content"]
    assert sdk.calls[0]["output_config"] == {"effort": "low"}
    cut, _ = client(stop="max_tokens")
    with pytest.raises(ValueError):
        cut.chat_json([Message("user", "x")], {"type": "object"})


def test_modelos_antiguos_sin_effort_ni_fallbacks():
    api, sdk = client("claude-haiku-4-5")
    api.chat_json([Message("user", "x")], {"type": "object"})
    assert "output_config" not in sdk.calls[0] and "fallbacks" not in sdk.calls[0]


def test_lista_los_recomendados_primero():
    api, _ = client()
    assert api.models() == ["claude-sonnet-5-5", "claude-opus-5-5", "claude-a"]


def test_la_direccion_de_anthropic_usa_su_propio_cliente_con_mas_contexto():
    api = make_client("https://api.anthropic.com", "sk-ant-prueba", "claude-haiku-5-5")
    assert isinstance(api, AnthropicClient) and api.context_tokens >= 65536
    assert isinstance(make_client("https://api.groq.com/openai/v1", "k", "m"), ApiClient)


def test_anthropic_sale_en_la_lista_con_sus_modelos_y_sin_ensenar_la_clave(tmp_path):
    made = []

    def fake_make(url, key, model, context_tokens):
        api, _ = client(model)
        made.append((url, key))
        return api

    ollama = FakeOllama()
    ai = AIClient(ollama)
    controller = AIModelController(ollama, Settings(tmp_path / "s.json"), None, ai=ai, make_api=fake_make)
    anthropic = next(p for p in controller.status()["providers"] if p["id"] == "anthropic")
    assert anthropic["suggested"][0]["id"] == "claude-sonnet-5-5" and "console.anthropic.com" in anthropic["keys"]
    assert controller.use_api("anthropic", "", "sk-ant-secreta-9876", "claude-sonnet-5-5")["done"]
    assert made[-1] == ("https://api.anthropic.com", "sk-ant-secreta-9876")
    assert ai.model == "claude-sonnet-5-5" and "secreta" not in str(controller.status())
