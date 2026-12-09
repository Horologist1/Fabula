"""«Criaturas sobrenaturales» en las reglas (Miguel, 9 dic): una casilla y, si está marcada, cuáles pueden existir
(desmarcada por defecto; al marcarla, todas). Es una regla del mundo que llega igual al crear el mundo, a cada turno y a los personajes nuevos."""
from fabula.models import creatures
from fabula.models.world import age_rule, fantasy_rule, race_rule, ONLY_HUMANS, RACE_RULE
from tests.fakes import ARIA, StoryClient, analysis, make, play

ALL = list(creatures.KINDS)


def test_partidas_de_antes_y_todas_marcadas_no_cambian_nada():
    for setup in ({}, {"sobrenatural": "sí", "sobrenatural_tipos": ALL}):
        assert creatures.allowed(setup) == ALL
        assert creatures.limit(setup) == ""
        assert race_rule(setup) == RACE_RULE


def test_sin_criaturas_todo_es_humano_o_natural():
    setup = {"sobrenatural": "no", "sobrenatural_tipos": ALL}
    assert creatures.allowed(setup) == []
    assert creatures.limit(setup) == creatures.NONE_RULE
    assert creatures.NONE_RULE in fantasy_rule(setup)
    assert ONLY_HUMANS in age_rule(setup)  # también los personajes nuevos de cada turno


def test_las_desmarcadas_no_existen():
    setup = {"sobrenatural": "sí", "sobrenatural_tipos": [k for k in ALL if k not in ("zombis", "pueblos")]}
    rule = creatures.limit(setup)
    assert "zombis" in rule and "pueblos no humanos" in rule and "vampiros" not in rule
    assert race_rule(setup) == ONLY_HUMANS


def test_con_fantasia_ninguna_no_se_repite():
    setup = {"fantasia": "ninguna", "sobrenatural": "sí", "sobrenatural_tipos": ["vampiros"]}
    assert creatures.limit(setup) == ""  # FANTASY["ninguna"] ya lo prohíbe todo


def test_lo_escrito_manda_y_lo_marcado_respeta_las_reglas():
    setup = {"sobrenatural": "sí", "sobrenatural_tipos": ["lobos"], "criaturas": ["vampiros", "lobos"],
             "concepto": "una historia de fantasmas"}
    assert creatures.wanted(setup) == ["lobos", "fantasmas"]  # vampiros, desmarcada en las reglas
    rule = creatures.limit(setup)
    assert "fantasmas" not in rule and "vampiros" in rule
    assert "fantasmas" not in creatures.limit(setup | {"criatura": "fantasmas", "concepto": ""})  # el protagonista


def test_la_regla_llega_a_cada_turno_y_se_guarda(tmp_path):
    client = StoryClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    setup = ARIA | {"sobrenatural": "sí", "sobrenatural_tipos": ["vampiros"]}
    controller.start_story(conv.id, setup)
    loaded = controller.story(conv.id).load_setup()
    assert loaded["sobrenatural"] == "sí" and loaded["sobrenatural_tipos"] == ["vampiros"]
    play(controller, conv.id, "Miro alrededor")
    turn = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert "No existen en este mundo" in turn and "zombis" in turn and "vampiros" not in creatures.limit(loaded)


def test_el_formulario_viene_sin_criaturas_y_las_partidas_de_antes_con_todas():
    from fabula.views.web import StorySetup
    s = StorySetup()  # Miguel, 9 dic: «por defecto off»; al marcarla, todas
    assert s.sobrenatural == "no" and s.sobrenatural_cuales == "" and s.sobrenatural_tipos == []
    assert creatures.allowed(s.model_dump()) == [] and creatures.limit(s.model_dump()) == creatures.NONE_RULE
    assert creatures.allowed({"sobrenatural": ""}) == ALL  # historia.md de antes de la casilla


def test_el_retrato_y_el_narrador_entienden_una_criatura_escrita():
    assert "a selkie" in creatures.look({}, "", "a selkie")
    assert "un gólem" in creatures.player_rule({"criatura": "un gólem"})
    assert creatures.clean("  Otra ") == "" and creatures.clean("Humano") == ""


def test_cuales_escrito_solo_esas_y_salen_si_o_si():
    setup = {"sobrenatural": "sí", "sobrenatural_cuales": "vampiros y dragones"}
    assert creatures.limit(setup) == "Criaturas sobrenaturales: solo vampiros y dragones; ninguna otra."
    assert "vampiros y dragones" in creatures.rule(setup) and "beben sangre" in creatures.rule(setup)
    assert creatures.line(setup) == "Criaturas que quiere sí o sí: vampiros y dragones."
    assert creatures.limit({"sobrenatural": "sí"}) == "" and creatures.rule({"sobrenatural": "sí"}) == ""  # vacío: todas
    assert creatures.which({"sobrenatural": "no", "sobrenatural_cuales": "hadas"}) == ""  # desmarcada: no cuenta


def test_desmarcada_pero_lo_escrito_en_la_idea_manda():
    setup = {"sobrenatural": "no", "concepto": "una historia de fantasmas"}
    assert creatures.limit(setup) == "Criaturas sobrenaturales: solo fantasmas; ninguna otra."


def test_que_eres_escrito_reconoce_las_de_la_lista():
    assert creatures.clean("un vampiro") == "vampiros" and creatures.clean("Hadas") == "hadas"
    assert creatures.clean("una sirena") == "una sirena"


def test_cuales_se_guarda(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"sobrenatural": "sí", "sobrenatural_cuales": "brujas"})
    loaded = controller.story(conv.id).load_setup()
    assert loaded["sobrenatural_cuales"] == "brujas" and "solo brujas" in creatures.limit(loaded)
