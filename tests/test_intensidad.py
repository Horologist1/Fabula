"""La intensidad manda sobre el contenido y las consecuencias (Miguel, 7 dic 2026): suave, sin violencia ni sexo
explícitos y sin muerte del protagonista; media, la violencia se ve y el sexo se corta; intensa, violencia y sexo
explícitos (solo entre adultos que consienten, nunca con «Sin romance» ni con un menor) y fallos que cuestan más."""
from fabula.models import consequences as conseq
from fabula.models.world import can_die, intensities, tone_line, NO_DEATH, NO_SEX
from fabula.controllers.turn_prompt import FADE_LINE, FADE_TEXT, is_fade
from tests.test_chat import ARIA, WorldClient, analysis, make, play

ADULT = {"edad": "30", "romance": "sí", "muerte": "sí", "mecanicas": "sí"}


def test_intensa_permite_sexo_explicito_solo_con_romance_y_entre_adultos():
    assert "sexo explícito" in intensities(ADULT)["intensa"] and "adultos que consienten" in intensities(ADULT)["intensa"]
    assert "fundido a negro" in intensities(ADULT)["media"]
    for setup in (ADULT | {"romance": "no"}, ADULT | {"edad": "16"}):
        assert "sexo explícito" not in intensities(setup)["intensa"] and NO_SEX in intensities(setup)["intensa"]
        assert NO_SEX in intensities(setup)["media"]


def test_suave_sin_violencia_ni_sexo_explicitos_y_sin_muerte():
    soft = ADULT | {"intensidad": "suave"}
    assert "sin violencia ni sexo explícitos" in intensities(soft)["suave"]
    assert not can_die(soft) and NO_DEATH[:-1] in intensities(soft)["suave"]
    assert NO_DEATH[:-1] in tone_line(soft)


def test_el_protagonista_solo_muere_si_se_marca_con_mecanicas_y_sin_suave():
    assert can_die(ADULT | {"intensidad": "media"}) and can_die(ADULT | {"intensidad": "intensa"})
    assert NO_DEATH[:-1] not in intensities(ADULT | {"intensidad": "intensa"})["intensa"]
    assert not can_die(ADULT | {"muerte": "no"}) and not can_die(ADULT | {"mecanicas": "no"})
    # en suave, aunque esté marcada, llenar las seis casillas no acaba la historia
    full = [{"gravedad": g, "tipo": "física", "texto": "x"} for g in conseq.SEVERITIES]
    assert conseq.add(full, "grave", "física", can_die(ADULT | {"intensidad": "suave"}))[1] is False


def test_la_intensidad_cambia_lo_que_cuesta_un_fallo():
    assert conseq.severity(9, 3) == "moderada" and conseq.severity(9, 3, "intensa") == "grave"
    assert conseq.severity(5, 2) == "leve" and conseq.severity(5, 2, "intensa") == "moderada"
    assert conseq.severity(11, 2, "suave") == "moderada"  # en suave, nunca grave


def test_fundido_a_negro_salta_la_escena(tmp_path):
    assert is_fade(" fundido a negro. ") and not is_fade("Fundido a negro en la pared")
    client = WorldClient([analysis()] * 3)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "Empieza")
    assert controller.judge(conv.id, FADE_TEXT) == {"riesgo": False}  # sin árbitro ni cartas
    play(controller, conv.id, FADE_TEXT)
    assert any(FADE_LINE in m.content for m in client.received if m.role == "system")
