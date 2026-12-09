from fabula.controllers.chat import ChatController
from fabula.controllers.turn_prompt import PULSE
from fabula.models.conversation import Conversation, Message
from fabula.models.conversation_store import ConversationStore
from fabula.models.tarot import label
from fabula.models.plots import PLOTS


class FakeClient:
    """Sustituye a OllamaClient: no necesita Ollama encendido. Guarda lo que recibió."""
    model = "fake:7b"


    def __init__(self):
        self.received = None

    def stream_chat(self, messages):
        self.received = messages
        yield from ["ho", "la"]


class BrokenClient:
    model = "fake:7b"

    def stream_chat(self, messages):
        raise OSError("connection refused")
        yield  # convierte la función en generador


def make(tmp_path, client=None):
    store = ConversationStore(tmp_path / "test.db", "eres un narrador")
    return ChatController(client or FakeClient(), store, max_context_tokens=8192, stories_dir=tmp_path / "partidas"), store


def test_send_guarda_pregunta_respuesta_y_titulo(tmp_path):
    controller, store = make(tmp_path)
    conv = controller.create()
    out = "".join(controller.send(conv.id, "¿Qué es una clase?"))
    assert out == "hola"
    saved = store.get(conv.id)
    assert [(m.role, m.content) for m in saved.messages] == [("user", "¿Qué es una clase?"), ("assistant", "hola")]
    assert saved.title == "¿Qué es una clase?"


def test_el_modelo_recibe_prompt_e_historial(tmp_path):
    client = FakeClient()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    "".join(controller.send(conv.id, "primera"))
    "".join(controller.send(conv.id, "segunda"))
    assert [m.role for m in client.received] == ["system", "user", "assistant", "system", "user"]
    assert "Longitud: de 120 a 200 palabras" in client.received[-2].content  # la longitud, recordada justo antes de la acción
    assert client.received[0].content == "eres un narrador"


def test_si_ollama_falla_no_guarda_nada(tmp_path):
    controller, store = make(tmp_path, BrokenClient())
    conv = controller.create()
    out = "".join(controller.send(conv.id, "hola"))
    assert "No puedo hablar con la IA" in out
    assert store.get(conv.id).messages == []


def test_conversaciones_independientes_y_borrado(tmp_path):
    controller, _ = make(tmp_path)
    a, b = controller.create(), controller.create()
    "".join(controller.send(a.id, "solo en A"))
    assert controller.get(b.id).messages == []
    assert controller.delete(a.id)
    assert controller.get(a.id) is None
    assert [c["id"] for c in controller.list_conversations()] == [b.id]
    assert controller.send(a.id, "hola") is None  # conversación que ya no existe


def test_vaciar_olvida_mensajes_pero_conserva_la_conversacion(tmp_path):
    controller, _ = make(tmp_path)
    conv = controller.create()
    "".join(controller.send(conv.id, "algo que olvidar"))
    assert controller.clear(conv.id)
    cleared = controller.get(conv.id)
    assert cleared.messages == [] and cleared.title == "Nueva partida"
    assert not controller.clear(999)


def test_borrar_todas(tmp_path):
    controller, _ = make(tmp_path)
    for _ in range(3):
        "".join(controller.send(controller.create().id, "hola"))
    controller.delete_all()
    assert controller.list_conversations() == []


def test_context_window_recorta_lo_antiguo_y_conserva_lo_reciente():
    conv = Conversation("sistema", messages=[Message("user", "x" * 3000) for _ in range(10)])
    window = conv.context_window(max_tokens=3000)  # caben ~2 mensajes de 1000 tokens
    assert window[0].role == "system"
    assert 1 < len(window) < 11
    assert window[1:] == conv.messages[-(len(window) - 1):]  # son los más recientes, en orden


def test_context_window_incluye_siempre_el_ultimo_mensaje():
    conv = Conversation("sistema", messages=[Message("user", "x" * 100_000)])
    assert len(conv.context_window(max_tokens=100)) == 2


def test_sin_modelo_elegido_avisa_y_no_guarda(tmp_path):
    client = FakeClient()
    client.model = None
    controller, store = make(tmp_path, client)
    conv = controller.create()
    assert "elige un modelo" in "".join(controller.send(conv.id, "hola"))
    assert client.received is None and store.get(conv.id).messages == []


class StoryClient(FakeClient):
    """Narra siempre lo mismo y devuelve, turno a turno, los análisis indicados."""

    def __init__(self, analyses):
        super().__init__()
        self.analyses = list(analyses)
        self.analyst_calls = []

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.analyst_calls.append(messages[0].content)
        return self.analyses.pop(0)


def analysis(presentes=(), pensamiento=("=", ""), cronica=""):
    return {"presentes": list(presentes),
            "pensamiento": {"tono": pensamiento[0], "texto": pensamiento[1]}, "cronica": cronica}


MIRA = {"nombre": "Mira", "quien": "posadera de El Cuervo", "quiere": "marcharse al sur"}


def scene_of(client) -> str:
    """La escena del último turno, aunque detrás vaya una pauta del turno (viaje, objetivo nuevo) antes de la voz."""
    return next(m.content for m in reversed(client.received) if m.role == "system" and "Paso de la aventura" in m.content)


def play(controller, conv_id, text):
    "".join(controller.send(conv_id, text))
    return controller.analyze_last(conv_id)


def test_fichas_pensamientos_y_recuerdos_a_lo_largo_de_la_partida(tmp_path):
    client = StoryClient([
        analysis(presentes=[MIRA]),                               # 1.ª aparición: aún sin ficha
        analysis(presentes=[MIRA]),                               # 2.ª: se crea la ficha
        analysis(presentes=[MIRA], pensamiento=("+", "Por fin alguien amable."),
                 cronica="Le regalaste un anillo a Mira."),
    ])
    controller, store = make(tmp_path, client)
    conv = controller.create()
    book = controller.story(conv.id).characters

    assert play(controller, conv.id, "Entro en la posada")["messages"] == []
    assert book.all() == []

    result = play(controller, conv.id, "Pido una habitación")
    assert result["messages"][0]["role"] == "note" and "Mira" in result["messages"][0]["content"]
    mira = book.all()[0]
    assert (mira.name, mira.description, mira.sections["Quiere"]) == ("Mira", "posadera de El Cuervo", "marcharse al sur")

    result = play(controller, conv.id, "Le regalo un anillo")
    assert "lo que Mira piensa" in client.analyst_calls[-1]  # Python eligió a Mira para pensar
    assert result["messages"] == [{"role": "thought", "content": "**Mira** (+) «Por fin alguien amable.»"}]
    mira = book.all()[0]
    assert mira.thoughts == ["(+) «Por fin alguien amable.»"]
    assert mira.memories == ["(Turno 3) Le regalaste un anillo a Mira. — «Por fin alguien amable.»"]
    assert "Le regalaste un anillo" in controller.story(conv.id).chronicle_path.read_text(encoding="utf-8")

    # el pensamiento se guarda para el jugador, pero nunca se envía al narrador
    roles = [m.role for m in store.get(conv.id).messages]
    assert "thought" in roles and "note" in roles
    "".join(controller.send(conv.id, "Hablo con Mira"))
    sent = client.received
    assert all(m.role in ("system", "user", "assistant") for m in sent)
    fichas = next(m.content for m in sent if "Personajes en escena" in m.content)
    assert sent[-3].content == fichas and sent[-1].content == "Hablo con Mira"  # lo que cambia, al final
    assert "### Mira" in fichas and "Por fin alguien amable" in fichas


def test_no_se_analiza_dos_veces_el_mismo_turno(tmp_path):
    client = StoryClient([analysis(presentes=[MIRA])])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    play(controller, conv.id, "hola")
    assert controller.analyze_last(conv.id) == {"messages": []}
    assert len(client.analyst_calls) == 1


def test_si_el_analista_falla_el_turno_se_conserva(tmp_path):
    class FailingAnalyst(FakeClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            raise ValueError("no es JSON")
    controller, store = make(tmp_path, FailingAnalyst())
    conv = controller.create()
    result = play(controller, conv.id, "hola")
    assert "No se pudieron actualizar" in result["error"]
    assert [m.role for m in store.get(conv.id).messages] == ["user", "assistant"]


def test_reiniciar_y_borrar_eliminan_las_fichas(tmp_path):
    client = StoryClient([analysis(presentes=[MIRA]), analysis(presentes=[MIRA])])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    play(controller, conv.id, "uno")
    play(controller, conv.id, "dos")
    folder = controller.story(conv.id).folder
    assert folder.exists()
    controller.clear(conv.id)
    assert not folder.exists()  # sin mundo (partida sin creador): vacía, como antes


def _restart_game(tmp_path):
    client = WorldClient([analysis(presentes=[MIRA]), analysis(presentes=[MIRA]), analysis(presentes=[MIRA])])
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    before = {"setup": story.load_setup(), "state": story.load_state(),
              "fichas": {c.name: c.render() for c in story.characters.all()}, "titulo": store.get(conv.id).title}
    for text in ("Empieza la historia.", "Entro en la posada", "Hablo con Mira"):
        play(controller, conv.id, text)
    return controller, store, conv, story, before


def test_reiniciar_vuelve_al_prologo_con_el_mismo_mundo_y_personaje(tmp_path):
    controller, store, conv, story, before = _restart_game(tmp_path)
    assert story.load_state() != before["state"] and "Mira" in {c.name for c in story.characters.all()}
    assert controller.clear(conv.id)
    assert store.get(conv.id).messages == [] and store.get(conv.id).title == before["titulo"]
    assert controller.has_world(conv.id)
    assert story.load_setup() == before["setup"]  # configuración, mundo y personaje, intactos
    assert story.load_state() == before["state"]  # el estado de partida, como antes del prólogo
    assert {c.name: c.render() for c in story.characters.all()} == before["fichas"]  # sin Mira ni lo vivido
    assert not story.diary_path.exists() and not story.chronicle_path.exists()
    # y se puede volver a jugar (y a reiniciar) desde el prólogo
    controller.client.analyses = [analysis()]
    play(controller, conv.id, "Empieza la historia.")
    assert controller.clear(conv.id) and story.load_state() == before["state"]


def test_reiniciar_una_partida_vieja_sin_copia_del_inicio(tmp_path):
    controller, store, conv, story, before = _restart_game(tmp_path)
    import shutil
    shutil.rmtree(story.folder / controller.START_DIR)
    assert controller.clear(conv.id)
    assert story.load_setup() == before["setup"]
    assert {c.name for c in story.characters.all()} == set(before["fichas"])  # los rostros sí; los secundarios, no
    assert all(not c.thoughts and not c.memories for c in story.characters.all())
    state = story.load_state()
    assert state["cartas_pasos"] == before["state"]["cartas_pasos"] and "paso" not in state and "turno" not in state
    assert store.get(conv.id).messages == []


ARIA = {"concepto": "", "ideas": "", "edad": "", "personalidad": "", "criaturas": [], "criatura": "", "carta_acto1": "", "carta_acto2": "", "carta_acto3": "",
        **{f"carta_{i}": "" for i in range(1, 11)}, "generos": ["Fantasía oscura", "Dark romance"], "tono": "lento y opresivo", "intensidad": "intensa",
        "evitar": "arañas", "mecanicas": "sí", "libre": "", "obsesion": "nunca", "fantasia": "contenida", "situacion": "", "amenaza_vigente": "", "amenaza_acecho": "", "interes": "", "interes_pronombres": "", "romance": "sí", "pretendientes": "", "pretendientes_quien": "", "muerte": "no", "imagenes": "no", "trama": [], "ritmo": "equilibrado", "narrador": "clásico", "prosa": "equilibrada", "duracion": "", "elementos_modo": "", "elementos": [], "elemento_propio": "",
        "ambientacion": [], "registro": "", "tramas_libres": {},
        "nombre": "Aria", "pronombres": "ella", "eres": "ladrona que huye de su gremio", "pesa": "", "buscas": "",
        "aspecto": "pelo rapado", "quien": "", "estilo_retratos": ""}


def test_la_historia_elegida_llega_al_narrador_en_cada_turno(tmp_path):
    client = StoryClient([analysis(), analysis()])
    controller, store = make(tmp_path, client)
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA)
    assert store.get(conv.id).title == "Aria · Fantasía oscura / Dark romance"
    assert controller.story(conv.id).load_setup() == ARIA | {"mundo": None}
    for text in ["Empieza la historia", "Miro alrededor"]:
        play(controller, conv.id, text)
        setup_msg = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
        assert all(w in setup_msg for w in ("Fantasía oscura", "Aria", "ladrona", "arañas"))
        voice = client.received[-2].content  # voz, intensidad, forma y longitud: juntas y solo al final
        assert "Intensidad: no suavices" in voice and "Longitud" in voice and "no suavices" not in setup_msg
    assert store.get(conv.id).title == "Aria · Fantasía oscura / Dark romance"  # el primer mensaje ya no cambia el título
    assert not controller.start_story(999, ARIA)


def test_el_protagonista_nunca_tiene_ficha(tmp_path):
    aria = {"nombre": "Aria", "quien": "la ladrona", "quiere": ""}
    client = StoryClient([analysis(presentes=[aria, MIRA]), analysis(presentes=[aria, MIRA])])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    play(controller, conv.id, "uno")
    play(controller, conv.id, "dos")
    assert [c.name for c in controller.story(conv.id).characters.all()] == ["Mira"]
    assert "Aria" in client.analyst_calls[-1]  # el analista sabe cómo se llama el jugador


def test_historia_md_editada_a_mano(tmp_path):
    from fabula.models.story import Story
    story = Story(tmp_path / "p")
    assert story.load_setup() is None
    story.save_setup(ARIA)
    text = story.setup_path.read_text(encoding="utf-8").replace("Aria", "Aria la Roja")
    story.setup_path.write_text(text, encoding="utf-8")
    assert story.load_setup()["nombre"] == "Aria la Roja"


WORLD_JSON = {
    "nombre": "Brumagris",
    "situacion": "Un valle donde la niebla guarda las voces de los muertos. Nadie habla alto de noche.",
    "amenaza_vigente": "La niebla avanza cada noche hacia el pueblo.",
    "amenaza_acecho": "Los muertos de la niebla están a punto de recordar sus nombres.",
    "estilo_nombres": "Nombres cortos y ásperos: Orsk, Nela, Bram, Tieva.",
    "rostro_aprovecha": {"nombre": "Orsk", "pronombres": "él", "quien": "contrabandista de faroles", "quiere": "vender luz cara",
                         "oculta": "alimenta la niebla"},
    "rostro_acecho": {"nombre": "Tieva", "pronombres": "ella", "quien": "médium joven", "quiere": "hablar con su madre muerta",
                      "oculta": "conoce el nombre de todos"},
    "rostro_cambia": {"nombre": "Bram", "quien": "campanero viejo", "quiere": "despejar el valle",
                      "habla": "llano y pausado, frases cortas",
                      "oculta": "tiene miedo"},
    "interes_romantico": {"nombre": "Nela", "quien": "cazadora de ecos", "quiere": "vengar a su hermano",
                          "oculta": "trabaja para Orsk", "choque": "cree que la protagonista mató a su hermano"},
    "arranque": {"objetivo": "conseguir aceite para el farol de casa", "motivo": "sin luz la niebla entra",
                 "ubicacion": "el pueblo de Grisal"},
    "mision": {"descripcion": "Encender la vieja campana del valle", "rostro": "Bram"},
    "localizaciones": [{"nombre": "El Muelle Mudo", "descripcion": "tablones húmedos y faroles apagados",
                        "objetivo": "recoger aceite"},
                       {"nombre": "La Abadía", "descripcion": "campanas sin badajo", "objetivo": "encontrar el badajo"},
                       {"nombre": "La Abadía", "descripcion": "repetida"}, "basura"],
    "secreto": "La protagonista ya murió una vez.",
}


class WorldClient(StoryClient):
    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "ya están usados o prohibidos" in messages[0].content:
            return {"nombres": []}  # renombrado: sin propuestas, el mundo se queda como estaba
        if "pero no se ve" in messages[0].content:  # respect_mix: sin cambios, el mundo se queda como estaba
            return {}
        if "Diseñas el mundo" in messages[0].content:
            self.world_temperature = temperature
            self.world_prompt = messages[0].content
            self.world_schema = schema
            return WORLD_JSON
        return super().chat_json(messages, schema, temperature, max_tokens)


class FreePlotClient(WorldClient):
    """Como WorldClient, pero además inventa la plantilla de una trama libre (con un rol que no vale)."""
    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Diseñas la plantilla de trama" in messages[0].content:
            self.plot_prompt = messages[0].content
            self.inventing = dict(self.controller.inventing)  # lo que vería la página mientras tanto
            return {"motor": "ajustar cuentas con quien te lo quitó todo", "pasos": ["La herida", "El plan", "El precio"],
                    "titulos": {"amenaza_vigente": "La deuda de sangre"},
                    "roles": {"rostro_aprovecha": "es tu interés romántico"}}
        return super().chat_json(messages, schema, temperature, max_tokens)


def test_una_trama_sin_plantilla_la_inventa_la_ia_y_se_guarda(tmp_path):
    client = FreePlotClient([analysis()])
    controller, _ = make(tmp_path, client)
    client.controller = controller
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"generos": ["Un exilio", "Misterio"], "ambientacion": ["Pueblo o vida rural"],
                                            "registro": "melancolico", "fantasia": "ninguna"})
    result = controller.create_world(conv.id)
    assert "Trama: un exilio" in client.plot_prompt and "melancólica" in client.plot_prompt
    assert list(client.inventing.values()) == ["un exilio"]  # la página avisa de que se está inventando la trama
    assert controller.plot_status(conv.id) is None  # y deja de hacerlo al terminar
    assert "TRAMA: un exilio, ajustar cuentas" in client.world_prompt  # el mundo se crea ya con la trama inventada
    assert "Pueblo o vida rural" in client.world_prompt and "Sin fantasía" in client.world_prompt
    assert "**La deuda de sangre:**" in result["world"]
    setup = controller.story(conv.id).load_setup()
    assert setup["trama"] == ["un exilio", "misterio"] and setup["registro"] == "melancolico"
    plot = setup["tramas_libres"]["un exilio"]
    assert plot["pasos"] == ["La herida", "El plan", "El precio"]  # leída de trama.json
    assert plot["roles"]["rostro_aprovecha"] == PLOTS["aventura"]["roles"]["rostro_aprovecha"]  # el rol que no valía
    assert plot["camino"]["Copas"] == list(PLOTS["aventura"]["camino"]["Copas"])  # lo que faltaba, de la base
    titles = [t for t, _ in controller._steps(setup)]
    assert "La herida" in titles and "El precio" in titles
    faces = {c.name: c.sections.get("Pronombres") for c in controller.story(conv.id).characters.all()}
    assert faces["Tieva"] == "ella" and faces["Orsk"] == "él"  # el género, en la ficha (y de ahí, al retrato)


def test_un_hilo_sin_plantilla_no_gasta_una_llamada(tmp_path):
    client = WorldClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"generos": ["Misterio", "Una apuesta"]})
    controller.create_world(conv.id)  # WorldClient no sabe inventar tramas: si lo intentara, fallaría
    assert "Con un hilo de una apuesta" in client.world_prompt


def test_el_mundo_sigue_la_maquina_y_crea_los_rostros(tmp_path):
    client = WorldClient([analysis(presentes=[{"nombre": "Bram", "quien": "", "quiere": ""}]) | {"lugar": "El Muelle Mudo"},
                          analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    assert controller.create_world(conv.id) is None  # sin historia elegida todavía
    controller.start_story(conv.id, ARIA | {"amenaza_vigente": "la niebla"})
    result = controller.create_world(conv.id)
    assert client.world_temperature > 0  # «Otro mundo» tiene que dar algo distinto
    assert "El problema de ahora (la amenaza vigente): la niebla" in client.world_prompt  # la idea del jugador se respeta
    assert "interes_romantico" in client.world_schema["properties"]  # Dark romance → interés romántico
    assert client.world_schema["properties"]["interes_romantico"]["enum"] == [  # siempre uno de los tres rostros
        "rostro_aprovecha", "rostro_acecho", "rostro_cambia"]
    assert "siempre uno de los tres" in client.world_prompt and "adulto" in client.world_prompt

    from fabula.models import romance
    assert "TRAMA: romance" in client.world_prompt  # con su tipo de romance (romance.py): lo que os separa es el suyo
    assert any(t["vigente"].replace("{romance}", "el interés romántico") in client.world_prompt for t in romance.TYPES.values())
    assert controller.story(conv.id).load_setup()["trama"] == ["romance"]  # Dark romance → trama romántica, guardada
    shown = result["world"]
    assert "**Lo que os separa:**" in shown  # las etiquetas, según la trama
    assert all(w in shown for w in ("Brumagris", "Orsk", "Tieva", "Bram", "Nela", "La niebla avanza"))
    assert "recordar sus nombres" not in shown and "se descubre jugando" in shown  # lo que acecha, tapado
    assert "ya murió" not in shown and "alimenta la niebla" not in shown  # los secretos no se enseñan

    story = controller.story(conv.id)
    world = story.load_setup()["mundo"]
    assert world["localizaciones"] == ["El Muelle Mudo: tablones húmedos y faroles apagados | Objetivo: recoger aceite",
                                       "La Abadía: campanas sin badajo | Objetivo: encontrar el badajo"]
    faces = {c.name: c for c in story.characters.all()}
    assert set(faces) == {"Orsk", "Tieva", "Bram", "Nela"}  # los rostros nacen con su ficha
    assert faces["Nela"].sections["Choca contigo"] == "cree que la protagonista mató a su hermano"
    assert "Oculta: trabaja para Orsk" in faces["Nela"].card("")

    play(controller, conv.id, "Empieza la historia")
    first = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert "Brumagris" in first and "ya murió" in first and "médium joven" not in first  # rostros: solo en las fichas
    scene = client.received[-3].content
    assert "Paso de la aventura (1/" in scene and "Prólogo" in scene and "Grisal" in scene
    assert "- Nela (interés romántico)" in scene  # fuera de escena, con su papel
    play(controller, conv.id, "Sigo")
    second = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert second == first  # la parte fija no cambia entre turnos: Ollama la reutiliza (caché)
    scene = scene_of(client)
    assert "El encuentro" in scene and "Bram" in scene and "Nela en un primer encuentro" in scene  # el prólogo duró 1 turno
    assert "Lugar actual: El Muelle Mudo: tablones húmedos" in scene
    kind, streak = story.load_state()["pulso"]  # tras el prólogo, Python echa el pulso y apunta la racha
    # una sola orden por turno: el pulso, o el suceso del director en su lugar (aquí, una pista del secreto)
    assert streak == 1 and (PULSE[kind].partition("{tension}")[0] in scene) != ("Deja caer una pista" in scene)

    controller.start_story(conv.id, ARIA)  # cambiar los datos borra el mundo y sus rostros
    assert story.load_setup()["mundo"] is None and story.characters.all() == []


def test_los_pasos_avanzan_cuando_se_cumplen_o_por_tiempo(tmp_path):
    done = analysis() | {"paso_cumplido": True}
    client = WorldClient([analysis(), done, analysis(), done] + [analysis() | {"resumen": "algo pasó"}] * 30)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    play(controller, conv.id, "prólogo")
    assert story.load_state()["paso"] == 1  # el prólogo dura un turno
    assert controller._kinds(story.load_setup())[1] == "mision"
    play(controller, conv.id, "uno")
    # una misión cumplida pasa ya, sin esperar los turnos mínimos (partida de Sanae, 7 dic: con ritmo tranquilo el
    # objetivo se quedaba colgado después de lograrlo)
    assert story.load_state()["paso"] == 2
    play(controller, conv.id, "dos")
    assert story.load_state()["paso"] == 2
    play(controller, conv.id, "tres")
    reached = story.load_state()["paso"]
    assert reached == 3  # cumplido
    for i in range(10):
        play(controller, conv.id, f"vuelta {i}")
    assert story.load_state()["paso"] > reached  # sin cumplirse, pasa igualmente al llegar al máximo


def test_tirada_del_mundo_y_cartas_de_cada_paso(tmp_path):
    client = WorldClient([analysis()] * 3)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"amenaza_vigente": "la niebla"})
    result = controller.create_world(conv.id)
    positions = [c["posicion"] for c in result["tirada"]]
    assert "amenaza_vigente" not in positions  # la respondió el jugador: no saca carta
    assert "interes_romantico" in positions and len(positions) == 8  # Dark romance → interés romántico
    assert "Cartas del tarot" in client.world_prompt and result["tirada"][0]["carta"].split(" —")[0] in client.world_prompt
    story = controller.story(conv.id)
    state = story.load_state()
    assert len(state["cartas_pasos"]) == 6 and result["prologo"]  # prólogo, misión, 2 lugares, amenaza y clímax
    assert len(story.load_setup()["mundo"]["tirada"]) == 8  # también en historia.md, legible

    panel = controller.sheets(conv.id)["cartas_pasos"]
    assert panel[0]["carta"] and not panel[1]["carta"]  # solo el prólogo está boca arriba
    shown = play(controller, conv.id, "Empieza")  # el prólogo dura un turno: se llega a «El encuentro»
    cards = story.load_state()["cartas_pasos"]
    assert f"Carta de este paso: {cards[0]['carta']}" in client.received[-3].content
    assert any(m["role"] == "tarot" and "· El encuentro**" in m["content"] and cards[1]["carta"] in m["content"]
               for m in shown["messages"])  # la carta del paso entra en juego
    assert controller.sheets(conv.id)["cartas_pasos"][1]["carta"]  # y en el panel ya se ve


def test_si_falla_crear_el_mundo_se_avisa(tmp_path):
    class Broken(FakeClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            raise OSError("apagado")
    controller, _ = make(tmp_path, Broken())
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    assert "No se pudo crear el mundo" in controller.create_world(conv.id)["error"]


def test_historia_md_con_mundo_se_lee_por_secciones(tmp_path):
    from fabula.models.story import Story
    from fabula.models.world import parse
    story = Story(tmp_path / "p")
    world, _ = parse(WORLD_JSON)
    story.save_setup(ARIA | {"mundo": world})
    loaded = story.load_setup()
    assert loaded["nombre"] == "Aria" and loaded["mundo"]["nombre"] == "Brumagris"  # «Nombre:» en dos secciones
    assert loaded["generos"] == ["Fantasía oscura", "Dark romance"]
    assert loaded == ARIA | {"mundo": world}


class SummaryClient(StoryClient):
    def __init__(self):
        super().__init__([])
        self.summaries = 0

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Resume estos turnos" in messages[0].content:
            self.summaries += 1
            assert "turno 1" in messages[1].content and "turno 4" in messages[1].content
            return {"resumen": "Llegaste al pueblo y le prometiste a Mira volver."}
        return analysis()


def test_los_turnos_antiguos_se_resumen_y_dejan_de_enviarse_enteros(tmp_path):
    client = SummaryClient()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    for i in range(1, 11):
        play(controller, conv.id, f"turno {i}")
    controller.wait_summary()
    assert client.summaries == 0  # 10 turnos: aún caben enteros
    play(controller, conv.id, "turno 11")
    controller.wait_summary()  # el resumen va en segundo plano, mientras el jugador escribe
    assert client.summaries == 1
    story = controller.story(conv.id)
    assert story.load_summary() == ["Llegaste al pueblo y le prometiste a Mira volver."]
    play(controller, conv.id, "turno 12")
    sent = [m.content for m in client.received]
    assert any(t.startswith("Lo que ha pasado hasta ahora") and "prometiste" in t for t in sent)
    assert "turno 4" not in sent and "turno 5" in sent  # los 4 primeros ya solo van resumidos


def test_una_partida_nueva_no_hereda_restos_de_una_borrada_con_el_mismo_numero(tmp_path):
    controller, _ = make(tmp_path)
    old = controller.create()
    controller.start_story(old.id, ARIA)
    leftover = controller.story(old.id).folder
    controller.store.delete(old.id)  # como si la carpeta no se hubiera podido borrar
    assert leftover.exists()
    new = controller.create()
    assert new.id == old.id  # SQLite reutiliza el número
    assert controller.story(new.id).load_setup() is None and not leftover.exists()


def test_fichas_para_el_panel_sin_spoilers_salvo_que_se_pidan(tmp_path):
    nela = {"nombre": "Nela", "quien": "", "quiere": ""}
    client = WorldClient([analysis(presentes=[nela], cronica="Le salvaste la vida a Nela.") | {"lugar": "El Muelle Mudo"},
                          analysis(presentes=[nela], pensamiento=("+", "No esperaba esto.")) | {"lugar": "Taberna del Ahogado"}])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    assert controller.sheets(conv.id)["mundo"] is None  # partida sin empezar: nada que mostrar todavía
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "Empieza la historia con Nela")  # nombrada: si no, no entra en escena
    play(controller, conv.id, "Le tiendo la mano")  # Nela ya estaba en escena: le toca pensar

    sheets = controller.sheets(conv.id)
    assert sheets["protagonista"]["nombre"] == "Aria" and sheets["mundo"]["nombre"] == "Brumagris"
    assert "secreto" not in sheets["mundo"] and sheets["paso"] == ""  # sin spoilers
    nela = sheets["personajes"][0]  # los que están en escena van primero
    assert nela["nombre"] == "Nela" and nela["en_escena"] and "oculta" not in nela
    assert nela["papel"] == "interés romántico" and nela["choque"] == ""  # se descubre tras unas escenas juntos
    assert [c["nombre"] for c in sheets["personajes"]] == ["Nela"] and sheets["por_conocer"] == 3  # aún no conoces al resto
    assert nela["pensamientos"] == ["(+) «No esperaba esto.»"] and sheets["cronica"] == ["(Turno 1) Le salvaste la vida a Nela."]

    secret = controller.sheets(conv.id, spoilers=True)
    assert secret["mundo"]["secreto"] == "La protagonista ya murió una vez."
    assert secret["personajes"][0]["oculta"] == "trabaja para Orsk" and secret["paso"] == "El encuentro"
    assert secret["personajes"][0]["choque"].startswith("cree que") and secret["por_conocer"] == 0
    assert controller.sheets(999) is None


def test_lugares_del_panel_con_estas_aqui_visitados_y_descubiertos(tmp_path):
    nela = {"nombre": "Nela", "quien": "", "quiere": ""}
    client = WorldClient([analysis(presentes=[nela]) | {"lugar": "El Muelle Mudo"},
                          analysis(presentes=[nela]) | {"lugar": "Taberna del Ahogado"}])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "uno")
    play(controller, conv.id, "dos")
    places = {p["nombre"]: p for p in controller.sheets(conv.id)["lugares"]}
    assert places["El Muelle Mudo"] | {} == {"nombre": "El Muelle Mudo", "descripcion": "tablones húmedos y faroles apagados",
                                            "objetivo": "recoger aceite", "mision": True, "aqui": False, "visitado": True,
                                            "por_descubrir": False}
    assert not places["La Abadía"]["visitado"]
    # una misión aún no planteada no se cuenta en el panel ni en el globo (Miguel, partida de Mei)
    assert places["La Abadía"]["objetivo"] == "" and places["La Abadía"]["por_descubrir"]
    assert controller.sheets(conv.id, spoilers=True)["lugares"][1]["objetivo"]
    assert places["Taberna del Ahogado"]["aqui"] and not places["Taberna del Ahogado"]["mision"]  # descubierto


def test_el_interes_romantico_es_uno_de_los_rostros():
    from fabula.models.world import parse
    world, faces = parse(WORLD_JSON | {"interes_romantico": "rostro_aprovecha"})
    assert len(faces) == 3 and faces[0]["papel"].endswith("y interés romántico")
    assert not any(f["papel"].endswith("interés romántico") for f in faces[1:])


def test_la_edad_del_protagonista_guia_la_de_los_demas():
    from fabula.models.world import age_rule, player_line
    assert "25 a 35 años" in age_rule({"edad": "25 a 35 años"}) and "adulto" in age_rule({})
    assert "Edad: 50 a 65 años" in player_line({"nombre": "Aria", "edad": "50 a 65 años"})


def test_un_rostro_que_tambien_es_el_interes_romantico_es_una_sola_ficha(tmp_path):
    from fabula.models.world import parse
    romance = {"nombre": "Bram", "quien": "campanero viejo de manos grandes", "quiere": "que no te vayas",
               "oculta": "tiene miedo", "choque": "te quiere encerrar para protegerte"}
    world, faces = parse(WORLD_JSON | {"interes_romantico": romance})
    assert [f["nombre"] for f in faces] == ["Orsk", "Tieva", "Bram"]  # Bram una sola vez
    bram = faces[-1]
    assert bram["papel"] == "intenta cambiar las cosas frente a la amenaza vigente y interés romántico"
    assert bram["quien"] == "campanero viejo de manos grandes"  # la descripción más completa, no las dos pegadas
    assert bram["quiere"] == "despejar el valle que no te vayas" and bram["oculta"] == "tiene miedo"
    assert bram["choque"] == "te quiere encerrar para protegerte"
    assert world["rostros"][-1].endswith("interés romántico")  # los pasos de la aventura lo reconocen

    class SameFaceClient(WorldClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            data = super().chat_json(messages, schema, temperature, max_tokens)
            return data | {"interes_romantico": romance} if "Diseñas el mundo" in messages[0].content else data

    controller, _ = make(tmp_path, SameFaceClient([analysis()]))
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    assert controller.create_world(conv.id)["world"].count("**Bram**") == 1  # en la vista previa, una vez
    story = controller.story(conv.id)
    assert [c.name for c in story.characters.all()] == ["Bram", "Orsk", "Tieva"]
    assert story.characters.all()[0].sections["Papel"].endswith("y interés romántico")


def test_los_nombres_usados_no_se_repiten_en_el_siguiente_mundo(tmp_path):
    client = WorldClient([analysis(presentes=[MIRA]), analysis(presentes=[MIRA])])
    controller, _ = make(tmp_path, client)
    first = controller.create()
    controller.start_story(first.id, ARIA)
    controller.create_world(first.id)
    play(controller, first.id, "uno")
    play(controller, first.id, "dos")  # Mira aparece dos veces: se le crea ficha
    used = controller.used_names.all()
    assert {"Brumagris", "Orsk", "Tieva", "Bram", "Nela", "El Muelle Mudo", "Mira"} <= set(used)

    second = controller.create()
    controller.start_story(second.id, ARIA)
    controller.create_world(second.id)
    assert "Brumagris" in client.world_prompt and "Mira" in client.world_prompt  # prohibidos en el siguiente mundo
    assert "Varkas" in client.world_prompt  # y los favoritos de Gemma, siempre


def test_registro_de_nombres(tmp_path):
    from fabula.models.used_names import UsedNames
    names = UsedNames(tmp_path / "n.json")
    assert names.all() == []
    names.add("Orsk", "Nela", " ", "orsk")
    names.add("Bram", "Nela")
    assert names.all() == ["Orsk", "Bram", "Nela"]  # sin repetir (ni por mayúsculas); lo reciente, al final


def test_todo_se_pide_en_espanol_de_espana(tmp_path):
    from fabula.models.narrator_prompt import LANGUAGE, NARRATOR_PROMPT
    client = WorldClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "Empieza la historia")
    assert "español de España" in LANGUAGE
    assert LANGUAGE in NARRATOR_PROMPT  # narrador (en los tests se usa un prompt de ejemplo)
    assert LANGUAGE in client.world_prompt  # creador de mundos
    assert LANGUAGE in client.analyst_calls[-1]  # analista (pensamientos, recuerdos, crónica)


def test_solo_piensan_los_que_han_presenciado_lo_ocurrido(tmp_path):
    nela = {"nombre": "Nela", "quien": "", "quiere": ""}
    client = WorldClient([
        analysis(presentes=[nela]),                                            # 1: Nela está
        analysis(presentes=[], pensamiento=("-", "Se ha ido sin mí.")),       # 2: Nela se marcha a mitad de escena
        {"no_cuadra": ""},  # 3: una charla no pasa por el árbitro, pero nombra a alguien que no está: el juez mira
        analysis(presentes=[], pensamiento=("=", "Me han hablado de ella.")),  # 3: solo la nombran
    ])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "Empieza la historia")
    out = play(controller, conv.id, "Me despido de Nela y me voy")["messages"]
    assert [m for m in out if not m["content"].startswith("Ahora: ")] == []  # se fue: no piensa (el objetivo, aparte)
    play(controller, conv.id, "Le pregunto a Bram por Nela")
    assert "lo que Nela piensa" not in client.analyst_calls[-1]  # nombrarla no basta para que piense
    nela_card = next(c for c in controller.story(conv.id).characters.all() if c.name == "Nela")
    assert nela_card.thoughts == []


def test_sentimientos_iniciales_cambios_obsesivo_secreto_y_subtexto(tmp_path):
    from fabula.models.characters import CharacterBook

    class FeelingsClient(WorldClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            data = super().chat_json(messages, schema, temperature, max_tokens)
            if "Diseñas el mundo" in messages[0].content:
                data = dict(data)
                data["rostro_cambia"] = data["rostro_cambia"] | {"aparenta": "amable con todos"}
                data["sentimientos_propios"] = [{"nombre": "Miedo", "oculto": True}, {"nombre": "lealtad", "oculto": False}]
            return data

    nela = {"nombre": "Nela", "quien": "", "quiere": "", "hacia_ti": {"afinidad": "+", "confianza": "-", "miedo": "+"}}
    bram = {"nombre": "Bram", "quien": "", "quiere": "", "hacia_ti": {"afinidad": "-"}}
    client = FeelingsClient([analysis(presentes=[nela, bram]), analysis(presentes=[nela, bram])])
    controller, _ = make(tmp_path, client)
    controller.rng.choice = lambda faces: next(f for f in faces if f["nombre"] == "Nela")  # el azar elige a Nela
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"obsesion": "siempre"})  # «siempre»: hay un obsesivo secreto seguro
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    book = {c.name: c for c in story.characters.all()}
    # Aria juega un dark romance: el romance es la trama principal y su interés empieza con más atracción
    assert book["Nela"].feelings == {"afinidad": 4.5, "confianza": 2.5, "atracción": 5.0, "obsesión": 1.0,
                                     "miedo": 1.0, "lealtad": 1.0}  # interés romántico y, además, obsesiva en secreto
    assert book["Bram"].sections["Aparenta"] == "amable con todos"
    assert story.load_state()["obsesivos"] == ["Nela"]

    assert play(controller, conv.id, "Empieza la historia con Nela y Bram")["emociones"] == {}  # medio punto: sin cambiar de tramo
    shown = play(controller, conv.id, "Le regalo a Nela mi capa")["emociones"]  # para los bocadillos de la página
    assert shown["Bram"] == [{"sentimiento": "afinidad", "sube": False, "oculto": False}]
    assert {"sentimiento": "confianza", "sube": False, "oculto": False} in shown["Nela"]
    assert {"sentimiento": "obsesión", "sube": True, "oculto": True} in shown["Nela"]  # la página la tapa sin spoilers
    nela_now = CharacterBook.find("Nela", story.characters.all())
    assert nela_now.feelings == {"afinidad": 5.5, "confianza": 1.5, "atracción": 5.0, "obsesión": 2.0,
                                 "miedo": 2.0, "lealtad": 1.0}  # medio punto por turno; la obsesión sube sola
    assert CharacterBook.find("Bram", story.characters.all()).feelings["afinidad"] == 3.5

    "".join(controller.send(conv.id, "Miro a Nela"))
    scene = client.received[-3].content
    assert "Aparenta: amable con todos" in scene and "recela de ti" in scene  # palabras, no números
    assert "5.5" not in scene and "obsesión (cierta" not in scene
    assert "Oculta: obsesión (una atención excesiva): Lo disimula bien" in scene and "miedo (poco)" in scene

    panel = {c["nombre"]: c for c in controller.sheets(conv.id)["personajes"]}
    names = [f["nombre"] for f in panel["Nela"]["sentimientos"]]
    assert names == ["afinidad", "confianza", "atracción", "lealtad"]  # sin spoilers: ni obsesión ni miedo
    secret = {c["nombre"]: c for c in controller.sheets(conv.id, spoilers=True)["personajes"]}
    assert {"obsesión", "miedo"} <= {f["nombre"] for f in secret["Nela"]["sentimientos"]}
    assert "atracción" in [f["nombre"] for f in panel["Bram"]["sentimientos"]]  # cualquiera es romanceable


def test_si_gemma_repite_un_nombre_prohibido_se_le_pide_otro_y_se_sustituye_en_todo(tmp_path):
    from fabula.models.world import rename_repeated, parse

    class Renamer:
        def __init__(self):
            self.prompts = []

        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.prompts.append(messages[0].content)
            return {"nombres": [{"viejo": "Orsk", "nuevo": "Tavin"}, {"viejo": "Brumagris", "nuevo": "Cendal"}]}

    world, faces = parse(WORLD_JSON)
    client = Renamer()
    world, faces = rename_repeated(client, world, faces, ["Orskel", "Brumagris", "Varkas"])
    assert client.prompts[0].startswith("Estos nombres de una historia ya están usados o prohibidos: Brumagris, Orsk (él).")
    assert world["nombre"] == "Cendal" and world["rostros"][0].startswith("Tavin:")
    assert faces[0]["nombre"] == "Tavin" and "Orsk" not in str(world) + str(faces)
    assert faces[1]["nombre"] == "Tieva"  # lo que no estaba repetido no se toca

    client = Renamer()
    assert rename_repeated(client, world, faces, ["Zzz"]) == (world, faces) and client.prompts == []  # nada repetido


def test_ficha_del_protagonista_aptitudes_y_definidores(tmp_path):
    from fabula.models.world import fix_points
    assert fix_points([3, 3, 3, 3]) == [1, 1, 1, 1] and fix_points([0, 0, 0, 0]) == [1, 1, 1, 1]
    assert fix_points([9, 0, -2, 0]) == [3, 1, 0, 0] and sum(fix_points([2, 5, 1, 0])) == 4

    class Client(WorldClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            data = super().chat_json(messages, schema, temperature, max_tokens)
            if "Diseñas el mundo" in messages[0].content:
                data = data | {"aptitudes": {"ingenio": 3, "empatía": 3},  # faltan dos y se pasa de 4
                               "definidores": {"eres": "otra cosa", "pesa": "Vendí a mi hermano", "buscas": ""}}
            return data
    client = Client([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    sheet = controller.create_world(conv.id)["ficha"]
    assert "ladrona que huye de su gremio" in client.world_prompt and "pelo rapado" in client.world_prompt
    assert [a["palo"] for a in sheet["aptitudes"]] == ["Espadas", "Bastos", "Copas", "Oros"]
    assert [a["nombre"] for a in sheet["aptitudes"]] == ["Ingenio", "Vigor", "Empatía", "Saber"]  # nombres fijos
    assert sum(a["puntos"] for a in sheet["aptitudes"]) == 4 and all(0 <= a["puntos"] <= 3 for a in sheet["aptitudes"])
    # lo que escribió el jugador manda; lo que dejó vacío lo propone la IA
    assert sheet["definidores"] == {"eres": "ladrona que huye de su gremio", "pesa": "Vendí a mi hermano", "buscas": ""}

    assert controller.save_player(conv.id, [0, 1, 3, 0], ["", "sobre todo con las manos", "", ""],
                                  {"eres": "ladrona", "pesa": "Vendí a mi hermano", "buscas": "Irme al sur",
                                   "aspecto": "pelo rapado"})
    setup = controller.story(conv.id).load_setup()
    assert setup["pesa"] == "" and setup["buscas"] == "Irme al sur"  # sin tocar, sigue siendo propuesta del mundo
    controller.start_story(conv.id, ARIA | {"eres": "", "aspecto": ""})  # «Cambiar datos» no borra tu personaje
    assert controller.story(conv.id).load_setup()["eres"] == "ladrona"
    controller.create_world(conv.id)
    controller.save_player(conv.id, [0, 1, 3, 0], ["", "sobre todo con las manos", "", ""],
                           {"eres": "ladrona", "pesa": "Vendí a mi hermano", "buscas": "Irme al sur",
                            "aspecto": "pelo rapado"})
    shown = controller.sheets(conv.id)["protagonista"]
    assert [(a["puntos"], a["descripcion"]) for a in shown["aptitudes"]] == [
        (0, ""), (1, "sobre todo con las manos"), (3, ""), (0, "")]
    play(controller, conv.id, "Empieza")
    setup_msg = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert "Tu pasado: Vendí a mi hermano" in setup_msg and "Aspecto: pelo rapado" in setup_msg
    assert "Vigor" not in setup_msg  # las aptitudes son números: al narrador no le llegan


def test_prueba_arbitro_mano_resultado_y_narracion(tmp_path):
    verdict = {"riesgo": True, "aptitud": "empatía", "dificultad": "difícil", "motivo": "que el guardia te deje pasar"}
    client = WorldClient([verdict, analysis(), analysis()])
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    controller.save_player(conv.id, [0, 1, 2, 1], ["", "", "mentir con calma", ""], {})

    v = controller.judge(conv.id, "Convenzo al guardia de que soy su prima")
    assert v == {"riesgo": True, "aptitud": "Empatía", "palo": "Copas", "dificultad": "difícil",
                 "motivo": "que el guardia te deje pasar", "estorba": False, "percepcion": False}
    assert "Empatía: mentir con calma" in client.analyst_calls[-1]  # el árbitro conoce tus especialidades

    dealt = controller.start_trial(conv.id, "Copas", "difícil")
    assert len(dealt["mano"]) == 4 and dealt["aptitud"] == "Empatía"  # 2 puntos en Empatía + 2
    assert controller.play_card(conv.id, "Carta que no tengo") is None
    played = controller.play_card(conv.id, dealt["mano"][0])
    assert played["resultado"] in ("total", "complicacion", "fallo") and "Prueba de Empatía" in played["mensajes"][0]
    assert controller.play_card(conv.id, dealt["mano"][1]) is None  # ya está jugada
    state = controller.story(conv.id).load_state()
    assert len(state["mazos"]["descarte_numeros"]) == 4 + 3  # tu mano y las 3 del mundo (difícil), ya jugadas

    play_turn = "".join(controller.send(conv.id, "Convenzo al guardia de que soy su prima", "retirarse", "lo abrazo"))
    assert play_turn == "hola"
    sent = client.received[-3].content
    assert sent.startswith("Prueba de Empatía (difícil)")
    if played["resultado"] == "complicacion":
        assert "se retira a tiempo" in sent
    if played["resultado"] == "total":
        assert "«lo abrazo»" in sent
    assert "prueba" not in controller.story(conv.id).load_state()  # narrada: se olvida
    roles = [m.role for m in store.get(conv.id).messages]
    # el resultado (y la consecuencia o la Influencia ganada) se ve en el chat antes de la narración
    assert roles == ["tarot"] * len(played["mensajes"]) + ["user", "assistant"]


def test_percibir_pide_tirada_sin_consecuencias(tmp_path):
    from fabula.controllers.turn_prompt import just_talk
    assert not just_talk("Me paro a escuchar… ¿qué escucho?") and not just_talk("¿Recuerdo algo de este escudo?")
    assert just_talk("Le sonrío y le pregunto qué tal")  # la charla sigue sin árbitro
    verdict = {"riesgo": True, "aptitud": "ingenio", "dificultad": "media", "motivo": "oír tras la puerta",
               "estorba": False, "percepcion": True}
    client = WorldClient([verdict, analysis(), analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    v = controller.judge(conv.id, "Me paro a escuchar… ¿qué escucho?")
    assert v["riesgo"] and v["percepcion"]
    dealt = controller.start_trial(conv.id, v["palo"], v["dificultad"], perception=True)
    assert dealt["percepcion"]
    played = controller.play_card(conv.id, dealt["mano"][0])
    assert played["percepcion"] and "Prueba de percepción" in played["mensajes"][0]
    assert len(played["mensajes"]) == 1  # ni consecuencia ni Influencia, salga lo que salga
    state = controller.story(conv.id).load_state()
    assert not any(state.get("consecuencias") or []) and state.get("amenaza", 0) == 0
    "".join(controller.send(conv.id, "Me paro a escuchar… ¿qué escucho?"))
    sent = next(m.content for m in client.received if m.content.startswith("Prueba de percepción"))
    assert "Sin daño" in sent or "Lo capta" in sent or "Capta algo" in sent


def test_sin_mecanicas_nunca_hay_riesgo(tmp_path):
    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"mecanicas": "no"})
    controller.create_world(conv.id)
    assert controller.judge(conv.id, "Le ataco") == {"riesgo": False} and client.analyst_calls == []


def test_influencia_se_gana_se_juega_y_se_gasta(tmp_path):
    client = WorldClient([])
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    assert story.load_state()["influencia"] == []  # se empieza sin Influencia (Miguel, 7 dic)
    state = story.load_state()
    assert controller._gain_influence(state).startswith("Ganas una carta de Influencia")
    controller._gain_influence(state), controller._gain_influence(state)
    assert len(state["influencia"]) == 3 and controller._gain_influence(state) == ""  # como mucho, 3
    story.save_state(state)
    influence = state["influencia"]
    assert controller.sheets(conv.id)["protagonista"]["influencia"] == influence

    dealt = controller.start_trial(conv.id, "Copas", "fácil")
    assert dealt["influencia"] == influence  # en la prueba también puedes jugarlas
    played = controller.play_card(conv.id, influence[0])
    assert "(de tu Influencia)" in played["mensajes"][0]
    state = story.load_state()
    left = state["influencia"]
    assert influence[0] not in left  # se gasta
    assert influence[0] in state["mazos"]["descarte_numeros"]
    if played["resultado"] == "total":  # un éxito total te da otra
        assert len(left) == 3 and "Ganas" in played["mensajes"][-1]
    else:
        assert len(left) == 2 and not any("Ganas" in m for m in played["mensajes"])
    held = left + state["mazos"]["numeros"] + state["mazos"]["descarte_numeros"]
    assert sorted(held) == sorted(set(held)) and len(held) == 40  # ninguna carta duplicada ni perdida


def test_pronombres_del_interes_romantico(tmp_path):
    client = WorldClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"interes_pronombres": "elle"})
    controller.create_world(conv.id)
    assert "sus pronombres son «elle»" in client.world_prompt
    nela = next(c for c in controller.story(conv.id).characters.all() if c.name == "Nela")
    assert "elle" not in nela.card("") and "elle" not in nela.line()  # van una sola vez, en «Género fijo»
    assert next(p for p in controller.sheets(conv.id, spoilers=True)["personajes"] if p["nombre"] == "Nela")["pronombres"] == "elle"


def test_el_objetivo_actual_empieza_en_el_arranque_y_lo_actualiza_el_analista(tmp_path):
    client = WorldClient([analysis(), analysis() | {"objetivo": "Encontrar el badajo en La Abadía."}, analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    assert controller.sheets(conv.id)["objetivo"] == "conseguir aceite para el farol de casa"  # el del arranque
    assert controller.sheets(conv.id)["progreso"] == {"aventura": 1, "paso": 1, "total": 6}  # sin contar «Después»
    # tras el prólogo, en el encuentro con quien la propone, el objetivo es la misión misma (Miguel, 6 dic: no
    # saltar de objetivo con cada cosa que haces; antes el analista lo reescribía cada turno)
    first = play(controller, conv.id, "Empieza")  # aún no te lo ha planteado la historia: «por descubrir»
    assert first["objetivo"] == "" and first["objetivo_pendiente"]
    assert controller.story(conv.id).load_state()["objetivo"] == "Encender la vieja campana del valle"
    assert "cópialo: «conseguir aceite para el farol de casa»" in client.analyst_calls[-1]
    assert play(controller, conv.id, "Voy a la abadía")["objetivo"] == "Encender la vieja campana del valle"
    play(controller, conv.id, "Sigo")
    assert controller.sheets(conv.id)["objetivo"] == "Encender la vieja campana del valle"  # se mantiene
    assert controller.sheets(conv.id)["progreso"]["paso"] == 2  # el prólogo duró un turno


def _trial_until(controller, conv_id, result):
    """Repite pruebas hasta que una salga con el resultado pedido (el azar es de verdad). Devuelve (reparto, jugada)."""
    for _ in range(200):
        dealt = controller.start_trial(conv_id, "Bastos", "difícil")
        for card in dealt["mano"]:
            from fabula.models.trial import resolve
            if resolve(card, dealt["mundo"], "Bastos") == result:
                return dealt, controller.play_card(conv_id, card)
        controller.play_card(conv_id, dealt["mano"][0])
        "".join(controller.send(conv_id, "otra vez"))
    raise AssertionError("no salió " + result)


def test_consecuencias_al_fallar_y_al_aceptar_un_precio(tmp_path):
    client = WorldClient([analysis() | {"consecuencia": "Un tobillo torcido."}] + [analysis()] * 400)
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    story.save_state(story.load_state() | {"consecuencias": [None] * 6})

    _, played = _trial_until(controller, conv.id, "fallo")
    slots = played["consecuencias"]
    marked = [s for s in slots if s]
    assert len(marked) == 1 and marked[0]["tipo"] == "física"  # Vigor (Bastos) → física
    assert any("Consecuencia leve" in m or "Consecuencia moderada" in m or "Consecuencia grave" in m
               for m in played["mensajes"])
    "".join(controller.send(conv.id, "Salto el muro"))
    sent = client.received[-3].content
    assert "Le deja una consecuencia" in sent and "física" in sent
    controller.analyze_last(conv.id)
    marked = [s for s in story.load_state()["consecuencias"] if s]
    assert marked[0]["texto"] == "Un tobillo torcido"  # el analista le pone nombre
    "".join(controller.send(conv.id, "Sigo"))
    assert "Consecuencias del protagonista" in scene_of(client) and "tobillo" in scene_of(client)

    _trial_until(controller, conv.id, "complicacion")
    before = sum(1 for s in story.load_state()["consecuencias"] if s)
    chosen = controller.choose(conv.id, "precio")
    assert sum(1 for s in chosen["consecuencias"] if s) == min(before + 1, 6)  # el precio deja una (leve)
    assert controller.choose(conv.id, "precio") is None  # ya está elegido


def test_con_muerte_llenar_la_sexta_casilla_cierra_la_historia(tmp_path):
    client = WorldClient([analysis()] * 400)
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"muerte": "sí"})
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    full = [{"gravedad": g, "tipo": "física", "texto": "herida"} for g in ["leve"] * 2 + ["moderada"] * 2 + ["grave"] * 2]
    story.save_state(story.load_state() | {"consecuencias": full})
    _, played = _trial_until(controller, conv.id, "fallo")
    assert played["final"] is True
    "".join(controller.send(conv.id, "Resisto"))
    assert "final dramático" in client.received[-3].content
    assert story.load_state()["terminada"] is True
    assert "ha terminado" in "".join(controller.send(conv.id, "¿Y ahora?"))  # ya no se narra más


NEXT_JSON = {
    "cambio": "La campana suena de nuevo y la niebla se ha retirado al pantano.",
    "situacion": "El valle respira, pero el pantano crece.", "amenaza_vigente": "Los pantaneros cobran peaje.",
    "amenaza_acecho": "El pantano llegará al pueblo en otoño.",
    "rostro_aprovecha": {"nombre": "Orsk", "pronombres": "él", "quien": "contrabandista de faroles", "aparenta": "arrepentido",
                         "quiere": "cobrar el peaje", "oculta": "sigue alimentando la niebla"},
    "rostro_acecho": {"nombre": "Ilda", "quien": "barquera nueva", "aparenta": "servicial", "quiere": "el pantano",
                      "oculta": "es pantanera"},
    "rostro_cambia": {"nombre": "Bram", "quien": "campanero viejo", "aparenta": "tranquilo", "quiere": "drenar",
                      "oculta": "tiene miedo"},
    "arranque": {"objetivo": "hablar con los pantaneros", "motivo": "el peaje", "ubicacion": "el embarcadero"},
    "mision": {"descripcion": "Negociar el fin del peaje", "rostro": "Ilda"},
    "localizaciones": [{"nombre": "El Embarcadero", "descripcion": "tablas podridas", "objetivo": "encontrar a Ilda"},
                       {"nombre": "La Isla Baja", "descripcion": "juncos", "objetivo": "hablar con los pantaneros"}],
    "secreto": "El pantano es la niebla.", "resumen": "Te enfrentas a Orsk, cuyos planes provocarán la ruina.",
    "lecturas": {},
}


class NextClient(WorldClient):
    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Continúas una historia" in messages[0].content:
            self.next_prompt = messages[0].content
            return NEXT_JSON
        return super().chat_json(messages, schema, temperature, max_tokens)


def _to_climax(controller, conv_id):
    story = controller.story(conv_id)
    steps = controller._steps(story.load_setup())
    story.save_state(story.load_state() | {"paso": len(steps) - 2, "turnos_en_paso": 0, "turno": 5})
    return steps


def test_el_climax_se_resuelve_llenando_el_reloj_y_luego_eliges(tmp_path):
    client = NextClient([analysis() | {"paso_cumplido": True}] * 400)
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    steps = _to_climax(controller, conv.id)
    assert controller.sheets(conv.id)["reloj"] == {"valor": 0, "total": 4}
    "".join(controller.send(conv.id, "Me enfrento a Orsk"))
    assert "No lo resuelvas por tu cuenta" in client.received[-3].content
    controller.analyze_last(conv.id)
    assert story.load_state()["paso"] == len(steps) - 2  # el analista no puede cerrar el clímax: hace falta el reloj

    for _ in range(60):  # éxitos totales hasta llenar el reloj (2 casillas cada uno)
        _, played = _trial_until(controller, conv.id, "total")
        "".join(controller.send(conv.id, "Golpeo"))
        result = controller.analyze_last(conv.id)
        if result["fin_aventura"]:
            break
    assert any("lo consigues" in m.content for m in store.get(conv.id).messages if m.role == "tarot")
    assert story.load_state()["paso"] == len(steps) - 1 and controller.sheets(conv.id)["fin_aventura"]

    assert controller.end_story(conv.id) and not controller.end_story(conv.id)
    "".join(controller.send(conv.id, "Termina la historia."))
    assert any("epílogo" in m.content for m in client.received[-3:])
    assert story.load_state()["terminada"] is True


def test_otra_aventura_en_el_mismo_mundo_con_los_mismos_personajes(tmp_path):
    client = NextClient([analysis() | {"paso_cumplido": True}] * 400)
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"mecanicas": "no"})  # sin mecánicas, el clímax lo cierra el analista
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    world_name = story.load_setup()["mundo"]["nombre"]
    steps = _to_climax(controller, conv.id)
    story.save_state(story.load_state() | {"consecuencias": [None, None, {"gravedad": "moderada", "tipo": "física",
                                           "texto": "brazo roto"}, None, {"gravedad": "grave", "tipo": "social",
                                           "texto": "marcada"}, None]})
    assert controller.next_adventure(conv.id) is None  # aún no ha terminado la aventura
    for _ in range(3):
        play(controller, conv.id, "Lucho")
    assert story.load_state()["fin_aventura"]

    result = controller.next_adventure(conv.id)
    assert "El mundo cambia" in result["mensajes"][0] and "la niebla se ha retirado" in result["mensajes"][0]
    assert "Nela" in client.next_prompt and world_name in client.next_prompt  # conoce a los personajes y el mundo
    assert "continúa si la aventura no la resolvió" in client.next_prompt  # las amenazas pueden seguir
    assert "el mismo secreto si el protagonista aún no lo ha descubierto" in client.next_prompt
    setup, state = story.load_setup(), story.load_state()
    assert setup["mundo"]["nombre"] == world_name and setup["mundo"]["mision"] == "Negociar el fin del peaje"
    assert state["paso"] == 0 and state["aventura"] == 2 and "fin_aventura" not in state
    assert state["objetivo"] == "hablar con los pantaneros"
    assert all(setup[f"carta_{i}"] for i in (1, 2, 3))  # una tirada de la historia nueva para esta aventura
    assert "- acto1 · carta 1, misión 1: " in client.next_prompt and any("La tirada de esta aventura" in m for m in result["mensajes"])
    marks = [c for c in state["consecuencias"] if c]
    assert [m["texto"] for m in marks] == ["marcada"]  # la moderada se cura; la grave sigue
    book = {c.name: c for c in story.characters.all()}
    assert "Ilda" in book and book["Orsk"].sections["Quiere"] == "cobrar el peaje"  # nueva y de siempre
    assert book["Nela"].sections["Papel"].endswith("interés romántico")  # lo sigue siendo
    assert book["Tieva"].sections["Papel"] == ""  # sin papel en esta aventura
    assert "Ilda" in " ".join(setup["mundo"]["rostros"])


def test_aspecto_y_caracter_por_separado(tmp_path):
    from fabula.models.characters import LOOKS
    nuevo = {"nombre": "Lio", "quien": "barquero gruñón", "aspecto": "alto, con un parche en el ojo", "quiere": ""}
    client = WorldClient([analysis(presentes=[nuevo]), analysis(presentes=[nuevo | {"aspecto": ""}])])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    assert "aspecto (edad aproximada" in client.world_prompt
    play(controller, conv.id, "Hola")
    play(controller, conv.id, "Sigo")  # segunda aparición: nace su ficha, con el aspecto de la primera
    lio = next(c for c in controller.story(conv.id).characters.all() if c.name == "Lio")
    assert lio.description == "barquero gruñón" and lio.sections[LOOKS] == "alto, con un parche en el ojo"
    assert "Aspecto: alto, con un parche" in lio.card("")


def test_retratos_una_tanda_por_los_que_faltan(tmp_path):
    painted = []

    def painter(jobs):
        for path, text, seed in jobs:
            # sin aspecto (tu personaje, si no lo escribiste), lo que eres: «Who they are»
            assert ("Appearance (in Spanish)" in text or "Who they are (in Spanish)" in text) and seed >= 0
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"png")
            painted.append(path.name)

    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    controller.painter = painter
    conv = controller.create()
    controller.start_story(conv.id, ARIA)  # sin retratos elegidos: no se pinta nada
    controller.create_world(conv.id)
    assert controller.paint_portraits(conv.id) == {"pintados": []} and painted == []

    controller.start_story(conv.id, ARIA | {"imagenes": "sí"})
    controller.create_world(conv.id)
    result = controller.paint_portraits(conv.id)  # el tuyo va en la misma tanda que los rostros
    assert sorted(result["pintados"]) == ["Aria", "Bram", "Nela", "Orsk", "Tieva"] and result["faltan"] == 0
    assert sorted(painted) == ["bram.png", "nela.png", "orsk.png", "protagonista.png", "tieva.png"]
    assert result["protagonista"].startswith(f"/conversations/{conv.id}/retratos/protagonista.png")
    assert controller.paint_portraits(conv.id) == {"pintados": []}  # ya están: no se repintan
    sheet = next(p for p in controller.sheets(conv.id, spoilers=True)["personajes"] if p["nombre"] == "Nela")
    assert sheet["retrato"].startswith(f"/conversations/{conv.id}/retratos/nela.png?v=")
    assert controller.portrait_file(conv.id, "nela.png") is not None

    seeds = []
    controller.painter = lambda jobs: seeds.extend(seed for _, _, seed in jobs) or painter(jobs)
    assert controller.repaint_portrait(conv.id, "Nela")["retrato"].startswith(f"/conversations/{conv.id}/retratos/")
    controller.repaint_portrait(conv.id, "Nela")
    assert len(set(seeds)) == 2  # cada vez, otra semilla
    assert controller.repaint_portrait(conv.id, "Nadie") is None

    controller.create_world(conv.id)  # «Otro mundo»: los retratos del anterior se borran
    assert controller.portrait_file(conv.id, "nela.png") is None


def test_las_leves_se_curan_a_los_cinco_turnos(tmp_path):
    client = WorldClient([analysis()] * 10)
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"mecanicas": "no"})  # sin el reloj del clímax de por medio
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    hurt = {"gravedad": "leve", "tipo": "física", "texto": "un tobillo torcido", "turno": 1}
    bad = {"gravedad": "moderada", "tipo": "social", "texto": "mala fama", "turno": 1}
    story.save_state(story.load_state() | {"consecuencias": [hurt, None, bad, None, None, None]})
    story.save_state(story.load_state() | {"paso": 1, "turnos_en_paso": 0})  # pasado el prólogo, sin cambiar de paso
    for turn in ("uno", "dos", "tres", "cuatro"):  # turno 1: la acaba de recibir
        play(controller, conv.id, turn)
    assert story.load_state()["consecuencias"][0] is not None
    result = play(controller, conv.id, "cinco")  # turno 5: se cura
    assert story.load_state()["consecuencias"][0] is None
    assert any("Se te pasa: un tobillo torcido" in m["content"] for m in result["messages"])
    assert story.load_state()["consecuencias"][2] is not None  # la moderada sigue hasta el final de la aventura


def test_las_leves_tambien_se_curan_al_cambiar_de_paso(tmp_path):
    client = WorldClient([analysis() | {"paso_cumplido": True}] * 5)
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"mecanicas": "no"})
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    hurt = {"gravedad": "leve", "tipo": "física", "texto": "un tobillo torcido", "turno": 0}  # de antes
    story.save_state(story.load_state() | {"consecuencias": [hurt] + [None] * 5, "paso": 1, "turnos_en_paso": 0})
    play(controller, conv.id, "uno")  # la misión se cumple: cambia la escena y se cura
    assert story.load_state()["paso"] == 2 and story.load_state()["consecuencias"][0] is None


def test_la_trama_pone_los_pasos_el_camino_y_el_fallo():
    from fabula.controllers.chat import ChatController
    from fabula.models.world import parse
    from fabula.models.steps import adventure_steps
    world, _ = parse(WORLD_JSON)
    cards = [{"carta": "As de Oros", "invertida": False}] * 2 + [{"carta": "Dos de Copas", "invertida": False},
                                                                  {"carta": "Rey de Espadas", "invertida": True}]
    steps = adventure_steps(world, "Aria", "Nela", ["misterio", "romance"], cards)
    assert [t for t, _ in steps][1] == "El caso" and steps[-3][0] == "El giro" and steps[-2][0] == "La revelación"
    assert "un testigo que se abre" in steps[2][1] and "un momento con Nela" in steps[2][1]  # Copas del derecho + hilo
    assert "una pista contradictoria" in steps[3][1]  # Espadas invertida
    old = adventure_steps(world, "Aria")  # partidas de antes de las tramas: como siempre
    assert old[1][0] == "La misión" and "un peligro físico" in old[2][1]
    fail = {"palo": "Copas", "dificultad": "media", "resultado": "fallo"}
    told = ChatController._trial_message(fail, "", "", {"trama": ["romance"]}).content
    assert "se enfría" in told and "amenaza" not in told
    assert "la amenaza avanza" in ChatController._trial_message(fail | {"palo": "Oros"}, "", "", {}).content


def test_el_estilo_de_narrador_elegido_llega_al_narrador(tmp_path):
    client = StoryClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA | {"narrador": "noir", "prosa": "directa"})
    setup = controller.story(conv.id).load_setup()
    assert (setup["narrador"], setup["prosa"]) == ("noir", "directa")  # se guarda en historia.md
    play(controller, conv.id, "Empieza la historia")
    setup_msg = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    voice = client.received[-2].content
    assert "Voz de este turno: narrador noir" in voice and "con segundas" in voice and "Prosa directa" in voice
    assert "con segundas" not in setup_msg and "Prosa directa" not in setup_msg  # una sola vez por turno
    assert "Sin romance" not in setup_msg


def test_lo_que_pide_el_jugador_del_interes_romantico_manda(tmp_path):
    from fabula.models.world import ROMANCE_SIDE, romance_wish
    assert romance_wish(ARIA) == ""  # no escribió nada: lo decide la IA
    assert "«mi rival en el torneo»" in romance_wish(ARIA | {"interes": "mi rival en el torneo"})
    assert romance_wish(ARIA | {"interes": "mi rival", "romance": "no"}) == ""
    assert "tampoco el rival" in ROMANCE_SIDE  # puede serlo, pero no por defecto
    client = StoryClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA | {"interes": "guardián protector, reticente"})
    play(controller, conv.id, "Empieza la historia")
    setup_msg = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert "Interés romántico: " in setup_msg and "«guardián protector, reticente»" in setup_msg


def test_sin_romance_no_hay_interes_romantico(tmp_path):
    from fabula.models.world import wants_romance
    assert wants_romance(ARIA)  # «Dark romance» en las tramas
    assert not wants_romance(ARIA | {"romance": "no"})
    client = StoryClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA | {"romance": "no"})
    play(controller, conv.id, "Empieza la historia")
    setup_msg = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert "Sin romance" in setup_msg


def test_el_narrador_clasico_y_las_partidas_de_antes_no_cambian_nada():
    from fabula.models.narrator_prompt import voice_block
    import random as r
    for style, level in [("", ""), ("inventado", "")]:
        assert "Voz de este turno" not in voice_block(style, level, "", "", r.Random(0))
    assert "vocabulario neutro" in voice_block("clásico", "equilibrada", "", "", r.Random(0))  # Miguel, 6 dic


def test_el_pulso_lo_echa_python_con_topes_segun_el_ritmo(tmp_path):
    from fabula.models.world import parse
    controller, _ = make(tmp_path, StoryClient([]))
    world, _ = parse(WORLD_JSON)
    setup = ARIA | {"mundo": world}
    n = len(controller._steps(setup))
    controller.rng.random = lambda: 0.0  # el azar diría siempre «tensión»
    assert controller._pulse(setup, {"paso": 2}) == "tension"
    assert controller._pulse(setup, {"paso": 2, "pulso": ["tension", 2]}) == "respiro"  # equilibrado: 2 seguidas
    assert controller._pulse(setup | {"ritmo": "trepidante"}, {"paso": 2, "pulso": ["tension", 2]}) == "tension"
    assert controller._pulse(setup | {"ritmo": "tranquilo"}, {"paso": 2, "pulso": ["tension", 1]}) == "respiro"
    controller.rng.random = lambda: 0.99  # y ahora, siempre «respiro»
    assert controller._pulse(setup, {"paso": 2, "pulso": ["respiro", 1]}) == "respiro"
    assert controller._pulse(setup, {"paso": 2, "pulso": ["respiro", 2]}) == "tension"  # el conflicto no tarda
    assert controller._pulse(setup | {"ritmo": "trepidante"}, {"paso": 2, "pulso": ["respiro", 1]}) == "tension"
    assert controller._pulse(setup | {"ritmo": ""}, {"paso": 2, "pulso": ["respiro", 2]}) == "tension"  # partidas de antes
    # el prólogo, el giro, el clímax y las pruebas traen su propio pulso
    for state in ({"paso": 0}, {"paso": n - 3}, {"paso": n - 2}, {"paso": 2, "prueba": {"resultado": "fallo"}}):
        assert controller._pulse(setup, state) == ""


def test_el_narrador_recibe_nombres_libres_sin_los_que_ya_tienen_dueño(tmp_path):
    class NamesClient(WorldClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            data = super().chat_json(messages, schema, temperature, max_tokens)
            if "Diseñas el mundo" in messages[0].content:
                assert "nombres_libres" in schema["properties"]
                data = dict(data) | {"nombres_libres": ["Ramiro", "Orsk", "Elara", "Mira", "Lucía López", "ramiro"]}
            return data

    client = NamesClient([analysis(presentes=[MIRA]), analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    world = controller.story(conv.id).load_setup()["mundo"]
    assert world["nombres_libres"] == ["Ramiro", "Mira", "Lucía"]  # sin rostros, prohibidos ni repetidos
    play(controller, conv.id, "Empieza")  # aparece Mira: queda pendiente de ficha, así que ya tiene dueña
    "".join(controller.send(conv.id, "Sigo"))
    scene = scene_of(client)
    assert "Nombres libres: si aparece alguien nuevo, dale el primero de su género que encaje: Ramiro, Lucía." in scene


def test_la_descripcion_del_protagonista_guia_el_mundo_y_su_retrato(tmp_path):
    client = WorldClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    who = "la cartera del pueblo, que lee a escondidas las cartas ajenas; pelo rapado"
    controller.start_story(conv.id, ARIA | {"quien": who, "aspecto": ""})
    controller.create_world(conv.id)
    assert who in client.world_prompt and "deben encajar con ello" in client.world_prompt
    setup = controller.story(conv.id).load_setup()
    assert setup["quien"] == who  # se guarda en historia.md
    assert controller._protagonist(setup).sections["Aspecto"] == who  # sin aspecto en la ficha, su retrato la usa
    assert who in controller._setup_message(controller.story(conv.id)).content  # y el narrador la tiene presente


class NamesClient(FakeClient):
    def __init__(self, names):
        super().__init__()
        self.names, self.prompts = names, []

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.prompts.append(messages[0].content)
        return {"nombres": self.names}


def test_sugerir_nombres_para_el_protagonista(tmp_path):
    client = NamesClient(["Inés", " Bruna. ", "Elara", "Inés", "Nombre con demasiadas palabras", "Candela"])
    controller, _ = make(tmp_path, client)
    names = controller.suggest_names({"generos": ["Misterio"], "ambientacion": ["Años 20"], "pronombres": "elle"})
    assert names == ["Inés", "Bruna", "Candela"]  # sin los gastados (Elara), repetidos ni frases
    assert "Misterio, Años 20" in client.prompts[0] and "no marquen género" in client.prompts[0]


def test_el_personaje_se_crea_despues_del_mundo(tmp_path):
    from fabula.models.world import parse
    client = NamesClient(["Tadeo", "Brisa"])
    controller, store = make(tmp_path, client)
    conv = controller.create()
    sin_pj = ARIA | {"nombre": "", "quien": ""}
    assert controller.start_story(conv.id, sin_pj)
    assert store.get(conv.id).title == "Fantasía oscura / Dark romance"  # aún sin protagonista
    assert not controller.save_protagonist(conv.id, "Aria", "ella", "")  # sin mundo, todavía no
    world, _ = parse(WORLD_JSON)
    story = controller.story(conv.id)
    story.save_setup(story.load_setup() | {"mundo": world})
    assert controller.save_protagonist(conv.id, " Aria ", "ella", "ladrona que huye", "35 a 50 años")
    setup = story.load_setup()
    assert (setup["nombre"], setup["quien"], setup["edad"]) == ("Aria", "ladrona que huye", "35 a 50 años") and setup["mundo"]  # el mundo sigue
    assert store.get(conv.id).title == "Aria · Fantasía oscura / Dark romance"
    assert controller.suggest_names({"pronombres": "él"}, conv.id) == ["Tadeo", "Brisa"]
    assert world["estilo_nombres"] in client.prompts[0]  # los nombres suenan como los del mundo


def test_el_concepto_de_la_partida_llega_al_narrador(tmp_path):
    client = StoryClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    idea = "una ladrona roba el corazón de un dios dormido"
    assert controller.start_story(conv.id, ARIA | {"concepto": idea})
    assert controller.story(conv.id).load_setup()["concepto"] == idea
    play(controller, conv.id, "Empieza la historia")
    setup_msg = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert "Concepto de la historia: " + idea in setup_msg


class IdeasClient(FakeClient):
    def __init__(self):
        super().__init__()
        self.prompts = []

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.prompts.append(messages[0].content)
        return {"ideas": ["Una  farera   esconde a un fugitivo", "", "Un cartero lee cartas ajenas"]}


def test_sugerir_ideas_de_partida(tmp_path):
    client = IdeasClient()
    controller, _ = make(tmp_path, client)
    ideas = controller.suggest_concepts({"generos": ["Misterio"], "ambientacion": ["Pueblo o vida rural"], "registro": "amable"})
    assert ideas == ["Una farera esconde a un fugitivo", "Un cartero lee cartas ajenas"]
    assert "Misterio, Pueblo o vida rural" in client.prompts[0] and "Tono: amable" in client.prompts[0]


class LooksClient(FakeClient):
    def __init__(self):
        super().__init__()
        self.prompts = []

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.prompts.append(messages[0].content)
        return {"descripcion": "Treinta años, pelo rapado y una cicatriz en la ceja; abrigo de lona encerada."}


def test_proponer_la_descripcion_del_protagonista(tmp_path):
    from fabula.models.world import parse
    client = LooksClient()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA)
    assert controller.describe_protagonist(conv.id) is None  # sin mundo, todavía no
    world, _ = parse(WORLD_JSON)
    story = controller.story(conv.id)
    story.save_setup(story.load_setup() | {"mundo": world})
    assert controller.describe_protagonist(conv.id).startswith("Treinta años")
    assert world["nombre"] in client.prompts[0] and "Aria" in client.prompts[0]


def test_protagonista_menor_historia_para_todos_los_publicos():
    from fabula.models.world import age_rule, is_minor, minor_safe, wants_romance
    assert is_minor({"edad": "14 a 17 años"}) and is_minor({"edad": "una adolescente"}) and is_minor({"edad": "quince años"})
    assert not is_minor({"edad": "25 a 35 años"}) and not is_minor({})
    teen = minor_safe(ARIA | {"edad": "14 a 17 años", "registro": "oscuro", "obsesion": "siempre", "interes": "mi rival"})
    assert teen["generos"] == ["Fantasía oscura"]  # fuera Dark romance
    assert (teen["registro"], teen["intensidad"], teen["obsesion"], teen["romance"]) == ("drama", "media", "nunca", "no")
    assert not wants_romance(teen) and "menor de edad" in age_rule(teen)
    assert minor_safe(ARIA) == ARIA  # adulto: nada cambia


class DefinersClient(FakeClient):
    def __init__(self):
        super().__init__()
        self.prompts = []

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.prompts.append(messages[0].content)
        keys = schema["properties"]["definidores"]["required"]
        return {"definidores": {k: f"frase de {k}" for k in keys}, "lecturas": {k: f"lectura de {k}" for k in keys}}


def test_tirar_cartas_para_los_definidores(tmp_path):
    from fabula.models.world import parse
    client = DefinersClient()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA)
    assert controller.roll_definers(conv.id, {}) is None  # sin mundo, todavía no
    world, _ = parse(WORLD_JSON)
    story = controller.story(conv.id)
    story.save_setup(story.load_setup() | {"mundo": world})
    result = controller.roll_definers(conv.id, {"eres": "cartógrafa sin mapa"})
    assert [c["posicion"] for c in result["tirada"]] == ["pesa", "buscas"]  # lo escrito no saca carta
    assert result["definidores"] == {"eres": "cartógrafa sin mapa", "pesa": "frase de pesa", "buscas": "frase de buscas"}
    assert result["tirada"][0]["titulo"] == "Tu pasado" and result["tirada"][0]["lectura"] == "lectura de pesa"
    assert "cartógrafa sin mapa" in client.prompts[0] and "pesa:" in client.prompts[0]
    assert len(story.load_state()["tirada_personaje"]) == 2  # se guarda para el resumen


def test_la_voz_elegida_se_recuerda_al_final_de_cada_turno():
    from fabula.models.narrator_prompt import CLASSIC_SHAPES, voice_block, turn_shape
    import random as r
    noir = voice_block("noir", "elaborada", "", "", r.Random(0))
    assert "narrador noir" in noir and "Prosa elaborada" in noir and "Nadie esconde así las buenas noticias" in noir
    assert "Frases cortas" in noir and "frases más largas" not in noir  # noir + elaborada ya no se contradicen
    assert "Mantenla aunque" in noir
    assert "Forma de este turno" not in voice_block("noir", "", "", "", r.Random(0), epilogue=True)
    shapes = {turn_shape("clásico", "", r.Random(i)) for i in range(30)}
    assert len(shapes) > 4 and all(s.startswith(" Forma de este turno") for s in shapes)
    noir = {turn_shape("noir", "melancolico", r.Random(i)) for i in range(30)}
    assert len(noir) == len(CLASSIC_SHAPES) and all("Ritmo del tono: frases que se demoran" in s for s in noir)  # las formas de todos y su tono


def test_el_mundo_por_partes_para_la_pagina_y_sin_festivales_fijos():
    from fabula.models.world import parse, world_card, seeds, SCALE
    world, faces = parse(WORLD_JSON | {"interes_romantico": "rostro_cambia"})
    card = world_card(world, faces)
    assert card["nombre"] == world["nombre"] and len(card["amenazas"]) == 1 and world["amenaza_acecho"] not in str(card) and len(card["rostros"]) == 3
    assert [f["romance"] for f in card["rostros"]].count(True) == 1 and "secreto" not in card
    assert "festival" not in SCALE["cozy"] and seeds({"registro": "amable"}).split(". Para la misión")[0].count(",") == 2


def test_en_una_ambientacion_realista_los_nombres_son_reales(tmp_path):
    """Antes, siempre «inventados y raros»: terror en una ciudad de hoy con Caelum, Belenus e Ivoris."""
    from fabula.models.world import realistic
    from fabula.models import portraits
    from fabula.models.characters import LOOKS, Character
    assert realistic({"ambientacion": ["Contemporánea urbana"]}) and realistic({"ambientacion": ["Urbano"]})
    assert realistic({"ambientacion": [], "fantasia": "ninguna"})
    assert not realistic({"ambientacion": ["Contemporánea urbana", "Fantasía"]}) and not realistic({"ambientacion": []})
    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"ambientacion": ["Contemporánea urbana"]})
    controller.create_world(conv.id)
    assert "Nombres de personas reales y corrientes" in client.world_prompt and "Nombres inventados, raros" not in client.world_prompt
    controller.start_story(conv.id, ARIA | {"ambientacion": ["Fantasía"]})
    controller.create_world(conv.id)
    assert "Nombres inventados, raros" in client.world_prompt
    ilo = Character("Ilo", "herrero", {LOOKS: "calvo"})
    assert portraits.prompt(ilo, {"ambientacion": ["Contemporánea urbana"]}).startswith("A character portrait in")
    assert portraits.prompt(ilo, {"ambientacion": ["Fantasía"]}).startswith("A fantasy character portrait")


def test_las_cartas_de_las_tensiones_eligen_el_tipo_de_conflicto():
    from fabula.models.world import conflict_hint
    hint = conflict_hint({"posicion": "amenaza_vigente", "carta": "Seis de Oros", "invertida": True})
    assert "una herencia" in hint and "una deuda" in hint  # alguna vez sí, pero solo si lo trae Oros
    assert "un crimen" in conflict_hint({"posicion": "situacion", "carta": "Rey de Espadas", "invertida": False})
    assert conflict_hint({"posicion": "amenaza_acecho", "carta": "La Torre", "invertida": False}) == ""  # mayor
    assert conflict_hint({"posicion": "rostro_cambia", "carta": "As de Copas", "invertida": False}) == ""  # no es tensión


def test_la_tirada_de_la_historia_llega_al_mundo(tmp_path):
    from fabula.models.omens import cast_form
    import random
    client = WorldClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    # su tamaño depende de la duración (Miguel): corta 3, media 5, larga 10
    assert [len(controller.draw_story({"duracion": d})["tirada"]) for d in ("corta", "media", "larga")] == [3, 5, 10]
    drawn = controller.draw_story({"duracion": "media"})
    first = drawn["tirada"]
    assert [c["titulo"] for c in first][:2] == ["El aliado", "El antagonista"] and all(c["lectura"] for c in first)
    assert [c["acto"] for c in first] == ["Acto I · Planteamiento", "", "Acto II · Nudo", "", ""]  # media: dos actos
    again = controller.draw_story(drawn["cartas"] | {"duracion": "media"}, 2)["tirada"]
    assert again[0] == first[0] and again[2] == first[2]  # solo cambia la segunda
    assert controller.start_story(conv.id, ARIA | drawn["cartas"] | {"duracion": "media"})  # viajan con el formulario
    controller.create_world(conv.id)
    assert "- acto1 · carta 1, misión 1: El aliado" in client.world_prompt and "- t2 · carta 2, misión 2" in client.world_prompt
    assert "En elementos, para cada carta" in client.world_prompt
    assert first[0]["carta"].removesuffix(", invertida") in client.world_prompt
    cast = cast_form(["trama", "registro"], random.Random(1), minor=True)
    assert [c["campo"] for c in cast] == ["trama", "registro"] and cast[1]["valor"] != "oscuro"


def test_la_carta_del_acto_llega_al_empezar_su_parte():
    from fabula.models.world import parse
    from fabula.models.steps import prepare_event

    class Capture(FakeClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.prompt = messages[0].content
            return {"localizaciones": [], "momento": "algo", "cierre": "fin", "objetivo_parte": "seguir"}

    client = Capture()
    world, _ = parse(WORLD_JSON)
    part = {}
    prepare_event(client, ARIA | {"mundo": world}, "", 0, 0, "enlace", (), ("Enlace", "todo se une"), part,
                  "Acto II · Nudo: La Torre — un derrumbe")
    assert "Acto II · Nudo: La Torre" in client.prompt and part["objetivo"] == "seguir"
    # lo que escribió el jugador sigue pesando en los momentos y las partes: concepto, protagonista e interés
    setup = ARIA | {"mundo": world, "concepto": "una ladrona roba su propio recuerdo", "buscas": "volver a casa",
                    "interes": "un guardia que la persigue"}
    prepare_event(client, setup, "", 0, 0, "enlace", (), ("Enlace", "todo se une"), {}, "")
    assert all(w in client.prompt for w in ("roba su propio recuerdo", "volver a casa", "un guardia que la persigue"))


def test_la_personalidad_sale_de_una_carta_y_cambia_con_lo_que_haces(tmp_path):
    from fabula.models import persona
    client = StoryClient([analysis() | {"caracter": "se vuelve desconfiada tras la traición"}, analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"personalidad": "El Ermitaño, invertida"})
    assert controller.story(conv.id).load_setup()["personalidad"] == "El Ermitaño, invertida"
    play(controller, conv.id, "Empieza la historia")
    setup_msg = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert "Personalidad de partida: El Ermitaño, invertida: se aísla" in setup_msg and "no una jaula" in setup_msg
    assert controller.story(conv.id).load_state()["caracter"] == ["se vuelve desconfiada tras la traición"]
    client.received.clear()
    play(controller, conv.id, "Sigo")
    setup_msg = next(m.content for m in client.received if m.content.startswith("Tipo de historia"))
    assert "Cómo ha cambiado su forma de ser con lo que ha hecho: se vuelve desconfiada" in setup_msg
    assert persona.clean("Reina de Copas") == "" and len(persona.options()) == 22


def test_los_secundarios_nuevos_sacan_una_figura_del_tarot(tmp_path):
    from fabula.models import cast
    from fabula.models.characters import PROFILE
    nuevo = {"nombre": "Lio", "quien": "barquero gruñón", "aspecto": "", "quiere": ""}
    client = WorldClient([analysis(presentes=[nuevo]), analysis(presentes=[nuevo])])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "Hola")
    waiting = controller.story(conv.id).load_state()["pendientes"]["lio"]["perfil"]
    assert cast.profile(waiting) and any(cast.profile(waiting) in m.content for m in client.received)
    play(controller, conv.id, "Sigo")
    lio = next(c for c in controller.story(conv.id).characters.all() if c.name == "Lio")
    assert lio.sections[PROFILE] == waiting and "Perfil: " in lio.card("")
    sheet = next(c for c in controller.sheets(conv.id)["personajes"] if c["nombre"] == "Lio")
    assert sheet["perfil"]["carta"] == waiting  # la página la enseña boca abajo hasta que la gires
    assert controller.story(conv.id).load_state()["perfil_nuevo"] != waiting  # la siguiente persona, otra


def test_cada_mundo_abre_el_prologo_de_una_forma():
    from fabula.models.steps import opening
    forms = {opening({"nombre": f"Mundo {i}", "ubicacion": "un puerto"}) for i in range(40)}
    assert len(forms) > 5 and opening({"nombre": "Grisal"}) == opening({"nombre": "Grisal"})
    bard = [opening({"nombre": f"Mundo {i}"}, "bardo") for i in range(40)]
    assert any("taberna" in o or "leyenda" in o for o in bard)  # el estilo del narrador pesa en cómo se abre


def test_el_mundo_tiene_margen_para_no_cortarse(tmp_path):
    """Con 2000 tokens, el JSON del mundo (que ha crecido mucho) se cortaba a medias."""
    from fabula.models.world import WORLD_TOKENS, EVENT_TOKENS
    from fabula import config
    assert WORLD_TOKENS >= 3500 and EVENT_TOKENS >= 1500
    assert WORLD_TOKENS + 3000 <= config.CONTEXT_TOKENS  # y aún cabe el prompt en el contexto de Ollama


def test_cambiar_el_narrador_o_los_retratos_no_borra_el_mundo(tmp_path):
    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    assert not controller.update_settings(conv.id, {"narrador": "noir"})  # sin mundo, no hay nada que conservar
    controller.create_world(conv.id)
    world = controller.story(conv.id).load_setup()["mundo"]
    faces = len(controller.story(conv.id).characters.all())
    assert controller.update_settings(conv.id, ARIA | {"narrador": "noir", "imagenes": "sí", "generos": ["Terror"]})
    setup = controller.story(conv.id).load_setup()
    assert setup["mundo"] == world and len(controller.story(conv.id).characters.all()) == faces
    assert setup["narrador"] == "noir" and setup["imagenes"] == "sí"
    assert setup["generos"] == ARIA["generos"]  # lo que da forma al mundo no se cambia por aquí


def test_el_narrador_corta_la_tanda_de_retratos(tmp_path):
    from fabula.models.portraits import paint_each
    calls = []
    jobs = [(tmp_path / f"{n}.png", "x", 1) for n in "abc"]
    done = paint_each(lambda text, seed: calls.append(1) or b"png", jobs, stop=lambda: len(calls) >= 1)
    assert [p.name for p in done] == ["a.png"]  # el narrador quería la tarjeta: los demás, en la siguiente tanda
    controller, _ = make(tmp_path, WorldClient([]))
    with controller._text_turn():
        assert not controller._text_wants_gpu()  # ya la tiene: nadie espera
    assert controller._gpu_lock.acquire(blocking=False)
    controller._gpu_lock.release()


def test_con_la_ia_en_internet_el_texto_no_espera_a_los_retratos(tmp_path):
    controller, _ = make(tmp_path, WorldClient([]))
    controller.client.remote = object()  # DeepSeek o cualquier API: no usa la tarjeta gráfica
    with controller._gpu_lock:  # una tanda de retratos pintando
        with controller._text_turn():  # el narrador no se queda esperando
            assert not controller._text_wants_gpu()


def test_el_panel_guarda_los_secretos_y_muestra_tu_carta(tmp_path):
    controller, _ = make(tmp_path, WorldClient([analysis()] * 3))
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"personalidad": "El Ermitaño, invertida"})
    controller.create_world(conv.id)
    hidden = controller.sheets(conv.id)
    assert not {"secreto", "amenaza_acecho", "objetivo_final"} & set(hidden["mundo"])
    assert hidden["objetivo_parte"] == "" and hidden["amenaza"] == ""
    assert hidden["protagonista"]["personalidad"]["carta"].startswith("El Ermitaño")
    assert hidden["protagonista"]["personalidad"]["lectura"]
    shown = controller.sheets(conv.id, spoilers=True)
    assert "objetivo_final" in shown["mundo"]


def test_cambiar_el_narrador_en_mitad_de_la_partida(tmp_path):
    from fabula.views import web
    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"prosa": "elaborada", "mecanicas": "no"})
    controller.create_world(conv.id)
    web.controller, before = controller, web.controller
    try:
        r = web.update_settings(conv.id, web.StorySetup(narrador="noir"))  # la pestaña «Narrador» manda solo eso
    finally:
        web.controller = before
    assert r["ajustes"]["narrador"] == "noir"
    setup = controller.story(conv.id).load_setup()
    # solo cambia lo que se manda: la prosa y las mecánicas elegidas siguen igual (no vuelven a lo de por defecto)
    assert setup["narrador"] == "noir" and setup["prosa"] == "elaborada" and setup["mecanicas"] == "no"
    assert controller.voice_settings(conv.id) == {"narrador": "noir", "prosa": "elaborada", "intensidad": ARIA["intensidad"],
                                                 "ritmo": "equilibrado", "menor": False}


def test_mundo_sin_festivales_con_la_voz_del_narrador_y_rostros_sin_secretos():
    from fabula.models.world import parse, world_card, public_view, cliches, world_voice
    from fabula.models.ideas import SEEDS
    assert not any("festival" in s or "concurso" in s or "boda" in s for s in SEEDS["cozy"])
    assert "festivales" in cliches({"concepto": "un faro"}) and cliches({"concepto": "la feria del pueblo"}) == ""
    assert "vocabulario neutro" in world_voice({"narrador": "clásico"}) and "noir" in world_voice({"narrador": "noir"})
    world, faces = parse(WORLD_JSON)
    card = world_card(world, faces)
    assert all(set(f) == {"nombre", "quien", "contigo", "edad", "romance"} for f in card["rostros"])  # quién es, sin su papel ni sus motivos
    text = public_view(world, faces)
    for f in faces:
        assert f["papel"] not in text and (not f.get("oculta") or f["oculta"] not in text)


def test_los_papeles_de_los_rostros_se_sortean_y_los_elementos_pesan():
    import random as r
    from fabula.models import plots
    setup = {"trama": ["aventura"]}
    seen = {plots.deal_roles(setup, [], r.Random(i))["rostro_aprovecha"] for i in range(60)}
    assert len(seen) >= 5 and plots.PLOTS["aventura"]["roles"]["rostro_aprovecha"] in seen  # el de la trama, uno más
    from fabula.models import elements
    mentor = elements.CHARACTER_ROLES["mentor"][0][1]
    assert all(plots.deal_roles(setup, ["mentor"], r.Random(i))["rostro_cambia"] == mentor for i in range(10))
    # dos que quieren el mismo rostro: el segundo pasa a su siguiente preferencia
    both = elements.cast_roles(["mentor", "traicion"])
    assert both["rostro_cambia"][0] == "mentor" and both["rostro_acecho"][0] == "traicion"
    dealt = plots.deal_roles(setup, [], r.Random(3))
    assert plots.main(setup | {"papeles": dealt})["roles"] == dealt  # la partida usa los suyos
    for roles in [dealt, *(plots.deal_roles(setup, r.Random(i).sample(list(elements.CHARACTERS), 3), r.Random(i)) for i in range(30))]:
        texts = list(roles.values())  # se reconocen por el final del texto: ninguno puede acabar como otro
        assert not any(a != b and a.endswith(b) for a in texts for b in texts)
        assert not any(t.endswith("interés romántico") for t in texts)


def test_crear_el_mundo_guarda_los_papeles_sorteados(tmp_path):
    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    setup = controller.story(conv.id).load_setup()
    assert set(setup["papeles"]) == {"rostro_aprovecha", "rostro_acecho", "rostro_cambia"}


def test_elementos_de_giro_sembrados_en_el_mundo_y_personajes_como_rostros(tmp_path):
    import random as r
    from fabula.models import elements
    assert "fiesta" not in {k for i in range(200) for k in elements.choose({"elementos_modo": "sorpresa"}, r.Random(i))}
    line = elements.seed_line(["mentor", "objeto", "cuenta_atras"])
    assert "objeto misterioso" in line and "cuenta atrás" in line and "mentor" not in line
    assert elements.seed_line(["mentor"]) == ""
    decks = {"visiones": [f"c{i}" for i in range(50)], "descarte_visiones": []}
    dealt = elements.deal(["mentor", "objeto"], ["mision", "mision", "suceso"], decks, r.Random(1))
    assert {e["clave"]: e.get("rostro", False) for e in dealt} == {"mentor": True, "objeto": False}
    step = next(e["paso"] for e in dealt if e["clave"] == "mentor")
    assert "uno de los rostros" in " ".join(elements.narrator_lines(dealt, step))
    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"elementos_modo": "elegir", "elementos": ["mentor", "objeto"]})
    controller.create_world(conv.id)
    assert "objeto misterioso" in client.world_prompt  # el giro, sembrado desde el principio
    assert controller.story(conv.id).load_setup()["papeles"]["rostro_cambia"] == elements.CHARACTER_ROLES["mentor"][0][1]


def test_auditoria_creacion_sin_contradicciones_y_papeles_sin_destripar(tmp_path):
    import random as r
    from fabula.models import elements, world as w
    assert w.cliches({}, ["fiesta"]) == "" and w.cliches({}, []) != ""  # si sale la fiesta, no se prohíbe
    # el rival (rostro_acecho) cae en la mini-misión de su rostro
    faces = {1: "rostro_cambia", 2: "rostro_acecho", 4: "rostro_aprovecha"}
    decks = {"visiones": [f"c{i}" for i in range(50)], "descarte_visiones": []}
    for i in range(10):
        dealt = elements.deal(["rival"], ["prologo", "mision", "mision", "suceso", "mision", "climax"], decks, r.Random(i), faces)
        assert dealt[0]["paso"] == 2
    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"elementos_modo": "elegir", "elementos": ["profecia", "fiesta"]})
    controller.create_world(conv.id)
    assert "ni profecías" not in client.world_prompt and "nada de fiestas" not in client.world_prompt
    hidden = controller.sheets(conv.id)["personajes"]
    shown = controller.sheets(conv.id, spoilers=True)["personajes"]
    assert all(c["papel"] in ("", "interés romántico") for c in hidden) and any(c["papel"] for c in shown)


def test_cada_mundo_sortea_el_orden_de_los_rostros_y_la_revelacion(tmp_path):
    import random as r
    from fabula.models import world as w
    from fabula.models.steps import adventure_kinds
    shapes = [w.new_shape("larga", r.Random(i)) for i in range(40)]
    assert len({s["rotacion"] for s in shapes}) >= 4 and {s["revelacion"] for s in shapes} == {"trama", "secreto", "cercano"}
    assert {int(s["revelacion_en"]) for s in shapes} <= {1, 2, 3, 4}  # en las largas, nunca pegada al enlace ni al giro
    faces = w.mission_faces("larga", "rostro_acecho,rostro_cambia,rostro_aprovecha")
    assert faces[:3] == ["rostro_acecho", "rostro_cambia", "rostro_aprovecha"] and faces[-1] == "rostro_aprovecha"
    assert w.mission_faces("media") == ["rostro_cambia", "rostro_acecho", "rostro_aprovecha", "rostro_cambia", "rostro_aprovecha"]
    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"duracion": "media"})
    controller.create_world(conv.id)
    mundo = controller.story(conv.id).load_setup()["mundo"]
    assert set(mundo["rotacion"].split(",")) == set(w.FACE_ROTATION) and mundo["revelacion_en"].isdigit()
    kinds = adventure_kinds(mundo, "media")
    assert kinds.count("suceso") == 1 and kinds.count("mision") == 5  # media: dos actos, separados por el giro


def test_lugares_y_misiones_con_ideas_sorteadas():
    import random as r
    from fabula.models import world as w
    verbs = {w.objectives("recoger, destruir, entregar...", r.Random(i)) for i in range(20)}
    assert len(verbs) > 10 and all(v.endswith("...") and "recoger" in v for v in verbs)
    rules = {w.places_rule({"duracion": "media", "trama": ["aventura"]}, 2, w.ROLES) for _ in range(20)}
    assert len(rules) > 10 and all("tabernas" in t for t in rules)
    assert "Para la misión" in w.seeds({"registro": "oscuro"})
    from fabula.models import ideas as bags
    pools = bags.PLACE_SEEDS + [m for ms in bags.MISSION_SEEDS.values() for m in ms]
    assert not any(word in p for p in pools for word in w.FESTIVE_WORDS)


def test_tono_neutro_y_bolsas_de_ideas(tmp_path):
    from fabula.models import world as w
    from fabula.models.narrator_prompt import voice_block
    import random as r
    assert w.scale_rule({"registro": "neutro"}) == w.SCALE["neutro"] and "Para la misión" in w.seeds({"registro": "neutro"})
    client = WorldClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"registro": "neutro"})
    controller.create_world(conv.id)
    prompt = client.world_prompt
    assert "ideas de manías" in prompt and "Por ejemplo, del tipo" in prompt and "Para lo que se avecina" in prompt
    assert "solo ideas: varíalas" in prompt  # las bolsas son inspiración, no obligación
    assert "Para cerrar el turno, por ejemplo (sin abrir otro asunto)" in voice_block("noir", "", "neutro", "", r.Random(1), closing="x")
    assert "Un final posible" in w.ending_hint({"nombre": "Cendal"})
    from fabula.models import ideas as bags
    pools = bags.QUIRK_SEEDS + bags.SECRET_SEEDS + bags.THREAT_SEEDS + bags.ODD_SEEDS + bags.CLOSING_SEEDS + bags.ENDING_SEEDS
    assert not any(word in p for p in pools for word in w.FESTIVE_WORDS)


def test_cada_turno_sigue_al_anterior_y_el_cronista_no_repite_la_hora():
    """Miguel: los turnos no hilaban y el cronista citaba la hora en cada turno."""
    import random
    from fabula.models.narrator_prompt import NARRATOR_STYLES, STYLE_EXAMPLES, voice_block
    from fabula.models.world import intensities
    block = voice_block("cronista", "", "drama", intensities({})["intensa"], random.Random(1))
    assert "Arranca donde acabó tu turno anterior" in block and "no el hilo" in block
    assert block.index("Prioridad: lo que acaba de hacer o decir el jugador") < block.index("Forma de este turno")
    assert "Intensa no es repetir" in block  # al narrador sí; al creador del mundo, no
    assert "Intensa no es repetir" not in intensities({}, turn=False)["intensa"]
    assert "horas" not in NARRATOR_STYLES["cronista"] and "medianoche" not in STYLE_EXAMPLES["cronista"]
    assert "Continuidad" not in voice_block("cronista", "", "drama", "", random.Random(1), epilogue=True)


def test_el_dado_del_personaje_trae_ideas_variadas():
    """Miguel: las frases de «Tu personaje» salían siempre parecidas; ahora llevan ideas sorteadas de una bolsa."""
    import random
    from fabula.models.world import roll_definers
    from fabula.models.ideas import DEFINER_SEEDS

    class C:
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.prompt = messages[0].content
            return {"definidores": {"pesa": "x"}, "lecturas": {"pesa": "y"}}
    c = C()
    roll_definers(c, {"mundo": {"nombre": "M"}}, [{"posicion": "pesa", "carta": "La Torre", "invertida": False}],
                  {"eres": "cartógrafa", "pesa": "", "buscas": ""}, random.Random(3))
    assert "Ideas para pesa:" in c.prompt and "Ideas para eres" not in c.prompt and "inventa otras" in c.prompt
    assert all(len(v) >= 20 for v in DEFINER_SEEDS.values())


def test_el_analista_comprueba_un_objetivo_claro_y_el_narrador_no_lista_lugares():
    """Miguel: demasiadas menciones a lugares y dudas sobre cómo se da un objetivo por cumplido."""
    from fabula.models.world import narrator_view
    from fabula.models.steps import step_goal
    guide = "Viaje hasta La Abadía; por el camino, algo. Luego, escena allí. Objetivo: encontrar el badajo. En esta parte…"
    assert step_goal("La Abadía", guide, "mision") == "encontrar el badajo (en La Abadía)"
    assert step_goal("El giro", "Alguien te traiciona. Y más.", "suceso") == "que haya ocurrido esto: Alguien te traiciona"
    assert step_goal("El giro", "x", "suceso", "Nela huye con el mapa.") == "que haya ocurrido esto: Nela huye con el mapa"
    world = {"nombre": "M", "situacion": "s", "amenaza_vigente": "a", "amenaza_acecho": "b", "estilo_nombres": "e",
             "mision": "m", "secreto": "x", "localizaciones": ["La Abadía: campanas | Objetivo: encontrar el badajo"]}
    assert "La Abadía" not in narrator_view(world)


def test_cuanto_se_describe_el_lugar_depende_del_narrador_y_la_prosa():
    """Miguel: según el narrador, más o menos descripción de dónde estamos al empezar."""
    from fabula.models.steps import place_detail, PLACE_DETAIL
    assert place_detail("bardo") == PLACE_DETAIL[2] and place_detail("romántico") == PLACE_DETAIL[0]
    assert place_detail("noir", "directa") == PLACE_DETAIL[0] and place_detail("", "elaborada") == PLACE_DETAIL[2]
    assert place_detail("bardo", "elaborada") == PLACE_DETAIL[2]


def test_el_interes_romantico_respeta_el_genero_pedido():
    """Miguel: «que respete el género del love interest»: se comprueba en código, no solo se pide."""
    from fabula.models.world import respect_romance_gender, wanted_pronouns, places_rule
    assert wanted_pronouns({"interes": "una señora mayor con genio"}) == "ella"
    assert wanted_pronouns({"interes": "un chico tímido"}) == "él" and wanted_pronouns({"interes": "alguien listo"}) == ""
    assert wanted_pronouns({"interes": "una chica", "interes_pronombres": "elle"}) == "elle"
    roles = {"rostro_aprovecha": "a", "rostro_acecho": "b", "rostro_cambia": "c"}
    data = {"interes_romantico": "rostro_cambia", "estilo_nombres": "cortos",
            "rostro_aprovecha": {"nombre": "Lena", "pronombres": "ella"},
            "rostro_acecho": {"nombre": "Bram", "pronombres": "él"},
            "rostro_cambia": {"nombre": "Nela", "pronombres": "ella"}, "situacion": "Nela vigila el puerto."}
    out = respect_romance_gender(None, data, {"interes": "un hombre serio"}, roles)
    assert out["interes_romantico"] == "rostro_acecho"  # otro rostro ya era como se pedía

    class C:
        def chat_json(self, *a, **k):
            return {"nombre": "Nilo", "aspecto": "hombre joven", "pronombres": "él"}
    data["rostro_acecho"]["pronombres"] = "ella"
    out = respect_romance_gender(C(), data, {"interes_pronombres": "él"}, roles)
    assert out["rostro_cambia"]["nombre"] == "Nilo" and out["rostro_cambia"]["pronombres"] == "él"
    assert out["situacion"] == "Nilo vigila el puerto."  # el nombre nuevo, en todo el mundo
    assert "Nombres de lugar variados" in places_rule({}, 3, roles)


def test_el_prologo_presenta_a_alguien_segun_el_narrador():
    """Miguel: la primera escena te soltaba sin nada; ahora presenta a alguien de tu vida, más o menos según la voz."""
    from fabula.models.steps import people_detail, PEOPLE_DETAIL, step_goal
    assert people_detail("noir") == PEOPLE_DETAIL[0] and people_detail("romántico") == PEOPLE_DETAIL[2]
    assert people_detail("") == PEOPLE_DETAIL[1]
    assert step_goal("Prólogo", "Este turno, 160-220 palabras.", "prologo") == ""


def test_estructura_de_la_historia_para_depurar(tmp_path):
    """Miguel: en el resumen del mundo, bajo spoiler, ver cómo está montada la historia."""
    client = WorldClient([analysis()] * 4)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    assert controller.structure(conv.id) is None
    controller.start_story(conv.id, ARIA | {"duracion": "media"})
    controller.create_world(conv.id)
    s = controller.structure(conv.id)
    assert s["pasos"][0]["titulo"] == "Prólogo" and s["pasos"][0]["actual"] and s["secreto"]
    assert any(p["tipo"] == "mision" and p["rostro"] for p in s["pasos"]) and s["papeles"]
    assert s["pasos"][-1]["parte"] > 1


def test_raza_solo_si_se_pide_y_rostros_por_su_oficio():
    """Miguel: todos humanos salvo que lo pida; en el paso Mundo, de los rostros solo su lugar en el mundo."""
    from fabula.models.world import age_rule, role_line, RACE_RULE
    assert RACE_RULE in age_rule({"edad": "25 a 35 años"}) and RACE_RULE in age_rule({"edad": "14 a 17 años"})
    assert role_line({"oficio": "farera del puerto", "quien": "farera; habla sola"}) == "farera del puerto"
    assert role_line({"quien": "contrabandista viejo, se rasca la barba"}) == "contrabandista viejo"


def test_el_genero_de_cada_personaje_queda_fijo(tmp_path):
    """Miguel: el narrador cambiaba él/ella a mitad de historia. Cada turno recibe el género fijo de todos."""
    client = WorldClient([analysis(presentes=[{"nombre": "Bram", "quien": "", "quiere": ""}]) | {"lugar": "El Muelle Mudo"},
                          analysis()] * 3)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "Empieza la historia")
    play(controller, conv.id, "Sigo")
    scene = next(m.content for m in reversed(client.received) if "Género fijo" in m.content)
    line = next(l for l in scene.splitlines() if l.startswith("Género fijo"))
    assert "Orsk (él)" in line and "Tieva (ella)" in line


def test_ideas_y_estructuras_propias_de_la_ambientacion():
    """Miguel: ideas y estructuras narrativas que solo salen en su ambientación."""
    import random
    from fabula.models.world import setting_seeds, seeds
    from fabula.models.ideas import SETTING_SEEDS
    cyber = setting_seeds({"ambientacion": ["Cyberpunk"]}, random.Random(1))
    assert "Propias de la ambientación" in cyber and "Una forma de historia" in cyber
    assert any(e in cyber for e in SETTING_SEEDS["cyberpunk"]["estructuras"])
    assert not any(i in cyber for i in SETTING_SEEDS["rural"]["ideas"])
    assert setting_seeds({"ambientacion": ["Inventada por mí"]}) == ""
    for label in ("Fantasía", "Ciencia ficción", "Cuento de hadas", "Postapocalíptica", "Histórica",
                  "Contemporánea urbana", "Pueblo o vida rural", "Instituto o universidad", "Guerra"):
        assert setting_seeds({"ambientacion": [label]}), label
    assert "Propias de la ambientación" in seeds({"ambientacion": ["Guerra"], "registro": "drama"})


def test_la_forma_de_la_aventura_depende_de_lo_elegido():
    """Miguel: duración = complejidad, trama = grandes momentos, ambientación = un momento propio, ritmo = misiones."""
    import random
    from fabula.models.world import new_shape
    from fabula.models.steps import adventure_kinds, adventure_steps
    from fabula.controllers.turn_prompt import step_turns
    base = {"nombre": "M", "situacion": "s", "amenaza_vigente": "a", "amenaza_acecho": "b", "objetivo": "o",
            "motivo": "m", "ubicacion": "u", "mision": "mi", "rostro_mision": "", "rostros": [], "localizaciones": []}
    rng = random.Random(4)
    # Miguel (7 dic): un acto en la corta, dos en la media, tres en la larga; sin subtrama ni segunda revelación
    short = base | new_shape("corta", rng, {"trama": ["aventura"]})
    assert adventure_kinds(short, "corta") == ["prologo", "mision", "mision", "suceso", "mision", "climax", "despues"]
    medium = base | new_shape("media", rng, {"trama": ["misterio"]})
    assert adventure_kinds(medium, "media") == ["prologo"] + ["mision"] * 2 + ["suceso"] + ["mision"] * 3 + ["climax", "despues"]
    long = base | new_shape("larga", rng, {"trama": ["aventura"], "ambientacion": ["Cyberpunk"]})
    assert long["momento_ambiente"] and "subtrama" not in long and "segunda_revelacion" not in long
    guides = " ".join(g for _, g in adventure_steps(long, "Aria", duration="larga"))
    assert "Subtrama" not in guides and "En esta ambientación, con el giro" in guides
    kinds = adventure_kinds(long, "larga")
    assert kinds.count("suceso") == 3 and kinds.count("mision") == 10  # enlace, una revelación y giro
    assert kinds[4] == "suceso" and kinds[kinds.index("climax") - 3] == "suceso"  # acto I de 3, acto III de 2
    # los mundos de antes siguen con su forma
    old_short = base | {"rotacion": short["rotacion"], "forma": "2"}
    assert adventure_kinds(old_short, "corta").count("suceso") == 2
    assert step_turns({"ritmo": "tranquilo"})[0] > step_turns({"ritmo": "trepidante"})[0]


def test_tipos_de_romance_cambian_la_trama_las_fases_y_los_finales():
    from fabula.models import plots, romance
    from fabula.models.steps import adventure_steps, adventure_kinds
    assert romance.detect("mi ex de la universidad") == "segunda"
    assert romance.detect("mi peor enemiga") == "enemigos"
    assert romance.detect("alguien amable") == ""
    setup = {"trama": ["romance"], "romance_tipo": "fingido"}
    main = plots.main(setup)
    assert main["tipo"] == "Trato fingido" and "trato" in main["giro"]
    assert "{romance}" not in main["vigente"] + main["acecho"] + main["actitud"]
    assert plots.main({"trama": ["romance"]}).get("tipo") is None  # partidas de antes: la plantilla de siempre
    world = {"ubicacion": "un pueblo", "amenaza_vigente": "x.", "amenaza_acecho": "la boda.", "objetivo": "ir",
             "motivo": "porque sí", "rostro_mision": "Ana", "mision": "algo", "objetivo_final": "ser feliz",
             "localizaciones": ["Plaza: una plaza | Objetivo: hablar"], "rostros": []}
    steps = adventure_steps(world, "Leo", "Ana", plots.resolve(setup), duration="corta")
    kinds = adventure_kinds(world, "corta")
    missions = [g for (t, g), k in zip(steps, kinds) if k == "mision"]
    assert "Vínculo con Ana: chispa" in missions[0]
    climax = next(g for (t, g), k in zip(steps, kinds) if k == "climax")
    assert "Finales posibles" in climax and "agridulce" in climax and "Ana" in climax
    assert not any("Vínculo" in g for g in adventure_steps(world, "Leo", "", plots.resolve(setup), duration="corta"))


def test_la_charla_no_llama_al_arbitro_pero_mentir_si(tmp_path):
    client = WorldClient([analysis(), {"riesgo": False, "aptitud": "empatía", "dificultad": "media", "motivo": ""}])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    controller.save_player(conv.id, [0, 1, 2, 1], ["", "", "", ""], {})
    calls = len(client.analyst_calls)
    assert controller.judge(conv.id, "«¿Qué tal el viaje?», le pregunto sonriendo") == {"riesgo": False}
    assert len(client.analyst_calls) == calls  # una charla: sin llamada a la IA
    controller.judge(conv.id, "«Soy su prima», miento al guardia")
    assert len(client.analyst_calls) == calls + 1  # mentir sí puede tener riesgo


def test_cada_trama_tiene_tipos_que_cambian_su_arco():
    import random
    from fabula.models import plot_types, plots
    assert plot_types.detect("misterio", "una niña desapareció en el bosque") == "desaparicion"
    assert plot_types.detect("cozy", "salvar la librería del pueblo") == "salvar"
    for key, kinds in plot_types.TYPES.items():
        assert key in plots.PLOTS and len(kinds) >= 4
        for t in kinds.values():
            assert all(t[f] for f in plot_types.FIELDS)
            assert "{acecho}" in t["giro"] and "{adversario}" in t["revelacion"][1]
            assert not any("{" in t[f] for f in ("vigente", "acecho", "tension", "actitud"))
            assert not any(w in str(t).lower() for w in ("fiesta", "festival", "verbena"))
    main = plots.main({"trama": ["terror"], "trama_tipo": "caza"})
    assert main["tipo"] == "Algo caza" and "presa" in main["giro"]
    assert plots.main({"trama": ["terror"]}).get("tipo") is None
    rng = random.Random(3)
    assert {plot_types.choose("thriller", {}, rng, avoid="topo") for _ in range(30)} <= set(plot_types.TYPES["thriller"]) - {"topo"}
    assert plot_types.choose("un exilio", {}, rng) == ""
    # todas las tramas del formulario tienen tipos (las seis de plots_more también, Miguel 7 dic)
    assert set(plot_types.TYPES) == set(plots.PLOTS) - {"romance"}  # el romance, en romance.py


def test_los_tipos_dan_una_meta_clara_y_se_detectan_bien():
    import random
    from fabula.models import plot_types, plots, romance
    from fabula.models.world import plot_fields
    # cada trama y cada tipo traen su meta, que da forma al objetivo final
    assert all(p["meta"] for p in plots.PLOTS.values())
    assert all(t["meta"] for t in romance.TYPES.values())
    fields = plot_fields({"trama": ["aventura"], "trama_tipo": "rescate"})
    assert "sacar a [la persona]" in fields["final"] and "(El rescate)" in fields["plot"]
    assert "interés romántico" in plot_fields({"trama": ["romance"], "romance_tipo": "amigos"})["final"]
    assert "{romance}" not in plot_fields({"trama": ["romance"]})["final"]
    # palabras corrientes ya no eligen tipo; la que más coincide gana
    assert plot_types.detect("aventura", "Una chica que busca venganza en su pueblo") == ""
    assert plot_types.detect("terror", "algo raro pasa en el pueblo") == ""
    assert plot_types.detect("terror", "una secta hace un ritual en el pueblo") == "comunidad"
    assert plot_types.detect("venganza", "vuelvo años después a vengar a mi hermana") in {"deuda", "regreso"}
    assert plot_types.detect("golpe", "un último trabajo antes de retirarme: el casino") in {"ultimo", "imposible"}
    assert romance.detect("mi ex de hace años") == "segunda" and romance.detect("le gusta explorar") == ""
    # al azar, no sale un tipo que repita un elemento de la tirada
    rng = random.Random(1)
    got = {plot_types.choose("thriller", {}, rng, chosen_elements=["cuenta_atras", "traicion"]) for _ in range(40)}
    assert got and not got & {"cuenta_atras", "topo"}
    # pero si el jugador lo pide, manda lo suyo
    assert plot_types.choose("thriller", {"concepto": "una bomba y una cuenta atrás"}, rng,
                             chosen_elements=["cuenta_atras"]) == "cuenta_atras"
    assert plot_types.label("misterio", "desaparicion") == "Misterio · La desaparición"
    assert plot_types.label("un exilio") == "Un exilio"


def test_el_analista_no_reescribe_a_quien_ya_tiene_ficha():
    from fabula.models.analyst import analyze
    client = StoryClient([analysis()])
    analyze(client, "Hola", "Mira sonríe.", None, known=["Mira"])
    assert "Ya tienen ficha (Mira): para ellos, quien, aspecto y quiere \"\"" in client.analyst_calls[-1]
    client = StoryClient([analysis()])
    analyze(client, "Hola", "Mira sonríe.", None)
    assert "tienen ficha" not in client.analyst_calls[-1]


def test_la_ambientacion_sortea_una_forma_que_pesa_en_los_pasos():
    import random
    from fabula.models import plots
    from fabula.models.ideas import SETTING_SEEDS
    from fabula.models.world import new_shape, setting_seeds
    from fabula.models.steps import adventure_steps, adventure_kinds
    rural = SETTING_SEEDS["rural"]["estructuras"]
    shape = new_shape("media", random.Random(1), {"ambientacion": ["Pueblo o vida rural"], "trama": ["terror"]})
    assert shape["estructura_ambiente"] in rural
    gangs = {new_shape("media", random.Random(i), {"ambientacion": ["Cyberpunk"], "trama": ["thriller"],
                                                   "trama_tipo": "falso_culpable"}).get("estructura_ambiente")
             for i in range(40)}
    assert "el encargo que te convierte en el objetivo" in gangs
    assert not new_shape("media", random.Random(1), {"ambientacion": ["Western"]}).get("estructura_ambiente")
    assert "manda" in setting_seeds({"ambientacion": ["rural"], "estructura_ambiente": rural[0]}) and rural[0] in \
        setting_seeds({"ambientacion": ["rural"], "estructura_ambiente": rural[0]})
    world = {"ubicacion": "un pueblo", "amenaza_vigente": "x.", "amenaza_acecho": "la riada.", "objetivo": "ir",
             "motivo": "porque sí", "rostro_mision": "Ana", "mision": "algo", "localizaciones": [], "rostros": [],
             "forma": "2", "estructura_ambiente": rural[1]}
    steps = adventure_steps(world, "Leo", "", plots.resolve({"trama": ["terror"]}), duration="corta")
    events = [g for (t, g), k in zip(steps, adventure_kinds(world, "corta")) if k == "suceso"]
    assert all(rural[1] in g for g in events)


def test_las_tramas_del_formulario_tienen_plantilla_fija():
    from fabula.models import plots
    from fabula.models.plots_more import MORE
    labels = ["Venganza", "Golpe o atraco", "Secretos de familia", "Intriga política", "Supervivencia", "Competición"]
    assert [plots.detect([g])[0] for g in labels] == list(MORE)
    assert plots.detect(["Thriller"]) == ["thriller"] and plots.detect(["Un exilio"]) == ["un exilio"]
    shape = set(plots.PLOTS["aventura"])
    for key, p in MORE.items():
        assert set(p) == shape, key
        assert set(p["camino"]) == set(p["fallo"]) == {"Copas", "Espadas", "Bastos", "Oros"} and len(p["pasos"]) == 3
        assert set(p["roles"]) == set(plots.PLOTS["aventura"]["roles"])
        assert "{acecho}" in p["giro"] and "{acecho}" in p["enlace"][1] and "{adversario}" in p["revelacion"][1]
        assert not any(w in str(p).lower() for w in ("fiesta", "festival", "verbena"))
    # las partidas de antes con la trama inventada por la IA la conservan
    old = {"trama": ["venganza"], "tramas_libres": {"venganza": plots.PLOTS["aventura"] | {"motor": "inventada"}}}
    assert plots.main(old)["motor"] == "inventada" and plots.main({"trama": ["venganza"]})["pasos"][0] == "La deuda"


def test_los_rostros_dicen_que_tienen_que_ver_contigo():
    from fabula.models.world import _PERSON, _person, world_card
    assert "contigo" in _PERSON["required"]
    face = _person({"nombre": "Oier", "oficio": "barquero", "contigo": "te debe un favor", "quien": "x"}, "rostro_cambia")
    world = {"nombre": "B", "situacion": "s", "amenaza_vigente": "v", "amenaza_acecho": "a", "ubicacion": "u",
             "objetivo": "o", "mision": "m", "localizaciones": []}
    card = world_card(world, [face])
    assert card["rostros"][0]["contigo"] == "te debe un favor" and "lugares" in card


def test_los_rostros_del_mundo_llevan_su_edad():
    from fabula.models.world import face_age
    assert face_age({"edad": "34"}) == "34" and face_age({"edad": "unos 40 años"}) == "40"
    assert face_age({"aspecto": "mujer de 52 años, delgada"}) == "52" and face_age({"aspecto": "joven"}) == ""


def test_la_partida_avisa_de_que_carta_de_acto_toma_el_relevo():
    from fabula.models import omens
    setup = {"carta_acto1": "El Loco", "carta_acto2": "La Luna, invertida", "carta_acto3": "El Sol"}
    assert omens.act_start(setup, 1) == "" and omens.act_start(setup, 3) == ""
    assert omens.act_start(setup, 2) == "Acto II · Nudo, con La Luna, invertida"
    assert omens.act_start(setup, 4) == "Acto III · Desenlace, con El Sol" and omens.act_start({}, 2) == ""


def test_el_mundo_se_crea_con_su_tipo_de_arranque(tmp_path):
    """Miguel: las introducciones se parecían todas. El arranque elegido llega al mundo, se guarda y cambia el prólogo;
    con «sorpresa», uno distinto del de la partida anterior."""
    client = WorldClient([analysis()] * 4)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"duracion": "media", "comienzo": "forastero"})
    result = controller.create_world(conv.id)
    assert "nadie le conoce" in client.world_prompt and result["mundo"]["comienzo"] == "Forastero"
    world = controller.story(conv.id).load_setup()["mundo"]
    assert world["comienzo"] == "forastero"
    other = controller.create()
    controller.start_story(other.id, ARIA | {"duracion": "media"})
    controller.create_world(other.id)
    assert controller.story(other.id).load_setup()["mundo"]["comienzo"] not in ("forastero", "")


def test_reto_de_mision_se_supera_con_una_prueba(tmp_path):
    from fabula.controllers.turn_prompt import TurnPrompt
    tp = TurnPrompt.__new__(TurnPrompt)
    tp._kinds = lambda s: ["prologo", "mision", "climax"]
    setup = {"mundo": {"aptitudes": [1]}}
    import fabula.controllers.turn_prompt as m
    real, m.aptitudes = m.aptitudes, lambda w: [1]
    try:
        state = {"paso": 1, "turnos_en_paso": 1, "objetivo": "entrar en el faro"}
        assert tp._challenge_due(setup, state, "")
        assert not tp._challenge_due(setup, state, "rol")  # charlando, no
        assert not tp._challenge_due(setup | {"mecanicas": "no"}, state, "")  # sin mecánicas, no
        assert not tp._challenge_due(setup, state | {"reto": {"paso": 1}}, "")  # uno por misión
    finally:
        m.aptitudes = real

    verdict = {"riesgo": False, "aptitud": "vigor", "dificultad": "media", "motivo": "pasar al guardia",
               "estorba": False, "percepcion": False, "reto": True}
    client = WorldClient([verdict, analysis(), analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    state = story.load_state()
    state["reto"] = {"paso": state.get("paso", 0), "texto": "entrar en el faro", "superado": False, "turno": 0}
    story.save_state(state)
    v = controller.judge(conv.id, "Me cuelo por la ventana del faro")
    assert v["riesgo"] and "reto" not in v  # intentar superar el obstáculo siempre es prueba
    assert "entrar en el faro" in client.analyst_calls[-1]
    dealt = controller.start_trial(conv.id, v["palo"], v["dificultad"])
    t = story.load_state()["prueba"]
    assert t.get("reto")
    played = controller.play_card(conv.id, dealt["mano"][0])
    if played["resultado"] == "total":
        assert story.load_state()["reto"]["superado"] and any("Superas el obstáculo" in m for m in played["mensajes"])
    elif played["resultado"] == "fallo":
        assert not story.load_state()["reto"]["superado"]


def test_mision_cumplida_da_un_punto_de_ficha(tmp_path):
    """Miguel: a veces el personaje gana puntos. Al cumplir una misión (no al pasarla por tiempo), un punto
    a elegir; se sugiere la aptitud que más usaste en sus pruebas, y nunca se pasa de APTITUDE_TOP."""
    from fabula.models.world import APTITUDE_TOP, aptitudes, raise_aptitude
    assert raise_aptitude(["Bastos: Vigor (2) — cerraduras"], "Bastos") == ["Bastos: Vigor (3) — cerraduras"]
    assert raise_aptitude([f"Bastos: Vigor ({APTITUDE_TOP})"], "Bastos") is None

    controller, _ = make(tmp_path, WorldClient([analysis()]))
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    setup, state = story.load_setup(), story.load_state()
    state["usadas"] = {"Copas": 2, "Bastos": 1}
    offer = controller._offer_improvement(setup, state)
    assert "Misión cumplida" in offer and state["mejora"]["sugerida"] == "Copas" and state["usadas"] == {}
    story.save_state(state)
    assert controller.improvement(conv.id)["sugerida"] == "Copas"
    before = next(a["puntos"] for a in aptitudes(setup["mundo"]) if a["palo"] == "Copas")
    done = controller.improve(conv.id, "Copas")
    assert next(a["puntos"] for a in done["aptitudes"] if a["palo"] == "Copas") == before + 1
    assert controller.improvement(conv.id) is None and controller.improve(conv.id, "Copas") is None  # una vez
    assert controller._offer_improvement(setup | {"mecanicas": "no"}, {}) == ""  # sin mecánicas, no


def test_los_puntos_se_ganan_al_cumplir_no_por_tiempo(tmp_path):
    done = analysis() | {"paso_cumplido": True}
    client = WorldClient([analysis(), done] + [analysis()] * 40)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    play(controller, conv.id, "prólogo")
    kinds = controller._kinds(story.load_setup())
    play(controller, conv.id, "uno")  # cumplida al primer turno: pasa ya
    assert kinds[1] == "mision"
    assert story.load_state()["paso"] == 2 and story.load_state().get("mejora") is not None
    assert controller.improve(conv.id, "Bastos")
    for i in range(12):  # sin cumplir: pasa por tiempo y no da punto
        play(controller, conv.id, f"vuelta {i}")
    assert story.load_state().get("mejora") is None


def test_objeto_especial_da_una_carta_mas_y_se_pierde(tmp_path):
    """Miguel: objetos únicos conseguidos en la historia que dan bono a la aptitud que encaja (relics.py)."""
    from fabula.models import relics
    from fabula.models.world import aptitudes
    assert relics.parse({"objeto": "el revólver del abuelo", "aptitud": "vigor"}) == ("el revólver del abuelo", "Bastos")
    assert relics.parse({"objeto": "un libro", "aptitud": "empatia"}) == ("un libro", "Copas")
    assert relics.parse({"objeto": "", "aptitud": "vigor"}) is None
    got = analysis() | {"consigues": ["el revólver del abuelo"],
                        "especial": {"objeto": "el revólver del abuelo", "aptitud": "vigor"}}
    verdict = {"riesgo": True, "aptitud": "vigor", "dificultad": "media", "motivo": "disparar",
               "estorba": False, "percepcion": False, "objeto": "revólver del abuelo"}
    lost = analysis() | {"pierdes": ["el revólver del abuelo"]}
    client = WorldClient([got, verdict, lost])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    play(controller, conv.id, "Cojo el revólver")
    assert story.load_state()["especiales"] == [{"objeto": "el revólver del abuelo", "palo": "Bastos"}]
    assert "el revólver del abuelo" in story.load_state()["hechos"]["llevas"]
    assert controller.sheets(conv.id)["protagonista"]["especiales"][0]["aptitud"] == "Vigor"
    v = controller.judge(conv.id, "Le apunto con el revólver")
    assert "revólver del abuelo" in client.analyst_calls[-1]  # el árbitro conoce sus objetos especiales
    dealt = controller.start_trial(conv.id, v["palo"], v["dificultad"])
    points = next(a["puntos"] for a in aptitudes(story.load_setup()["mundo"]) if a["palo"] == "Bastos")
    assert dealt["objeto"] == "el revólver del abuelo" and len(dealt["mano"]) == max(1, points + 2 + 1)
    controller.play_card(conv.id, dealt["mano"][0])
    story.save_state(story.load_state() | {"prueba": {}})
    play(controller, conv.id, "Lo tiro al río")
    assert story.load_state()["especiales"] == []


def test_no_hay_objeto_especial_si_no_lo_consigues(tmp_path):
    """Partida de Mei: «ayúdame con este regulador» no te lo da; el analista lo marcó especial sin conseguirlo."""
    client = WorldClient([analysis() | {"consigues": [], "especial": {"objeto": "regulador", "aptitud": "ingenio"}}])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    play(controller, conv.id, "Le digo que le ayudo")
    assert story.load_state().get("especiales", []) == []
    assert "regulador" not in story.load_state()["hechos"]["llevas"]


def test_el_narrador_ve_siempre_sus_dos_ultimos_turnos_aunque_esten_resumidos_o_no_quepan():
    # tanda 3 con Gemma: el resumen cubría casi todo y lo fijo «llenaba» la ventana; el narrador no veía su turno anterior
    conv = Conversation("x" * 30000)
    for i in range(6):
        conv.add("user", f"jugador {i}")
        conv.add("assistant", f"narrador {i} " + "y" * 3000)
    conv.add("user", "ahora")
    window = conv.context_window(max_tokens=6144, skip=12, keep=5)
    sent = [m.content for m in window if m.role in ("user", "assistant")]
    assert sent[0] == "jugador 4" and sent[-1] == "ahora" and len(sent) == 5


def test_con_los_caracteres_por_token_medidos_caben_mas_turnos():
    conv = Conversation("x" * 15000)
    for i in range(10):
        conv.add("user", f"jugador {i}")
        conv.add("assistant", "y" * 1200)
    conv.add("user", "ahora")
    few = len(conv.context_window(max_tokens=6144))
    more = len(conv.context_window(max_tokens=6144, chars_per_token=4.2))
    assert more > few


def test_el_formulario_ya_no_elige_arranque_ni_muerte_en_suave():
    from fabula.views import web
    setup = web.StorySetup(comienzo="forastero", intensidad="suave", muerte="sí")
    assert (setup.comienzo, setup.muerte) == ("sorpresa", "no")  # el arranque se sortea; en suave no se muere
    assert web.StorySetup(intensidad="media", muerte="sí").muerte == "sí"


def test_el_resumen_no_destripa_al_adversario():
    from fabula.models import plots
    hidden = {"trama": ["aventura"], "papeles": {"rostro_aprovecha": plots.ROLE_DECK["rostro_aprovecha"][0]}}
    assert "[rostro_aprovecha]" not in plots.summary(hidden) and "sin el secreto" in plots.summary(hidden)
    own = plots.resolve({"trama": ["venganza"]})[0]["roles"]["rostro_aprovecha"]
    assert "[rostro_aprovecha]" in plots.summary({"trama": ["venganza"], "papeles": {"rostro_aprovecha": own}})
    assert "[rostro_aprovecha]" not in plots.summary({"trama": ["venganza"], "papeles": {"rostro_aprovecha": "provocó lo que pasa, aunque nadie lo sabe"}})
def test_quien_eres_no_es_solo_oficio_y_las_frases_siguen_el_tono():
    """Miguel (7 dic): «Quién eres» sortea un tipo (oficio, familia, fama, pasado, vínculo, rasgo); pesa y buscas
    salen de una bolsa universal; las tres se tiñen del tono elegido. Siempre como inspiración."""
    import random
    from fabula.models.world import definer_seeds
    from fabula.models.ideas import DEFINER_TONES, EGO_KINDS
    assert len(EGO_KINDS) == 6
    for tone in DEFINER_TONES.values():  # cada tono trae sus propias ideas para cada tipo
        assert all(len(tone[k]) >= 6 for k in EGO_KINDS if k != "oficio")
    assert "gafe" in str(DEFINER_TONES["amable"]["fama"]) and "gafe" not in str(DEFINER_TONES["drama"])
    heads = {definer_seeds({}, ["eres"], random.Random(i)).split(":")[0] for i in range(40)}
    assert len(heads) >= 4 and all(h.startswith("Para eres, esta vez") for h in heads)
    dark = definer_seeds({"registro": "oscuro"}, ["eres", "pesa", "buscas"], random.Random(2))
    assert "tono oscuro" in dark and dark.count("inventa otras") == 3
    assert any(i in dark for i in DEFINER_TONES["oscuro"]["pesa"])
    assert "tono" not in definer_seeds({"registro": "neutro"}, ["pesa"], random.Random(1))
