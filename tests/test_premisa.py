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
        if "Tiene que seguir esta IDEA CENTRAL" in messages[0].content:  # la comprobación de después: encaja
            return {"gancho": "", "encaja": True}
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


class CheckClient(IdeaClient):
    """Después del mundo, la comprobación: dice si encaja y, si no, reescribe la situación y la meta."""
    def __init__(self, fits):
        super().__init__()
        self.fits, self.check_prompt = fits, ""

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Tiene que seguir esta IDEA CENTRAL" in messages[0].content:
            self.check_prompt = messages[0].content
            new = {"gancho": "Vuelves a la corte  por tu amiga de la infancia.", "encaja": self.fits}
            return new if self.fits else new | {"situacion": "En la corte nadie habla en voz alta; si alguien lo hace, "
                                                              "pierde la voz para siempre.",
                                                "objetivo_final": "Devolver la voz a la corte"}
        return super().chat_json(messages, schema, temperature, max_tokens)


@pytest.mark.premisa
def test_si_el_mundo_no_sigue_la_idea_se_reescribe_en_torno_a_ella(tmp_path):
    client = CheckClient(fits=False)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    assert "Dos amigos de la infancia" in client.check_prompt
    world = controller.story(conv.id).load_setup()["mundo"]
    assert world["situacion"].startswith("En la corte nadie habla")
    assert world["objetivo_final"] == "Devolver la voz a la corte"
    assert world["gancho"] == "Vuelves a la corte por tu amiga de la infancia."


@pytest.mark.premisa
def test_si_encaja_el_mundo_no_cambia_y_el_gancho_se_ve(tmp_path):
    client = CheckClient(fits=True)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    before = controller.create_world(conv.id)
    world = controller.story(conv.id).load_setup()["mundo"]
    assert not world["situacion"].startswith("En la corte nadie habla")
    assert world["gancho"].startswith("Vuelves a la corte")
    from fabula.models.world import world_card
    assert world_card(world, [])["gancho"] == world["gancho"]


def test_sin_idea_no_hay_comprobacion():
    assert premise.check(object(), {"situacion": "x"}, "") == ({"situacion": "x"}, "")
