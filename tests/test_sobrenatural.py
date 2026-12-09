"""Criaturas (Miguel, 9 dic): sin controles propios en el formulario. Si existen lo decide la fantasía y lo que escriba
el jugador (su idea, «¿Qué más quieres ver?», su elemento); en «Tu personaje», «Qué eres» se escribe."""
from fabula.models import creatures
from fabula.models.world import FANTASY, age_rule, fantasy_rule, RACE_RULE
from tests.fakes import ARIA, StoryClient, analysis, make, play


def test_la_fantasia_decide():
    assert fantasy_rule({"fantasia": "ninguna"}) == FANTASY["ninguna"] and "criaturas" in FANTASY["ninguna"]
    assert fantasy_rule({}) == FANTASY["contenida"]
    assert RACE_RULE in age_rule({})


def test_lo_escrito_en_la_idea_sale_si_o_si():
    setup = {"ideas": "vampiros en la corte y un aquelarre"}
    assert creatures.wanted(setup) == ["vampiros", "brujas"]
    assert "vampiros" in creatures.rule(setup) and "beben sangre" in creatures.rule(setup)


def test_que_eres_escrito_reconoce_las_de_la_lista():
    assert creatures.clean("un vampiro") == "vampiros" and creatures.clean("Hadas") == "hadas"
    assert creatures.clean("una sirena") == "una sirena"
    assert creatures.clean("  Otra ") == "" and creatures.clean("Humano") == ""


def test_el_retrato_y_el_narrador_entienden_una_criatura_escrita():
    assert "a selkie" in creatures.look({}, "", "a selkie")
    assert "un gólem" in creatures.player_rule({"criatura": "un gólem"})


def test_la_criatura_pedida_llega_al_mundo_y_a_cada_turno(tmp_path):
    client = StoryClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"fantasia": "equilibrada"})
    play(controller, conv.id, "Miro alrededor")
    turn = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert FANTASY["equilibrada"] in turn
