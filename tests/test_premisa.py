"""La idea central antes de crear el mundo (Miguel, 7 dic: «darle una pasada a ver si la propuesta es coherente»)."""
import pytest

from fabula.models import premise
from tests.test_chat import ARIA, WorldClient, make


class IdeaClient(WorldClient):
    def __init__(self):
        super().__init__([])
        self.premise_prompt = ""

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "junta lo que eligió el jugador" in messages[0].content:
            self.premise_prompt = messages[0].content
            return {"idea": "Dos amigos de la infancia se reencuentran en una corte donde nadie puede hablar en voz alta."}
        return super().chat_json(messages, schema, temperature, max_tokens)


@pytest.mark.premisa
def test_la_idea_central_junta_lo_elegido_y_manda_en_el_mundo(tmp_path):
    client = IdeaClient()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"tono": "un baile de máscaras"})
    controller.create_world(conv.id)
    assert "un baile de máscaras" in client.premise_prompt
    assert "Trama principal: romance" in client.premise_prompt
    assert "IDEA CENTRAL" in client.world_prompt and "corte donde nadie puede hablar" in client.world_prompt
    world = controller.story(conv.id).load_setup()["mundo"]
    assert world["idea_central"].startswith("Dos amigos de la infancia")
    assert controller.structure(conv.id)["idea_central"] == world["idea_central"]


@pytest.mark.premisa
def test_si_falla_el_mundo_se_crea_igual(tmp_path):
    class Broken(WorldClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            if "junta lo que eligió el jugador" in messages[0].content:
                raise OSError("sin conexión")
            return super().chat_json(messages, schema, temperature, max_tokens)
    client = Broken([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    assert "IDEA CENTRAL" not in client.world_prompt
    assert controller.story(conv.id).load_setup()["mundo"]["idea_central"] == ""


def test_la_regla_va_vacia_sin_idea():
    assert premise.rule("") == "" and "IDEA CENTRAL" in premise.rule("algo")
