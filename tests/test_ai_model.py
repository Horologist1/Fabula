from fabula.controllers.ai_model import AIModelController
from fabula.models.model_catalog import DEFAULT_OPTIONS, build_options, recommended_option
from fabula.models.settings import Settings

LIGHT, POWERFUL = DEFAULT_OPTIONS[0].id, DEFAULT_OPTIONS[1].id


class FakeOllama:
    def __init__(self, installed=(), fail=False):
        self.model = None
        self.installed = list(installed)
        self.fail = fail
        self.pulled = []
        self.deleted = []

    def installed_models(self):
        return self.installed

    def pull(self, model):
        if self.fail:
            raise OSError("sin conexión")
        self.pulled.append(model)
        yield "pulling", 50
        yield "success", None
        self.installed.append(model)

    def delete(self, model):
        self.deleted.append(model)
        self.installed.remove(model)


def make(tmp_path, client, gpu=None, override=None):
    return AIModelController(client, Settings(tmp_path / "settings.json"), gpu, override)


def test_recomienda_segun_la_tarjeta_grafica():
    assert recommended_option(None).id == LIGHT
    assert recommended_option(4).id == LIGHT
    assert recommended_option(11.99).id == POWERFUL  # RTX 4070: 12282 MiB


def test_primera_vez_no_hay_modelo_elegido(tmp_path):
    status = make(tmp_path, FakeOllama(), gpu=12).status()
    assert status["model"] is None and not status["ready"] and status["recommended"] == POWERFUL


def test_elegir_descarga_guarda_y_se_recuerda(tmp_path):
    client = FakeOllama()
    events = list(make(tmp_path, client).choose(LIGHT))
    assert {"status": "pulling", "percent": 50} in events and events[-1] == {"done": True, "model": LIGHT}
    assert client.model == LIGHT and client.pulled == [LIGHT]

    again = FakeOllama(installed=[LIGHT])  # al volver a abrir Fábula
    assert make(tmp_path, again).status()["ready"] and again.model == LIGHT


def test_si_ya_esta_descargado_no_lo_descarga(tmp_path):
    client = FakeOllama(installed=[POWERFUL])
    list(make(tmp_path, client).choose(POWERFUL))
    assert client.pulled == [] and client.model == POWERFUL


def test_solo_modelos_de_la_lista(tmp_path):
    client = FakeOllama()
    assert "desconocido" in list(make(tmp_path, client).choose("modelo-raro:1b"))[0]["error"]
    assert client.pulled == []


def test_fallo_de_descarga_no_cambia_el_modelo(tmp_path):
    client = FakeOllama(fail=True)
    events = list(make(tmp_path, client).choose(LIGHT))
    assert "sin conexión" in events[-1]["error"] and client.model is None


def test_fabula_model_fija_el_modelo(tmp_path):
    client = FakeOllama(installed=["otro:7b"])
    controller = make(tmp_path, client, override="otro:7b")
    assert client.model == "otro:7b" and controller.status()["fixed"]
    assert "FABULA_MODEL" in list(controller.choose(LIGHT))[0]["error"]


def test_cambiar_y_borrar_el_anterior_despues_de_descargar(tmp_path):
    client = FakeOllama(installed=[LIGHT])
    controller = make(tmp_path, client)
    list(controller.choose(LIGHT))
    events = list(controller.choose(POWERFUL, remove_previous=True))
    assert client.model == POWERFUL and client.installed == [POWERFUL] and client.deleted == [LIGHT]
    statuses = [e.get("status") for e in events]
    assert statuses.index("pulling") < statuses.index("Borrando Ligero para liberar espacio…")  # primero descarga


def test_si_la_descarga_falla_no_se_borra_el_anterior(tmp_path):
    client = FakeOllama(installed=[LIGHT])
    controller = make(tmp_path, client)
    list(controller.choose(LIGHT))
    client.fail = True
    list(controller.choose(POWERFUL, remove_previous=True))
    assert client.model == LIGHT and client.deleted == [] and LIGHT in client.installed


def test_nunca_borra_modelos_que_no_son_de_fabula(tmp_path):
    client = FakeOllama(installed=["llama3.2:3b"])
    controller = AIModelController(client, Settings(tmp_path / "s.json"), None)
    client.model = "llama3.2:3b"  # p. ej. elegido antes con FABULA_MODEL
    list(controller.choose(LIGHT, remove_previous=True))
    assert client.deleted == [] and "llama3.2:3b" in client.installed


def test_variables_de_entorno_cambian_las_opciones(tmp_path):
    options = build_options(light="qwen3-coder:8b", powerful=None)
    assert [o.id for o in options] == ["qwen3-coder:8b", POWERFUL, "gemma4:26b-a4b"]
    assert options[0].name == "Ligero" and options[0].size_gb is None  # tamaño desconocido: no se muestra
    client = FakeOllama()
    controller = make(tmp_path, client)
    controller.options = options
    assert [o["id"] for o in controller.status()["options"]] == ["qwen3-coder:8b", POWERFUL, "gemma4:26b-a4b"]
    assert "desconocido" in list(controller.choose(LIGHT))[0]["error"]  # el ligero original ya no se ofrece
    list(controller.choose("qwen3-coder:8b"))
    assert client.model == "qwen3-coder:8b"


def test_el_muy_potente_solo_se_recomienda_si_cabe_en_la_tarjeta():
    assert recommended_option(12).id == "gemma4:12b"  # con 12 GB no cabe entero: tarda en recargarse
    assert recommended_option(16).id == "gemma4:26b-a4b"
    assert recommended_option(None).id == LIGHT


def test_la_pagina_recibe_las_tres_opciones():
    # la página usa build_options (con las variables de entorno), no DEFAULT_OPTIONS: ahí se perdía la tercera
    assert [o.name for o in build_options()] == ["Ligero", "Potente", "Muy potente"]
    assert [o.name for o in build_options("otro:1b")][2] == "Muy potente"


def test_los_otros_modelos_de_ollama_se_ven_y_se_pueden_usar(tmp_path):
    client = FakeOllama(installed=[LIGHT, "qwen3:8b", "nomic-embed-text:latest"])
    controller = make(tmp_path, client)
    assert controller.status()["others"] == ["qwen3:8b"]  # sin los de la lista ni los que no sirven para chatear
    assert list(controller.choose("qwen3:8b"))[-1] == {"done": True, "model": "qwen3:8b"}
    assert client.pulled == [] and client.model == "qwen3:8b"


def test_otro_modelo_escrito_por_el_jugador(tmp_path):
    client = FakeOllama()
    controller = make(tmp_path, client)
    assert "desconocido" in list(controller.choose("mistral-nemo"))[0]["error"]  # sin marcarlo como «Otro modelo»
    assert "no parece" in list(controller.choose("rm -rf /", custom=True))[0]["error"]
    assert client.pulled == []
    assert list(controller.choose(" mistral-nemo ", custom=True))[-1] == {"done": True, "model": "mistral-nemo:latest"}
    assert client.pulled == ["mistral-nemo:latest"] and controller.status()["ready"]
    assert list(controller.choose("hf.co/usuario/repo:Q4_K_M", custom=True))[-1]["done"]
