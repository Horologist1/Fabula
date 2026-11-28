from fabula.controllers.chat_controller import ChatController
from fabula.models.conversation import Conversation, Message
from fabula.models.conversation_store import ConversationStore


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
    assert [m.role for m in client.received] == ["system", "user", "assistant", "user"]
    assert client.received[0].content == "eres un narrador"


def test_si_ollama_falla_no_guarda_nada(tmp_path):
    controller, store = make(tmp_path, BrokenClient())
    conv = controller.create()
    out = "".join(controller.send(conv.id, "hola"))
    assert "No puedo hablar con Ollama" in out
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

    def chat_json(self, messages, schema):
        self.analyst_calls.append(messages[0].content)
        return self.analyses.pop(0)


def analysis(presentes=(), pensamiento=("=", ""), cronica=""):
    return {"presentes": list(presentes),
            "pensamiento": {"tono": pensamiento[0], "texto": pensamiento[1]}, "cronica": cronica}


MIRA = {"nombre": "Mira", "quien": "posadera de El Cuervo", "quiere": "marcharse al sur"}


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

    assert play(controller, conv.id, "Entro en la posada") == {"messages": []}
    assert book.all() == []

    result = play(controller, conv.id, "Pido una habitación")
    assert result["messages"][0]["role"] == "note" and "Mira" in result["messages"][0]["content"]
    mira = book.all()[0]
    assert (mira.name, mira.description, mira.sections["Quiere"]) == ("Mira", "posadera de El Cuervo", "marcharse al sur")

    result = play(controller, conv.id, "Le regalo un anillo")
    assert "lo que Mira piensa" in client.analyst_calls[-1]  # Python eligió a Mira para pensar
    assert result["messages"] == [{"role": "thought", "content": "💭 **Mira** (+) «Por fin alguien amable.»"}]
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
    fichas = next(m.content for m in sent if m.content.startswith("Fichas"))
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
        def chat_json(self, messages, schema):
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
    assert not folder.exists()


ARIA = {"genero": "Fantasía", "nombre": "Aria", "pronombres": "ella", "quien": "ladrona que huye de su gremio"}


def test_la_historia_elegida_llega_al_narrador_en_cada_turno(tmp_path):
    client = StoryClient([analysis(), analysis()])
    controller, store = make(tmp_path, client)
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA)
    assert store.get(conv.id).title == "Aria · Fantasía"
    assert controller.story(conv.id).load_setup() == ARIA
    for text in ["Empieza la historia", "Miro alrededor"]:
        play(controller, conv.id, text)
        setup_msg = next(m.content for m in client.received if m.content.startswith("Género"))
        assert "Fantasía" in setup_msg and "Aria" in setup_msg and "ladrona" in setup_msg
    assert store.get(conv.id).title == "Aria · Fantasía"  # el primer mensaje ya no cambia el título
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
