"""Criaturas (vampiros, hombres lobo…): tercer grupo de «sí o sí», y el jugador también puede serlo."""
from fabula.models import creatures, portraits, premise
from fabula.models.characters import LOOKS, PRONOUNS, ROLE, Character
from fabula.models.world import (ONLY_HUMANS, RACE_RULE, age_rule, fantasy_rule, narrator_view, parse, player_line, race_rule,
                                 schema)
from tests.fakes import ARIA, WORLD_JSON, NamesClient, StoryClient, analysis, make, play


def test_cuentan_las_marcadas_y_las_que_nombra_en_su_idea():
    assert creatures.wanted({"criaturas": ["vampiros", "nada"]}) == ["vampiros"]
    found = creatures.wanted({"concepto": "Una historia de Hombres Lobo en un pueblo", "ideas": "un licántropo"})
    assert found == ["lobos"]
    assert creatures.wanted({"concepto": "un hombre que vende pan"}) == []
    assert creatures.rule({}) == "" and creatures.line({}) == ""
    rule = creatures.rule({"criaturas": ["hadas", "zombis"]})
    assert "hadas, zombis" in rule and "hierro" in rule and "debilidad" in rule
    assert "hadas" in creatures.line({"criaturas": ["hadas"]}) and "hadas" in premise.choices({"criaturas": ["hadas"]}, [], [])


def test_el_mundo_guarda_sus_reglas_y_el_narrador_las_recibe():
    assert "criaturas" in schema(False, beings=True)["properties"]
    assert "criaturas" not in schema(False)["properties"]
    world, _ = parse(WORLD_JSON | {"criaturas": "Los vampiros no cruzan el agua corriente."})
    assert world["criaturas"] == "Los vampiros no cruzan el agua corriente."
    assert "agua corriente" in narrator_view(world)
    assert parse(WORLD_JSON)[0]["criaturas"] == ""


def test_el_jugador_puede_ser_criatura():
    assert creatures.player({"criatura": "lobos"}) == "lobos" and creatures.player({"criatura": "humano"}) == ""
    # una escrita en «Otra» (Miguel, 9 dic): cuenta tal cual
    assert creatures.player({"criatura": "un orco"}) == "un orco" and "un orco" in player_line({"nombre": "Aria", "criatura": "un orco"})
    line = player_line({"nombre": "Aria", "criatura": "vampiros"})
    assert "un vampiro" in line and "no lo saben" in line
    assert "vampiro" not in player_line({"nombre": "Aria"})


def test_el_personaje_criatura_se_guarda(tmp_path):
    controller, _ = make(tmp_path, NamesClient([]))
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA | {"nombre": "", "quien": ""})
    story = controller.story(conv.id)
    story.save_setup(story.load_setup() | {"mundo": parse(WORLD_JSON)[0]})
    assert controller.save_protagonist(conv.id, "Aria", "ella", "ladrona", "", "", "fantasmas")
    assert story.load_setup()["criatura"] == "fantasmas"
    assert controller.save_protagonist(conv.id, "Aria", "ella", "ladrona", "", "", "orco")
    assert story.load_setup()["criatura"] == "orco"  # escrita en «Otra»: se guarda tal cual (Miguel, 9 dic)
    assert controller.save_protagonist(conv.id, "Aria", "ella", "ladrona", "", "", "")
    assert story.load_setup()["criatura"] == ""  # humano


def test_el_retrato_deja_ver_la_criatura():
    setup = {"generos": ["Fantasía oscura"], "intensidad": "media", "nombre": "Aria", "criatura": "lobos",
             "criaturas": ["vampiros"]}
    aria = Character("Aria", "ladrona", {LOOKS: "pelo negro", PRONOUNS: "ella"})
    assert "werewolves" in portraits.prompt(aria, setup)  # tú, aunque tu ficha no lo diga
    assert "werewolves" in portraits.short_prompt(aria, setup)
    conde = Character("Dragan", "un vampiro muy viejo", {LOOKS: "alto", ROLE: "rival"})
    assert "vampires" in portraits.prompt(conde, setup)
    vecino = Character("Bram", "un hombre que vende pan", {LOOKS: "alto"})
    assert "vampires" not in portraits.prompt(vecino, setup) and "werewolves" not in portraits.prompt(vecino, setup)


# --- «Criaturas sobrenaturales» en las reglas (9 dic): una casilla y cuáles pueden existir (todas por defecto); llega
# igual al crear el mundo, a cada turno y a los personajes nuevos ---

ALL = list(creatures.KINDS)


def test_todas_marcadas_no_cambian_nada():
    setup = {"sobrenatural": "sí", "sobrenatural_tipos": ALL}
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


def test_el_formulario_manda_todas_por_defecto():
    from fabula.views.web import StorySetup
    s = StorySetup()
    assert s.sobrenatural == "sí" and s.sobrenatural_tipos == ALL


def test_el_retrato_y_el_narrador_entienden_una_criatura_escrita():
    assert "a selkie" in creatures.look({}, "", "a selkie")
    assert "un gólem" in creatures.player_rule({"criatura": "un gólem"})
    assert creatures.clean("  Otra ") == "" and creatures.clean("Humano") == ""
