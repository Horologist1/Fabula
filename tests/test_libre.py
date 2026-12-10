"""La historia libre (libre.py, Miguel 10 dic): la misma partida de siempre (tirada con elementos, punto de partida y
conflicto) pero sin misiones; los elementos van entrando por el camino y la cierras cuando quieras."""
from fabula.models import elements, libre, offscreen, threads
from tests.fakes import ARIA, WORLD_JSON, WorldClient, analysis, make, play
from tests.test_tirada_elementos import CARDS, MADE


class FreeClient(WorldClient):
    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Diseñas el mundo" in messages[0].content:
            super().chat_json(messages, schema, temperature, max_tokens)
            return WORLD_JSON | {"elementos": MADE}
        if "Termina el capítulo" in messages[0].content:
            self.chapter_prompt = messages[0].content
            return {"repaso": "Aria busca a Maren; Orsk la evita.", "persigue": "averiguar quién sube la luz",
                    "cierto": ["El faro se llama la Garza", "Orsk es primo de Tieva"]}
        if "qué podría hacer" in messages[0].content:
            return {"sigue": "Voy a ver a Orsk", "travesura": "Toco la campana a medianoche",
                    "pasado": "Le cuento a Maren lo de mi gremio"}
        return super().chat_json(messages, schema, temperature, max_tokens)


def free_game(tmp_path, client=None):
    client = client or FreeClient([analysis()] * 60)
    controller, _ = make(tmp_path, client)
    client.controller = controller
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA | CARDS | {"duracion": "media", "libre": "sí"})
    controller.create_world(conv.id)
    return client, controller, conv, controller.story(conv.id)


def scene(client) -> str:
    return "".join(m.content for m in client.received)


def test_la_historia_libre_usa_la_tirada_normal_sin_misiones(tmp_path):
    client, controller, conv, story = free_game(tmp_path)
    # el mundo sale de la misma tirada con sus elementos, pero sin «misión N»
    assert "En elementos, para cada carta" in client.world_prompt and "misión 1" not in client.world_prompt
    assert "esta historia es libre, sin misiones" in client.world_prompt
    assert "marca cómo puede acabar la historia" in client.world_prompt
    setup, state = story.load_setup(), story.load_state()
    assert setup["mundo"]["mision"] == "" and not setup["mundo"].get("objetivo_final")
    assert controller._kinds(setup) == ["prologo", "despues"]
    # los cinco elementos de la tirada, todos en el juego libre, uno cada ELEMENT_EVERY turnos
    dealt = state["elementos"]
    assert [e["n"] for e in dealt] == [1, 2, 3, 4, 5] and {e["paso"] for e in dealt} == {1}
    assert [e["turno"] for e in dealt] == [i * libre.ELEMENT_EVERY for i in range(5)]
    assert next(e for e in dealt if e["nombre"] == "Orsk").get("rostro")
    assert state["cartas_pasos"][0] == {"carta": "La Estrella", "invertida": False}  # el prólogo, con el detonante
    assert "rumores" not in state and controller.sheets(conv.id)["libre"]
    hilos = threads.load(story.threads_path)[threads.OPEN]
    assert "conseguir aceite" in hilos[0]  # el gancho del arranque, como hilo: no se olvida


def test_los_elementos_entran_uno_a_uno_sin_mision(tmp_path):
    client, controller, conv, story = free_game(tmp_path)
    setup, state = story.load_setup(), story.load_state()
    now = state | {"paso": 1, "turno": 0, "inicio_paso": 1}
    line = controller._step_line(setup, now)
    assert "Historia libre: no hay misión" in line and "Entra ahora en la historia Maren" in line
    assert "misión" not in line.partition("Entra ahora")[2]
    assert "Orsk" not in line  # el segundo aún no ha llegado
    assert controller._to_tell(now)[0] == "elemento:carta1"
    key, _, forced = controller._force_tell(setup, now)
    assert key == "elemento:carta1" and "no le empujes" in forced
    later = now | {"turno": libre.ELEMENT_EVERY, "contado": ["elemento:carta1"]}
    line = controller._step_line(setup, later)
    assert "Maren" not in line and "Ahora Orsk, uno de los rostros, toma su papel" in line
    # en «Tu tirada»: jugadas las que ya han entrado; ahora, la que está entrando
    view = controller._played_spread(setup, later, False)
    assert view["jugadas"][0] == 1 and 3 not in view["jugadas"]
    assert [c["n"] for c in view["cartas"]][:2] == [1, 2]


def test_jugar_capitulo_amenaza_y_cerrar_la_historia(tmp_path):
    client, controller, conv, story = free_game(tmp_path)
    assert not controller.close_story(conv.id)  # aún en el prólogo
    play(controller, conv.id, "Empiezo")  # prólogo
    assert "Misión:" not in scene(client)
    state = story.load_state()
    assert state["paso"] == 1 and not state.get("fin_aventura")
    assert controller._progress_view(story.load_setup(), state) is None
    play(controller, conv.id, "Miro alrededor")
    assert "Entra ahora en la historia Maren" in scene(client)
    assert controller.hint_ready(conv.id) and controller.hint(conv.id)["ideas"][1] == "Toco la campana a medianoche"

    for i in range(libre.CHAPTER_TURNS + libre.CHAPTER_WAIT):
        if (out := play(controller, conv.id, f"Sigo {i}")).get("tejer"):
            break
    assert out["tejer"]
    woven = controller.weave(conv.id)
    state = story.load_state()
    assert state["capitulo"] == 1 and "tejer" not in state and state["objetivo"] == "Averiguar quién sube la luz"
    assert woven["mensajes"][0]["content"].startswith("**Fin del capítulo 1**")
    assert state["cierto"] == ["El faro se llama la Garza", "Orsk es primo de Tieva"]
    assert state["amenaza"] >= 1  # lo que acecha se acerca con cada capítulo
    assert "rumores" not in client.chapter_prompt
    play(controller, conv.id, "Voy al faro")
    assert "Repaso del capítulo anterior" in scene(client) and "Ya es cierto en esta historia" in scene(client)

    # al tope, lo que acecha estalla (una vez) y vuelve a empezar
    state = story.load_state()
    story.save_state(state | {"estalla": True, "amenaza": offscreen.THREAT_SLOTS})
    play(controller, conv.id, "Espero")
    assert "lo que acechaba estalla" in scene(client)
    state = story.load_state()
    assert "estalla" not in state and state["amenaza"] == 0

    assert controller.close_story(conv.id) and not controller.close_story(conv.id)
    play(controller, conv.id, "Voy a por Orsk")
    assert "Este turno empieza el desenlace" in scene(client)
    play(controller, conv.id, "Le planto cara")
    climax = scene(client)
    assert "Clímax del cierre" in climax and "Cómo puede acabar" in climax and "la campana o Nela" in climax
    state = story.load_state()
    assert state["final"] == "epilogo" and "cierre" not in state
    play(controller, conv.id, "Me despido")
    assert "epílogo" in scene(client) and story.load_state()["terminada"]


def test_el_dilema_de_la_trama_llega_una_vez_por_capitulo(tmp_path):
    client, controller, conv, story = free_game(tmp_path)
    setup = story.load_setup()
    half = libre.CHAPTER_TURNS // 2
    state = story.load_state() | {"paso": 1, "turno": half, "capitulo_turno": 0}
    assert controller._dilemma_turn(setup, state)
    assert not controller._dilemma_turn(setup, state | {"turno": 1})
    assert controller.dilemma_key(setup, state | {"capitulo": 2}) == [1, 1, 2]
    assert elements.tell_key(state["elementos"][0]) == "elemento:carta1"
