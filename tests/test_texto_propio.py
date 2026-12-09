"""Lo escrito en «¿Otra?» con el máximo de tramas o ambientaciones ya marcado (Miguel, 9 dic): no se pierde, va como
matiz de lo marcado. Lo marcado da la forma; si chocan, manda lo escrito, salvo los límites (edad, intensidad, evitar)."""
import pytest

from fabula.models import plots, premise
from fabula.models.world import kinds, minor_safe, mix_rule, setting_turn, story_text
from tests.fakes import ARIA, make
from tests.test_premisa import IdeaClient

FULL = {"generos": ["Misterio", "Romance"], "ambientacion": ["Fantasía", "Cyberpunk"],
        "trama_matiz": "una venganza de fondo", "ambientacion_matiz": "años 20"}


def test_el_matiz_va_junto_a_lo_marcado_en_el_tipo_de_historia():
    assert kinds(FULL) == "Misterio, Romance (matiz: una venganza de fondo), Fantasía, Cyberpunk (matiz: años 20)"
    assert kinds({"generos": ["Misterio"], "ambientacion": ["Fantasía"]}) == "Misterio, Fantasía"
    assert "años 20" in story_text(FULL)  # cuenta para los nombres y la escala (años 20 = nombres reales)


def test_el_matiz_no_ocupa_hueco_de_trama():
    assert plots.detect(FULL["generos"]) == ["misterio", "romance"]


def test_la_ambientacion_lleva_el_matiz_como_tinte_y_no_como_otro_mundo():
    rule = mix_rule(FULL)
    assert "años 20" in rule and "no es otra ambientación" in rule and "manda el matiz" in rule
    assert "años 20" in setting_turn(FULL)


def test_con_menor_se_quita_un_matiz_adulto():
    young = FULL | {"edad": "14 a 17 años", "trama_matiz": "algo erótico"}
    assert minor_safe(young)["trama_matiz"] == ""
    # el romance inocente sí se queda con 14 a 17 años (Miguel, 9 dic)
    assert minor_safe(FULL | {"edad": "14 a 17 años", "trama_matiz": "un romance"})["trama_matiz"] == "un romance"
    assert minor_safe(FULL | {"edad": "14 a 17 años"})["trama_matiz"] == "una venganza de fondo"


@pytest.mark.premisa
def test_la_idea_central_recibe_el_matiz_y_que_manda_lo_escrito(tmp_path):
    client = IdeaClient()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"trama_matiz": "una apuesta perdida", "ambientacion_matiz": "inspirada en Japón"})
    controller.create_world(conv.id)
    assert "Matiz de la trama" in client.premise_prompt and "una apuesta perdida" in client.premise_prompt
    assert "Matiz de la ambientación" in client.premise_prompt and "inspirada en Japón" in client.premise_prompt
    assert "si chocan, manda lo escrito" in client.premise_prompt
    saved = controller.story(conv.id).load_setup()  # se guarda en historia.md y vuelve igual
    assert saved["trama_matiz"] == "una apuesta perdida" and saved["ambientacion_matiz"] == "inspirada en Japón"


def test_la_partida_acepta_los_matices():
    from fabula.views.web import StorySetup
    setup = StorySetup(generos=["Misterio", "Romance"], trama_matiz="una venganza", ambientacion_matiz="western")
    assert setup.trama_matiz == "una venganza" and setup.ambientacion_matiz == "western"
