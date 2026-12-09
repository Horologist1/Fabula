"""Nueva estructura de la tirada (Miguel, 9 dic): cada carta se convierte en un elemento de la historia, que debuta en
su misión, entra en el plan del esqueleto y el juego lleva la cuenta de los que faltan."""
from fabula.models import elements, omens, spine
from tests.fakes import ARIA, WORLD_JSON, WorldClient, analysis, make

CARDS = {"carta_1": "La Estrella", "carta_2": "El Emperador, invertida", "carta_3": "El Ermitaño",
         "carta_4": "Ocho de Bastos, invertida", "carta_5": "Los Enamorados, invertida"}
MADE = {"acto1": {"tipo": "persona", "nombre": "Maren", "que_es": "curandera que conoce los pasos de montaña"},
        "t2": {"tipo": "persona", "nombre": "Orsk", "que_es": "cobra la luz cada vez más cara"},
        "acto2": {"tipo": "lugar", "nombre": "la ermita del glaciar", "que_es": "donde se aprende a cruzar de noche"},
        "t4": {"tipo": "suceso", "nombre": "el deshielo", "que_es": "en ocho días cierra el paso"},
        "t5": {"tipo": "dilema", "nombre": "la campana o Nela", "que_es": "salvar el valle o a quien quieres"}}


class ElementsClient(WorldClient):
    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Diseñas el mundo" in messages[0].content:
            super().chat_json(messages, schema, temperature, max_tokens)
            return WORLD_JSON | {"elementos": MADE}
        return super().chat_json(messages, schema, temperature, max_tokens)


def _world(tmp_path, extra=None):
    client = ElementsClient([analysis()] * 20)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | CARDS | {"duracion": "media"} | (extra or {}))
    controller.create_world(conv.id)
    return client, controller, conv, controller.story(conv.id)


def test_los_huecos_se_llaman_por_su_pieza_de_historia():
    names = {d: [n for n, _ in omens.SPREADS[d]] for d in omens.SPREADS}
    # anidadas (Miguel, 9 dic): la corta y la media son trozos de la larga, con los mismos nombres
    assert names["corta"] == ["El detonante", "El antagonista", "El desenlace"]
    assert names["media"] == ["El detonante", "El antagonista", "El secreto", "La promesa", "El desenlace"]
    assert names["larga"][2] == "El secreto" and names["larga"][-1] == "El desenlace"
    assert all(len(omens.SLOT_TYPES[d]) == len(omens.SPREADS[d]) for d in omens.SPREADS)


def test_cada_carta_se_convierte_en_un_elemento_que_debuta_en_su_mision(tmp_path):
    client, controller, conv, story = _world(tmp_path)
    assert "En elementos, para cada carta" in client.world_prompt and "elementos" in client.world_schema["properties"]
    # la orientación matiza el hueco (auditoría, 9 dic): el antagonista invertido es más duro, no «en contra»
    assert "un enemigo duro, sin escrúpulos" in client.world_prompt and "(invertida)" in client.world_prompt
    assert "da forma al objetivo final" in client.world_prompt.split("- t5")[1].split("\n")[0]  # la última carta
    setup, state = story.load_setup(), story.load_state()
    assert [e["nombre"] for e in setup["mundo"]["elementos"]] == [m["nombre"] for m in MADE.values()]
    dealt = state["elementos"]
    assert [e["n"] for e in dealt] == [1, 2, 3, 4, 5] and all(e["clave"] == elements.STORY for e in dealt)
    kinds = controller._kinds(setup)
    missions = [i for i, k in enumerate(kinds) if k == "mision"]
    assert [e["paso"] for e in dealt] == missions  # la carta N debuta en la misión N
    assert next(e for e in dealt if e["nombre"] == "Orsk").get("rostro")  # una persona que es un rostro
    climax = kinds.index("climax")  # el clímax vuelve a leer la carta final, no una al azar
    assert state["cartas_pasos"][climax] == {"carta": "Los Enamorados", "invertida": True}
    assert "Maren: curandera" in "\n".join(setup["mundo"]["tirada"])  # la lectura de la carta es su elemento


def test_el_narrador_recibe_el_elemento_y_el_juego_empuja_los_que_faltan(tmp_path):
    _, controller, conv, story = _world(tmp_path)
    setup, state = story.load_setup(), story.load_state()
    kinds = controller._kinds(setup)
    missions = [i for i, k in enumerate(kinds) if k == "mision"]
    first = controller._step_line(setup, state | {"paso": missions[0]})
    assert "Entra en esta misión Maren (persona: curandera" in first and "el detonante" in first
    second = controller._step_line(setup, state | {"paso": missions[1], "contado": ["elemento:carta1"]})
    assert "Orsk, uno de los rostros, toma su papel" in second and "un enemigo duro" in second
    assert "Aún no ha salido" not in second
    # Maren no salió en su misión: entra en la siguiente con prioridad, y se exige desde el primer turno
    late = state | {"paso": missions[1], "contado": [], "turno": 0, "inicio_paso": 1}
    assert "Aún no ha salido Maren" in controller._step_line(setup, late)
    assert controller._to_tell(late)[0] == "elemento:carta1" and controller._force_tell(setup, late)[0]
    # en «Tu tirada», el elemento se destapa cuando el relato ya lo ha sacado
    view = controller._played_spread(setup, state | {"paso": missions[1]}, False)
    assert view["cartas"][0]["elemento"] == ""
    view = controller._played_spread(setup, state | {"paso": missions[1], "contado": ["elemento:carta1"]}, False)
    assert view["cartas"][0]["elemento"] == "Maren"
    assert elements.reveal_line(state["elementos"][0]).startswith("**Tu carta 1 (El detonante) es Maren**")


def test_lo_que_marca_el_jugador_ocupa_un_hueco_y_el_esqueleto_hace_el_plan(tmp_path):
    client, controller, conv, story = _world(tmp_path, {"elementos": ["Un mentor"]})
    assert "tiene que ser un mentor" in client.world_prompt
    drawn = controller.draw_story(CARDS | {"duracion": "media", "elementos": ["Un mentor"]}, draw=False)
    assert [c["elemento"] for c in drawn["tirada"]].count("Un mentor") == 1
    assert [c["elemento"] for c in drawn["tirada"]].count("") == 4  # las demás las inventa la IA con el mundo
    setup = story.load_setup()
    lines = controller._spine_missions(setup)
    assert len(lines) == 5 and lines[1].startswith("Misión 2 (parte 1), el antagonista: Orsk")
    sp = spine.parse({"hitos": ["a", "b"], "plan": [f"plan {i}" for i in range(1, 6)]}, 2, "", 5)
    assert omens.mission_lines(setup, 3, 2, sp["plan"])[0] == (
        "la promesa: entra el deshielo (suceso: en ocho días cierra el paso), la recompensa es engañosa o tiene trampa; plan: plan 4")
