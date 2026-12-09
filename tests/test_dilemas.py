"""Cada trama con su dilema y sus plazos (Miguel, 9 dic: «no quiero que haya subsistemas condicionales; quiero que la
estructura funcione en cualquier escena»). Antes solo Supervivencia tenía una decisión dura por misión."""
from fabula.models import plots
from fabula.models.steps import _steps

WORLD = {"nombre": "x", "ubicacion": "un pueblo", "objetivo": "salir", "motivo": "m", "mision": "encontrar algo",
         "rostro_mision": "Bram", "amenaza_vigente": "a", "amenaza_acecho": "b", "comienzo": "grupo", "rostros": [],
         "localizaciones": ["Pozo: viejo | Objetivo: sacar agua"]}


def test_todas_las_tramas_tienen_dilema_y_cuatro_plazos():
    for name, plot in plots.PLOTS.items():
        assert plot["dilema"].endswith(".") and "protagonista" in plot["dilema"], name
        assert len(plot["plazos"]) == 4 and all(p for p in plot["plazos"]), name
    assert "dilema" in plots.SHAPE and "plazos" in plots.SHAPE  # las tramas libres también los inventan


def test_cada_mision_lleva_el_dilema_de_su_trama():
    for name in ("misterio", "intriga", "supervivencia"):
        guides = [g for _, g, kind in _steps(WORLD, "Aria", "", [name], [], "") if kind == "mision"][1:]  # la primera solo plantea la misión
        assert guides and all("Una vez en esta parte, " + plots.PLOTS[name]["dilema"] in g for g in guides), name


def test_el_plazo_de_cada_mision_sale_de_su_trama(tmp_path):
    from tests.fakes import ARIA, WorldClient, analysis, make, play
    client = WorldClient([analysis()] * 3)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"generos": ["Intriga política"], "interes": ""})
    controller.create_world(conv.id)
    play(controller, conv.id, "prólogo")
    state = controller.story(conv.id).load_state()
    main = plots.main(controller.story(conv.id).load_setup())
    assert main["plazos"] == plots.PLOTS["intriga"]["plazos"] and state["plazo"]["texto"] in main["plazos"]
