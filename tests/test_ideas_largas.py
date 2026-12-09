"""Ideas largas en el formulario (Miguel, 9 dic: por si alguien pega un prompt hecho en otro sitio): se admiten hasta
condense.LONG caracteres y, al crear el mundo, una llamada corta las resume sin perder nada (condense.py)."""
import pytest

from fabula.models import condense, premise
from fabula.models.story import Story
from tests.fakes import ARIA, WorldClient, make

LONG_IDEA = ("Eres un máster de rol. Quiero una historia en la que Lira, una cartógrafa ciega, busca a su hermana Nela, "
             "desaparecida en las minas de sal de Orvalle. " + "Hay contrabandistas, un gremio que controla el agua y "
             "un capitán que le debe un favor. " * 12 + "Nada de arañas.")


class Short:
    def __init__(self, answer=None, fail=False):
        self.calls, self.answer, self.fail = [], answer, fail

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.calls.append((messages[0].content, schema))
        if self.fail:
            raise OSError("sin IA")
        return self.answer


def test_sin_textos_largos_no_hay_llamada():
    client = Short({})
    setup = {"concepto": "una idea corta", "tono": "", "situacion": "", "ideas": ""}
    assert condense.apply(client, setup) == setup and client.calls == []


def test_los_largos_se_resumen_en_una_llamada_y_el_entero_se_guarda():
    client = Short({"concepto": "Lira, cartógrafa ciega, busca a su hermana Nela en las minas de sal de Orvalle.",
                    "ideas": "Contrabandistas, un gremio del agua y un capitán que le debe un favor."})
    setup = {"concepto": LONG_IDEA, "ideas": "x " * 400, "tono": "seco", "situacion": ""}
    new = condense.apply(client, setup)
    assert len(client.calls) == 1  # todos juntos, una sola llamada
    prompt, schema = client.calls[0]
    assert "Nada de arañas" in prompt and set(schema["required"]) == {"concepto", "ideas"}
    assert new["concepto"].startswith("Lira, cartógrafa ciega") and new["concepto_jugador"] == " ".join(LONG_IDEA.split())
    assert new["tono"] == "seco" and "tono_jugador" not in new
    assert condense.apply(client, new) == new and len(client.calls) == 1  # ya resumido: «Regenerar mundo» no llama


def test_si_la_ia_falla_o_se_pasa_se_recorta_por_una_frase():
    new = condense.apply(Short(fail=True), {"concepto": LONG_IDEA})
    assert len(new["concepto"]) <= condense.SHORT["concepto"] and new["concepto"].endswith(".")
    assert new["concepto_jugador"].endswith("Nada de arañas.")
    long_answer = condense.apply(Short({"concepto": LONG_IDEA}), {"concepto": LONG_IDEA})
    assert len(long_answer["concepto"]) <= condense.SHORT["concepto"]


def test_se_guarda_en_la_partida_y_la_idea_central_lo_lee_entero(tmp_path):
    story = Story(tmp_path / "p")
    story.save_setup(ARIA | {"concepto": "corto", "concepto_jugador": LONG_IDEA})
    setup = story.load_setup()
    assert setup["concepto"] == "corto" and setup["concepto_jugador"] == " ".join(LONG_IDEA.split())
    assert "Nada de arañas" in premise.choices(setup, [], [])


class CondenseWorld(WorldClient):
    def __init__(self):
        super().__init__([])
        self.condensed = 0

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "quizá lo pegó de otro sitio" in messages[0].content:
            self.condensed += 1
            return {"concepto": "Lira, cartógrafa ciega, busca a su hermana Nela en las minas de sal de Orvalle."}
        if "se ha quedado de decorado" in messages[0].content:  # world.respect_idea: el mundo se queda como está
            return {}
        return super().chat_json(messages, schema, temperature, max_tokens)


def test_el_mundo_recibe_el_resumen_y_regenerar_no_vuelve_a_resumir(tmp_path):
    client = CondenseWorld()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"concepto": LONG_IDEA})
    controller.create_world(conv.id)
    assert client.condensed == 1
    assert "minas de sal de Orvalle" in client.world_prompt and "Eres un máster de rol" not in client.world_prompt
    saved = controller.story(conv.id).load_setup()
    assert saved["concepto"].startswith("Lira") and saved["concepto_jugador"].startswith("Eres un máster")
    controller.create_world(conv.id)  # «Regenerar mundo»
    assert client.condensed == 1


def test_la_pagina_admite_textos_largos_y_la_configuracion_los_devuelve_enteros(monkeypatch):
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from fabula.views import web
    assert web.StorySetup(concepto="a" * condense.LONG, tono="b" * condense.LONG, situacion="c" * condense.LONG,
                          ideas="d" * condense.LONG).concepto
    with pytest.raises(ValueError):
        web.StorySetup(concepto="a" * (condense.LONG + 1))

    class FakeStory:
        def load_setup(self):
            return {"concepto": "corto", "concepto_jugador": LONG_IDEA, "narrador": "noir", "mundo": None}
    monkeypatch.setattr(web.controller, "story", lambda conversation_id: FakeStory())
    monkeypatch.setattr(web.controller, "get", lambda conversation_id: None)
    data = TestClient(web.app, base_url="http://localhost").get("/conversations/1/configuracion").json()
    assert data["historia"]["concepto"] == LONG_IDEA and "concepto_jugador" not in data["historia"]


def test_el_formulario_admite_lo_mismo_que_el_servidor():
    from pathlib import Path
    from fabula.views import web
    html = (Path(web.__file__).parent / "static" / "index.html").read_text(encoding="utf-8")
    for area in ("concept", "tone", "wSituation", "ownIdeas"):
        assert f'id="{area}" maxlength="{condense.LONG}"' in html
