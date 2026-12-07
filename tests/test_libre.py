"""El modo libre (rumors.py): sin misión ni final; la tirada son rumores y cada pocos turnos se cierra un capítulo."""
from fabula.models import rumors, threads
from tests.test_chat import ARIA, WORLD_JSON, WorldClient, analysis, make, play

READINGS = ["Un barco llega sin tripulación — lo sabe Orsk", "Pagan oro por subir a la Abadía — lo sabe Tieva",
            "Alguien deja velas encendidas en las tumbas"]


class FreeClient(WorldClient):
    def stream_chat(self, messages):  # el narrador habla del primer rumor (si no, no cuenta: rumors.touches)
        self.received = messages
        yield "El barco llega sin tripulación al muelle."

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Diseñas el mundo" in messages[0].content:
            data = super().chat_json(messages, schema, temperature, max_tokens)
            keys = list(schema["properties"]["lecturas"]["properties"])
            return data | {"lecturas": dict(zip(keys, READINGS))}
        if "Termina el capítulo" in messages[0].content:
            self.chapter_prompt = messages[0].content
            return {"repaso": "Aria busca al dueño del barco; Orsk la evita.", "persigue": "averiguar de quién es el barco",
                    "rumores": [{"texto": "El campanero ha vuelto a tocar a muerto", "quien": "Bram"},
                                {"texto": "Otro rumor que no cabe", "quien": ""}]}
        return super().chat_json(messages, schema, temperature, max_tokens)


def test_modo_libre_rumores_y_capitulos(tmp_path):
    client = FreeClient([analysis(), analysis(presentes=[{"nombre": "Orsk"}])] + [analysis()] * 20)
    controller, store = make(tmp_path, client)
    client.controller = controller
    conv = controller.create()
    cards = controller.draw_story({"duracion": "corta"})["cartas"]
    assert controller.start_story(conv.id, ARIA | cards | {"duracion": "corta", "libre": "sí", "elementos_modo": "tirada"})
    result = controller.create_world(conv.id)
    assert "Modo libre" in client.world_prompt and "(misión 1" not in client.world_prompt
    story = controller.story(conv.id)
    setup, state = story.load_setup(), story.load_state()
    # sin misión, meta ni pasos: prólogo y juego libre
    assert setup["mundo"]["mision"] == "" and not setup["mundo"].get("objetivo_final")
    assert controller._kinds(setup) == ["prologo", "despues"] and state["elementos"] == []
    assert [r["quien"] for r in state["rumores"]] == ["Orsk", "Tieva", ""]
    assert [r["texto"] for r in result["mundo"]["rumores"]][0] == "Un barco llega sin tripulación"
    hilos = threads.load(story.threads_path)[threads.OPEN]
    assert "conseguir aceite" in hilos[0]  # el gancho del arranque, como hilo: no se olvida
    assert hilos[1].endswith("Rumor: Un barco llega sin tripulación (lo sabe Orsk).")
    # sin oírlos aún, los rumores son un secreto: ni en el panel ni entre los hilos del Diario (Miguel)
    sheets = controller.sheets(conv.id)
    assert sheets["rumores"] == [] and not any("Rumor:" in h["texto"] for h in sheets["diario"]["hilos"])
    assert [r["oido"] for r in controller.sheets(conv.id, spoilers=True)["rumores"]] == [False] * 3

    play(controller, conv.id, "Empiezo")  # prólogo
    narrated = client.received[-3].content + client.received[-2].content
    assert "Misión:" not in "".join(m.content for m in client.received) and "Rumbo:" not in narrated
    state = story.load_state()
    assert state["paso"] == 1 and not state.get("fin_aventura")
    out = play(controller, conv.id, "Busco a Orsk en el muelle")  # el rumor llega a la historia y das con quien sabe
    assert "que llegue a oídos del protagonista" in "".join(m.content for m in client.received)
    assert any("Has dado con quien sabe más" in m["content"] for m in out["messages"])
    assert story.load_state()["rumores"][0]["estado"] == rumors.TASK
    assert controller._progress_view(setup, story.load_state()) is None
    assert controller.sheets(conv.id)["libre"] and controller.sheets(conv.id)["rumores"][0]["estado"] == "encargo"

    for i in range(rumors.CHAPTER_TURNS - 2 + rumors.CHAPTER_WAIT):  # espera a que cambie lo que persigues
        out = play(controller, conv.id, f"Sigo {i}")
        if out.get("tejer"):
            break
    assert out["tejer"] and i >= rumors.CHAPTER_TURNS - 3
    woven = controller.weave(conv.id)
    state = story.load_state()
    assert state["capitulo"] == 1 and "tejer" not in state and state["objetivo"] == "Averiguar de quién es el barco"
    assert woven["mensajes"][0]["content"].startswith("**Fin del capítulo 1**")
    assert len(rumors.live(state)) == rumors.MAX_ACTIVE  # 3 + 1: el segundo ya no cabe
    assert "Un barco llega sin tripulación" in client.chapter_prompt  # los que ya corren, para no repetirlos
    play(controller, conv.id, "Voy a la Abadía")
    scene = "".join(m.content for m in client.received)
    assert "Repaso del capítulo anterior" in scene and "Lo que persigue ahora el protagonista" in scene


class IdeasClient(FreeClient):
    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "qué podría hacer" in messages[0].content:
            return {"sigue": "Voy al muelle a ver el barco", "travesura": "Toco la campana a medianoche",
                    "pasado": "Le cuento a Orsk lo de mi hermano"}
        if "Termina el capítulo" in messages[0].content:
            data = super().chat_json(messages, schema, temperature, max_tokens)
            self.canon_prompt = messages[0].content
            return data | {"cierto": ["El barco se llama la Garza", "Orsk es primo de Tieva"]}
        return super().chat_json(messages, schema, temperature, max_tokens)


def free_game(tmp_path, client):
    controller, store = make(tmp_path, client)
    client.controller = controller
    conv = controller.create()
    cards = controller.draw_story({"duracion": "corta"})["cartas"]
    controller.start_story(conv.id, ARIA | cards | {"duracion": "corta", "libre": "sí", "elementos_modo": "tirada"})
    controller.create_world(conv.id)
    return controller, conv, controller.story(conv.id)


def test_lo_que_es_cierto_ideas_y_cerrar_la_historia(tmp_path):
    client = IdeasClient([analysis()] * 30)
    controller, conv, story = free_game(tmp_path, client)
    assert not controller.close_story(conv.id)  # aún en el prólogo
    play(controller, conv.id, "Empiezo")
    assert controller.hint_ready(conv.id)  # «¿Qué podría hacer?», siempre en el modo libre
    assert controller.hint(conv.id)["ideas"][1] == "Toco la campana a medianoche"
    for i in range(rumors.CHAPTER_TURNS - 1 + rumors.CHAPTER_WAIT):
        if play(controller, conv.id, f"Sigo {i}").get("tejer"):
            break
    controller.weave(conv.id)
    state = story.load_state()
    assert state["cierto"] == ["El barco se llama la Garza", "Orsk es primo de Tieva"]
    # el jugador corrige: lo suyo manda, y lo que ya era cierto se queda en el siguiente capítulo
    diary = controller.diary_action(conv.id, "cierto", 0, "corregir", "El barco se llama la Grulla")
    assert diary["cierto"][0]["texto"] == "El barco se llama la Grulla"
    assert rumors.merge_canon(["El barco se llama la Grulla"], ["el barco se llama la grulla", "Nuevo"]) == [
        "El barco se llama la Grulla", "Nuevo"]
    play(controller, conv.id, "Pregunto por el barco")
    assert "Ya es cierto en esta historia (no lo contradigas): El barco se llama la Grulla." in "".join(
        m.content for m in client.received)

    assert controller.close_story(conv.id) and not controller.close_story(conv.id)
    play(controller, conv.id, "Voy a por Orsk")
    assert "Este turno empieza el desenlace" in "".join(m.content for m in client.received)
    play(controller, conv.id, "Le planto cara")
    assert "Clímax del cierre" in "".join(m.content for m in client.received)
    state = story.load_state()
    assert state["final"] == "epilogo" and "cierre" not in state
    play(controller, conv.id, "Me despido")
    assert "epílogo" in "".join(m.content for m in client.received) and story.load_state()["terminada"]
