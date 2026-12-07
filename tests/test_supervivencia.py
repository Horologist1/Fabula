"""Supervivencia, versión simple (Miguel, 7 dic): provisiones de 0 a 5, una decisión dura por misión, el
postapocalíptico con más textura y, a veces, empezar solo (sin que nadie traiga la misión al momento)."""
from fabula.controllers.chat import ChatController
from fabula.models import plots, supplies
from fabula.models.steps import _steps, alone_start
from fabula.models.world import setting_turn
from tests.test_chat import ARIA, WorldClient, analysis, make, play

SURVIVAL = {"generos": ["Supervivencia"], "interes": "", "ambientacion": ["Postapocalíptico"]}


def test_las_provisiones_bajan_suben_y_a_cero_pasan_factura():
    state = {}
    assert supplies.level(state) == supplies.START
    assert supplies.gain(state, ["una lata de conservas"]) and supplies.level(state) == 4
    assert not supplies.gain(state, ["una llave oxidada"])
    for _ in range(4):
        assert not supplies.spend(state)
    assert supplies.level(state) == 0 and supplies.spend(state)  # ya no quedaba: hambre y sed
    assert "no os queda nada" in supplies.narrator_line(state) and supplies.view(state).startswith("○○○○○")
    setup = {"mecanicas": "sí", "muerte": "no", "intensidad": "media"}
    out = ChatController._spend_supplies(setup, state, 7)
    assert "Hambre y sed" in out[0][1]
    assert any(e and e["texto"] == "hambre y sed" for e in state["consecuencias"])
    assert ChatController._spend_supplies(setup | {"mecanicas": "no"}, {"provisiones": 0}, 7)[0][1].endswith("nada")


def test_solo_en_supervivencia_y_no_en_el_modo_libre():
    assert supplies.active({"trama": ["supervivencia"]})
    assert not supplies.active({"trama": ["aventura", "supervivencia"]})
    assert not supplies.active({"trama": ["supervivencia"], "libre": "sí"})


def test_empezar_solo_la_mision_sale_de_la_situacion():
    main = plots.PLOTS["supervivencia"]
    assert alone_start({"comienzo": "solo"}, plots.PLOTS["aventura"])
    assert alone_start({"comienzo": "accion"}, main) and not alone_start({"comienzo": "accion"}, plots.PLOTS["aventura"])
    assert not alone_start({"comienzo": "grupo"}, main)
    world = {"nombre": "x", "ubicacion": "un sótano", "objetivo": "salir", "motivo": "el agua sube", "mision": "encontrar agua",
             "rostro_mision": "Bram", "amenaza_vigente": "falta agua", "amenaza_acecho": "la tormenta",
             "comienzo": "solo", "rostros": [], "localizaciones": ["Pozo: viejo | Objetivo: sacar agua"]}
    guides = [g for _, g, _ in _steps(world, "Aria", "", ["supervivencia"], [], "")]
    assert "sin que nadie la traiga" in guides[1] and "no de inmediato" in guides[1]
    assert "no llega para todos" in guides[2]  # una decisión dura en cada misión
    world["comienzo"] = "grupo"
    assert "entre en escena y proponga" in _steps(world, "Aria", "", ["supervivencia"], [], "")[1][1]


def test_el_postapocaliptico_tiene_trueque_y_restos_del_mundo_de_antes():
    look = setting_turn({"ambientacion": ["Postapocalíptico"]})
    assert "trueque" in look and "mundo de antes" in look and "tormentas" in look


def test_en_partida_las_provisiones_llegan_al_narrador_y_a_la_ficha(tmp_path):
    client = WorldClient([analysis()] * 4)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | SURVIVAL)
    controller.create_world(conv.id)
    assert controller.story(conv.id).load_setup()["trama"][0] == "supervivencia"
    play(controller, conv.id, "prólogo")
    assert "Provisiones: vais justos" in "\n".join(m.content for m in client.received)
    assert controller.sheets(conv.id)["protagonista"]["provisiones"].startswith("●●●○○")


def test_buscar_a_otros_es_un_tipo_de_supervivencia():
    from fabula.models import plot_types
    assert plot_types.best(plot_types.TYPES["supervivencia"], "busco un asentamiento para no estar solo") == "otros"
    assert "no seguir solo" in plot_types.TYPES["supervivencia"]["otros"]["meta"]


def test_el_mundo_dice_que_lo_llevo_a_esta_situacion():
    from fabula.models import world
    assert world.needs_cause({"trama": ["supervivencia"]})
    assert world.needs_cause({"trama": ["aventura"], "ambientacion": ["Postapocalíptico"]})
    assert not world.needs_cause({"trama": ["aventura"], "ambientacion": ["Fantasía"]})
    assert "causa" in world.schema(False, (), True)["required"]
    assert "causa" not in world.schema(False)["properties"]
    view = world.narrator_view({"nombre": "Yermo", "situacion": "s", "amenaza_vigente": "a", "amenaza_acecho": "b",
                                "estilo_nombres": "e", "secreto": "x", "causa": "una guerra de drones"})
    assert "Qué llevó a esta situación: una guerra de drones" in view


def test_la_causa_se_pide_y_se_guarda(tmp_path):
    client = WorldClient([analysis()] * 2)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | SURVIVAL)
    controller.create_world(conv.id)
    assert "- causa: qué llevó al mundo" in client.world_prompt and "causa" in client.world_schema["required"]
    assert "causa" in controller.story(conv.id).load_setup()["mundo"]  # se guarda (vacía si la IA no la da)
