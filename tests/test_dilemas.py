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


def test_cada_trama_tiene_su_escena_y_su_eco():
    from fabula.controllers.turn_prompt import TurnPrompt
    heist, mystery = {"trama": ["golpe"]}, {"trama": ["misterio"]}
    assert TurnPrompt._core_scene(heist, "rol", "Repasamos el plan con Nela") and not TurnPrompt._core_scene(heist, "rol", "Hola")
    assert TurnPrompt._core_scene(mystery, "rol", "¿Dónde estabas anoche?")
    assert TurnPrompt._core_scene({"trama": ["intriga"]}, "rol", "Hola")  # en la intriga, toda charla
    assert not TurnPrompt._core_scene({"trama": ["aventura"]}, "rol", "Repasamos el plan")
    assert not TurnPrompt._core_scene(heist, "tension", "Repasamos el plan")
    for name, plot in plots.PLOTS.items():
        assert plot["eco"], name
    assert "eco" in plots.SHAPE and not plots.OPTIONAL & set(plots.SHAPE)


def test_lo_que_acecha_avanza_al_ritmo_de_su_trama():
    from fabula.models import offscreen
    assert plots.PLOTS["terror"]["amenaza"] == plots.PLOTS["supervivencia"]["amenaza"] == "rapida"
    assert [offscreen.pace("rapida", i) for i in range(3)] == [2, 2, 2]
    assert [offscreen.pace("lenta", i) for i in range(4)] == [1, 0, 1, 0]
    assert offscreen.pace("", 5) == 1


def test_el_rostro_de_la_trama_se_mueve_una_vez_si_y_otra_no():
    from fabula.models import offscreen
    faces = ["Ada", "Bruno", "Cira"]
    assert offscreen.pick_mover(faces, [], [], "Cira") == "Cira"
    assert offscreen.pick_mover(faces, [], [{"nombre": "Cira"}], "Cira") == "Ada"
    assert offscreen.pick_mover(faces, ["Cira"], [], "Cira") == "Ada"  # si está en escena, no
    line = offscreen.narrator_line({"nombre": "Cira", "invertida": False, "como": "se protege, borra pistas o te busca"})
    assert "Cira ha dado un paso en sus planes (se protege, borra pistas o te busca): le sale bien" in line


def test_las_decisiones_vuelven_con_el_tono_de_la_trama():
    from fabula.models import decisions
    line = decisions.narrator_line({"texto": "mentiste al consejo", "invertida": True}, plots.PLOTS["intriga"]["eco"])
    assert line.endswith("En esta historia suele volver como un favor que alguien viene a cobrar.")
    assert "suele volver" not in decisions.narrator_line({"texto": "x", "invertida": False})
