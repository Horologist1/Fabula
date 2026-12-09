"""Auditoría de velocidad (9 dic): Gemma se carga al abrir, cada llamada apunta en qué se le va el tiempo, el narrador
tiene un tope por si entra en bucle y el árbitro mira la jugada mientras el jugador deja de escribir."""
import io
import json

from fabula.models import usage
from fabula.models.llm_client import NARRATOR_MAX_TOKENS, OllamaClient
from tests.fakes import ARIA, StoryClient, WorldClient, analysis, make, play


def _ollama(monkeypatch, lines):
    sent = []

    def urlopen(req, timeout):
        sent.append(json.loads(req.data))
        return io.BytesIO(b"".join(json.dumps(p).encode() + b"\n" for p in lines))

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    return sent


def test_el_narrador_tiene_tope_y_apunta_cuanto_piensa_y_en_que_tarda(monkeypatch):
    sent = _ollama(monkeypatch, [
        {"message": {"thinking": "Qué hizo"}}, {"message": {"thinking": " el jugador"}},
        {"message": {"content": "Llueve."}},
        {"done": True, "prompt_eval_count": 3000, "eval_count": 400, "load_duration": 1_500_000_000,
         "prompt_eval_duration": 900_000_000, "eval_duration": 5_700_000_000}])
    client = OllamaClient("http://x", "gemma4:e4b")
    assert "".join(client.stream_chat([])) == "Llueve."
    assert sent[0]["options"]["num_predict"] == NARRATOR_MAX_TOKENS
    assert client.last_usage == {"contexto": 3000, "respuesta": 400, "carga": 1.5, "lectura": 0.9,
                                 "escritura": 5.7, "pensamiento": 2}


def test_cargar_gemma_usa_el_mismo_contexto_que_la_partida(monkeypatch):
    sent = _ollama(monkeypatch, [])
    OllamaClient("http://x", "gemma4:e4b", 8192).load()
    assert sent[0]["options"]["num_ctx"] == 8192  # con otro, Ollama la volvería a cargar en la primera jugada


def test_cada_llamada_a_la_ia_apunta_lo_que_tarda_y_gasta(tmp_path):
    client = StoryClient([analysis()])
    client.last_usage = {"contexto": 3000, "respuesta": 200}
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    play(controller, conv.id, "Hola")
    rows = {r["nombre"]: r for r in controller.usage(conv.id)}
    assert set(rows) == {"Narrador", "Analista", "Revisión del texto"}
    assert rows["Analista"]["veces"] == 1 and rows["Analista"]["contexto"] == 3000 and rows["Narrador"]["segundos"] >= 0
    path = controller.story(conv.id).folder / "consumo.json"
    for _ in range(usage.KEPT + 5):
        usage.record(path, "analista", 1.0, None)
    assert usage.view(path)[1]["veces"] == usage.KEPT  # solo las últimas


def test_consumo_guarda_los_segundos_de_cada_fase(tmp_path):
    path = tmp_path / "consumo.json"
    usage.record(path, "narrador", 9.04, {"contexto": 3000, "respuesta": 400, "carga": 0.0, "lectura": 0.9,
                                          "escritura": 5.7, "pensamiento": 120, "nada": None})
    assert usage.load(path)["narrador"] == [{"segundos": 9.0, "contexto": 3000, "respuesta": 400, "carga": 0.0,
                                             "lectura": 0.9, "escritura": 5.7, "pensamiento": 120}]


VERDICT = {"riesgo": True, "aptitud": "empatía", "dificultad": "difícil", "motivo": "que el guardia te deje pasar"}


def _game(tmp_path, answers):
    client = WorldClient(answers)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    controller.save_player(conv.id, [0, 1, 2, 1], ["", "", "", ""], {})
    return controller, client, conv.id


def _wait(controller, cid):
    controller._prejudged[cid][1].result(timeout=5)


def test_el_arbitro_adelantado_se_usa_si_envias_lo_mismo(tmp_path):
    controller, client, cid = _game(tmp_path, [VERDICT, analysis()])
    assert controller.prejudge(cid, "Convenzo al guardia de que soy su prima")
    _wait(controller, cid)
    calls = len(client.analyst_calls)
    assert controller.prejudge(cid, "Convenzo al guardia de que soy su prima ")  # ya está: no pregunta otra vez
    verdict = controller.judge(cid, "Convenzo al guardia de que soy su prima")
    assert verdict["riesgo"] and verdict["aptitud"] == "Empatía"
    assert len(client.analyst_calls) == calls  # sin otra llamada al enviar
    assert controller.story(cid).load_state()["no_cuadra"]["texto"] == "Convenzo al guardia de que soy su prima"
    assert cid not in controller._prejudged  # se gasta una vez


def test_si_cambias_la_jugada_el_arbitro_vuelve_a_mirar(tmp_path):
    other = VERDICT | {"aptitud": "fuerza", "motivo": "tirar la puerta"}
    controller, client, cid = _game(tmp_path, [VERDICT, other, analysis()])
    controller.prejudge(cid, "Convenzo al guardia de que soy su prima")
    _wait(controller, cid)
    verdict = controller.judge(cid, "Tiro la puerta abajo de una patada")
    assert verdict["motivo"] == "tirar la puerta"  # la respuesta nueva, no la adelantada
    assert controller.story(cid).load_state()["no_cuadra"]["texto"] == "Tiro la puerta abajo de una patada"


def test_la_charla_y_sin_mecanicas_no_adelantan_nada(tmp_path):
    controller, client, cid = _game(tmp_path, [analysis()])
    calls = len(client.analyst_calls)
    assert not controller.prejudge(cid, "Le sonrío y le pregunto qué tal")
    assert not controller.prejudge(cid, "   ")
    setup = controller.story(cid).load_setup() | {"mecanicas": "no"}
    controller.story(cid).save_setup(setup)
    assert not controller.prejudge(cid, "Tiro la puerta abajo de una patada")
    assert len(client.analyst_calls) == calls


def _played(tmp_path, client):
    from tests.fakes import play
    controller, _ = make(tmp_path, client)
    cid = controller.create().id
    controller.start_story(cid, ARIA)
    controller.create_world(cid)
    play(controller, cid, "Abro la puerta")
    return client.received[-2].content


def test_el_narrador_local_recibe_la_guia_para_pensar(tmp_path):
    from fabula.controllers.turn_prompt import THINK_GUIDE
    voice = _played(tmp_path, WorldClient([analysis()] * 3))
    assert voice.startswith("Voz de este turno") and voice.endswith(THINK_GUIDE)  # lo último antes de la acción


def test_sin_piensa_o_con_la_ia_de_internet_no_hay_guia(tmp_path, monkeypatch):
    from fabula.controllers.turn_prompt import THINK_GUIDE
    remote = WorldClient([analysis()] * 3)
    remote.remote = True
    assert THINK_GUIDE not in _played(tmp_path / "a", remote)
    monkeypatch.setenv("FABULA_SIN", "piensa")
    assert THINK_GUIDE not in _played(tmp_path / "b", WorldClient([analysis()] * 3))


def test_ollama_apunta_lo_gastado_por_hilo():
    import threading
    client = OllamaClient("http://x", "gemma4:e4b")
    client.last_usage = {"contexto": 1}
    seen = []
    worker = threading.Thread(target=lambda: seen.append(client.last_usage))
    worker.start()
    worker.join()
    assert seen == [None] and client.last_usage == {"contexto": 1}


def test_ollama_arranca_con_dos_llamadas_a_la_vez(monkeypatch):
    from fabula import ollama_setup
    started = {}
    monkeypatch.setattr(ollama_setup.subprocess, "Popen", lambda args, **kw: started.update(kw))
    monkeypatch.delenv("OLLAMA_NUM_PARALLEL", raising=False)
    ollama_setup.start("ollama")
    assert started["env"]["OLLAMA_NUM_PARALLEL"] == "2"
    monkeypatch.setenv("OLLAMA_NUM_PARALLEL", "4")  # lo que ya tenga puesto quien sabe lo que hace, manda
    ollama_setup.start("ollama")
    assert started["env"]["OLLAMA_NUM_PARALLEL"] == "4"
