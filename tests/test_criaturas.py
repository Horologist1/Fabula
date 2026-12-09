"""Criaturas (vampiros, hombres lobo…): tercer grupo de «sí o sí», y el jugador también puede serlo."""
from fabula.models import creatures, portraits, premise
from fabula.models.characters import LOOKS, PRONOUNS, ROLE, Character
from fabula.models.world import narrator_view, parse, player_line, schema
from tests.fakes import ARIA, WORLD_JSON, NamesClient, make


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
