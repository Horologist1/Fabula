"""Lo que se arregló tras analizar la partida de Sanae (8 dic): grandes momentos y elementos que no salían, un
personaje convencido que ponía condiciones nuevas, el mismo objetivo dos veces y el editor que inventaba hechos."""
import pytest

from fabula.controllers.turn_prompt import MUST_TELL_TRIES, TurnPrompt
from fabula.models import analyst, revise
from fabula.models.steps import repeats_goal

TP = object.__new__(TurnPrompt)
CRISIS = "Haruki dice que la profecía de la monja ciega nombra a los dos"


def test_el_gran_momento_escrito_es_el_suceso_del_turno_hasta_que_se_cuenta():
    state = {"paso": 4, "turno": 20, "inicio_paso": 20, "momentos": {"4": CRISIS + "."}}
    key, what, line = TP._force_tell({}, state)
    assert key == "momento:4" and what == CRISIS and CRISIS in line and "lo principal" in line
    assert TP._force_tell({}, state | {"contado": ["momento:4"]})[0] == ""
    assert TP._force_tell({}, state | {"insistido": {"momento:4": MUST_TELL_TRIES}})[0] == ""


def test_el_elemento_de_la_mision_se_pide_a_mitad_si_no_ha_salido():
    state = {"paso": 1, "turno": 3, "inicio_paso": 3, "elementos": [{"clave": "profecia", "paso": 1}]}
    assert TP._to_tell(state)[0] == "elemento:1:profecia" and "profecía" in TP._to_tell(state)[1]
    assert TP._force_tell({"ritmo": "equilibrado"}, state)[0] == ""  # recién empezada: aún no se exige
    late = state | {"turno": 6}
    assert TP._force_tell({"ritmo": "equilibrado"}, late)[0] == "elemento:1:profecia"
    assert TP._to_tell(late | {"contado": ["elemento:1:profecia"]}) == ("", "")
    assert TP._to_tell(state | {"elementos": [{"clave": "profecia", "paso": 1, "rostro": "Akemi"}]}) == ("", "")


def test_el_analista_dice_si_se_conto():
    assert analyst.parse({"contado": True}, None).told and not analyst.parse({}, None).told


def test_lo_conseguido_se_respeta_los_turnos_siguientes():
    state = {"turno": 13, "logrado_hace": {"texto": "Convencer a Haruki de cruzar", "turno": 12}}
    assert "convencer a Haruki de cruzar" in TP._done_line(state) and "condiciones nuevas" in TP._done_line(state)
    assert TP._done_line(state | {"turno": 14}) == "" and TP._done_line({}) == ""


def test_el_mismo_objetivo_con_otras_palabras_se_reconoce():
    done = ["Convencer a Haruki de cruzar el camino de las estelas"]
    assert repeats_goal("Pedirle a Haruki que cruce el camino de las estelas sin apuesta, porque…", done)
    assert not repeats_goal("Buscar el registro de lindes en el archivo del templo", done)


@pytest.mark.revision
def test_el_editor_no_mete_hechos_nuevos():
    text = "—Mañana representarás a los Teshima en Iwayama. Se está comiendo la luz."
    assert revise.adds_facts("en Iwayama", "en Iwayama, el torneo de las islas", text)
    assert revise.adds_facts("Se está comiendo", "Se lo está llevando Kenji", text)
    assert not revise.adds_facts("Se está comiendo la luz", "Se está llevando la luz", text)

    class Editor:
        def chat_json(self, *args, **kwargs):
            return {"arreglos": [{"mal": "en Iwayama", "bien": "en Iwayama, el torneo de las islas"},
                                 {"mal": "comiendo", "bien": "llevando"}]}
    assert revise.review(Editor(), text) == [("comiendo", "llevando")]


def test_quien_no_estaba_solo_entra_en_escena_si_se_le_nombra(tmp_path):
    """Partida de Mira (8 dic): el analista puso a Danea en escena tres turnos antes de que llegara."""
    from tests.test_chat import ARIA, WorldClient, analysis, make, play
    nela, bram = {"nombre": "Nela", "quien": "", "quiere": ""}, {"nombre": "Bram", "quien": "", "quiere": ""}
    client = WorldClient([analysis(presentes=[nela, bram]), analysis(presentes=[nela, bram])])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "Empieza la historia con Nela")
    assert controller.story(conv.id).load_state()["presentes"] == ["Nela"]
    play(controller, conv.id, "Le tiendo la mano a Bram")
    assert controller.story(conv.id).load_state()["presentes"] == ["Nela", "Bram"]
