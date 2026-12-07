"""La aventura en tres actos (9Qs), su duración, la tensión de cada trama y el registro por partes."""
from fabula.models import plots
from fabula.models.story import Story
from fabula.models.world import (DURATIONS, first_places, mission_faces, parse, places_rule)
from fabula.models.steps import adventure_kinds, adventure_steps
from tests.test_chat import ARIA, WORLD_JSON, StoryClient, make


def world():
    w, _ = parse(WORLD_JSON)
    return w


def test_cada_duracion_tiene_sus_misiones_y_los_sucesos_en_su_sitio():
    for duration, acts in DURATIONS.items():
        kinds = adventure_kinds(world(), duration)
        assert kinds.count("mision") == sum(acts)
        assert kinds[0] == "prologo" and kinds[-2:] == ["climax", "despues"]
        assert kinds.count("suceso") == 3  # el enlace (Q3), la revelación (Q5) y la crisis (Q6)
    # las partidas de antes de las 9Qs siguen con su aventura clásica
    places = len(world()["localizaciones"])
    assert adventure_kinds(world(), "") == ["prologo"] + ["mision"] * (1 + places) + ["suceso", "climax", "despues"]


def test_los_rostros_se_turnan_y_la_ultima_mision_es_del_adversario():
    assert mission_faces("corta") == ["rostro_cambia", "rostro_acecho", "rostro_aprovecha"]
    assert mission_faces("larga")[-1] == "rostro_aprovecha" and len(set(mission_faces("larga"))) == 3
    assert first_places({"duracion": "corta"}) == 1 and first_places({}) == 3
    roles = plots.PLOTS["romance"]["roles"]
    rule = places_rule({"duracion": "media", "trama": ["romance"]}, 2, roles)
    assert roles["rostro_cambia"] in rule and roles["rostro_acecho"] in rule


def test_las_misiones_sin_preparar_se_improvisan_y_la_primera_propone_la_mision():
    one_place = world() | {"localizaciones": world()["localizaciones"][:1]}
    steps = adventure_steps(one_place, "Aria", "", ["aventura"], [], "corta")
    titles = [t for t, _ in steps]
    assert titles[2] == plots.PLOTS["aventura"]["enlace"][0]
    first = steps[1][1]
    assert "proponga o provoque la misión" in first and "extraño" not in first  # lo añade el narrador al llegar
    assert "Misión 2" in titles  # el acto II aún no tiene lugar: se prepara al llegar


def test_en_romance_la_tension_es_emocional_y_una_prueba_con_la_tension_al_tope_no_complica(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    setup = ARIA | {"mundo": world(), "trama": ["romance"], "duracion": "corta", "ritmo": "tranquilo"}
    controller.rng.random = lambda: 0.0
    assert controller._pulse(setup, {"paso": 1}) == "respiro"  # tranquilo: cada misión arranca con un respiro
    assert controller._pulse(setup, {"paso": 1, "turnos_en_paso": 1}) == "tension"
    assert controller._pulse(setup, {"paso": 1, "prueba": {"resultado": "fallo"}, "pulso": ["tension", 1]}) == "prueba_suave"
    assert controller._pulse(setup, {"paso": 1, "prueba": {"resultado": "fallo"}}) == ""
    assert controller._pulse(setup, {"paso": 2}) == ""  # el enlace (Q3) trae su propio pulso
    assert "nada de peligro físico" in plots.PLOTS["romance"]["tension"]


def test_cada_paso_terminado_queda_en_el_registro_y_lo_recibe_el_narrador(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    story = Story(tmp_path / "p")
    story.add_chronicle("(Turno 1) Aria conoce a Brenn.")
    story.add_chronicle("(Turno 2) Aria consigue la llave.")
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    kinds, steps = controller._kinds(setup), controller._steps(setup)
    controller._log_step(story, {"inicio_paso": 2}, setup, steps, kinds, 1, 2)
    assert story.load_log()[-1] == f"- Acto I · {steps[1][0]}: Aria consigue la llave."
    assert "Aria consigue la llave" in controller._log_message(story).content


def test_al_llegar_al_enlace_se_preparan_las_misiones_del_acto_siguiente(tmp_path):
    class MissionsClient(StoryClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.prompt = messages[0].content
            return {"localizaciones": [{"nombre": "Faro Roto", "descripcion": "sal y viento", "objetivo": "encender el faro"}]}

    client = MissionsClient([])
    controller, _ = make(tmp_path, client)
    story = Story(tmp_path / "p")
    setup = ARIA | {"mundo": world() | {"localizaciones": world()["localizaciones"][:1]}, "duracion": "corta"}
    story.save_setup(setup)
    setup = controller._prepare_missions(story, setup, 2)  # paso 2: el enlace; detrás, la misión 2
    assert setup["mundo"]["localizaciones"][1].startswith("Faro Roto")
    assert story.load_setup()["mundo"]["localizaciones"][1].startswith("Faro Roto")
    assert "llevar la lucha al adversario" in client.prompt
    assert controller._steps(setup)[3][0] == "Faro Roto"


def test_los_grandes_momentos_se_escriben_al_llegar_con_lo_vivido(tmp_path):
    class EventClient(StoryClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.prompt, self.schema = messages[0].content, schema
            return {"localizaciones": [], "momento": "Brenn, a quien Aria salvó en el faro, la traiciona en el puerto."}

    client = EventClient([])
    controller, _ = make(tmp_path, client)
    story = Story(tmp_path / "p")
    story.add_chronicle("(Turno 3) Aria salva a Brenn en el faro.")
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    story.save_setup(setup)
    kinds = controller._kinds(setup)
    climax = kinds.index("climax")
    state = {"paso": climax}
    controller._prepare_missions(story, setup, climax, state)
    assert "Aria salva a Brenn" in client.prompt and "momento" in client.schema["properties"]
    assert controller._steps(setup)[climax][0] in client.prompt  # la plantilla del clímax, como intención
    assert state["momentos"][str(climax)].startswith("Brenn")
    assert "En esta historia, ocurre así: Brenn" in controller._step_line(setup, state)


def test_el_objetivo_final_se_fija_con_el_mundo_y_guia_el_climax():
    from fabula.models.world import narrator_view, schema
    from tests.test_chat import WORLD_JSON
    assert "objetivo_final" in schema(False)["required"]
    w, _ = parse(WORLD_JSON | {"objetivo_final": "Recuperar el sello antes de la boda del regente."})
    assert w["objetivo_final"].startswith("Recuperar el sello")
    assert "Recuperar el sello" in narrator_view(w)
    kinds = adventure_kinds(w, "corta")
    climax = adventure_steps(w, "Aria", "", ["aventura"], [], "corta")[kinds.index("climax")][1]
    assert "Lo que está en juego: Recuperar el sello" in climax
    assert "objetivo final" not in narrator_view(world()).lower()  # partidas de antes: sin objetivo final, como siempre
