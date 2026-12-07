"""«Otra aventura» lee toda la memoria y la pone en orden (models/tidy.py), sin tocar lo que el jugador fijó a mano."""
from fabula.models import memory, threads, tidy
from tests.test_chat import ARIA, NextClient, analysis, make


class TidyClient(NextClient):
    def __init__(self, answer, *a, **k):
        super().__init__(*a, **k)
        self.answer, self.tidy_prompt = answer, None

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "va a empezar otra" in messages[0].content and "archivero" in messages[0].content:
            self.tidy_prompt = messages[1].content
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer
        return super().chat_json(messages, schema, temperature, max_tokens)


CHRONICLE = ["(Turno 1) Compraste pan en el mercado.", "(Turno 2) Nela te regaló un anillo.",
             "(Turno 3) La posada se llama El Cuervo.", "(Turno 4) Miraste las nubes.",
             "(Turno 5) Prometiste a Nela volver.", "(Turno 6) Venciste a Orsk.", "(Turno 7) Volviste a casa.",
             "(Turno 8) Celebrasteis en El Cuervo."]


def _ready(tmp_path, answer, hand=()):
    client = TidyClient(answer, [analysis()] * 50)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"mecanicas": "no"})
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    story.save_chronicle(CHRONICLE)
    story.save_summary(["Llegaste al pueblo.", "La posada se llamaba La Garza."])
    hilos = {threads.OPEN: ["(Turno 2) Devolver el anillo a Nela.", "(Turno 3) Averiguar quién robó el sello.",
                            "(Turno 5) Volver con Nela."], threads.CLOSED: []}
    threads.save(story.threads_path, hilos)
    memory.save(story.diary_path, {memory.ALWAYS: ["Nela es mi hermana."], memory.ARCHIVE: []})
    story.save_state(story.load_state() | {"fin_aventura": True, "turno": 8, "a_mano": list(hand)})
    return client, controller, conv, story


ANSWER = {"historia": "Aria llegó al pueblo, se alojó en El Cuervo y venció a Orsk. Prometió a Nela volver.",
          "cerrar": ["H1", "H3"], "archivar": ["C1", "C4", "C8"],
          "corregir": [{"id": "R2", "bien": "La posada se llama El Cuervo."},
                       {"id": "H2", "bien": "Averiguar quién robó el sello del puerto."}]}


def test_otra_aventura_limpia_la_memoria(tmp_path):
    client, controller, conv, story = _ready(tmp_path, ANSWER)
    result = controller.next_adventure(conv.id)
    # la IA lo ha leído todo, numerado, y sabe lo que el jugador fijó
    assert "C2. Nela te regaló un anillo." in client.tidy_prompt and "H3. Volver con Nela." in client.tidy_prompt
    assert "R2. La posada se llamaba La Garza." in client.tidy_prompt
    assert "Nela es mi hermana" in client.tidy_prompt.split("## Lo que el jugador ha fijado")[1]
    # un resumen coherente en lugar de los trozos; los trozos viejos, guardados
    assert story.load_summary() == [f"(Aventuras 1-1) {ANSWER['historia']}"]
    assert "La Garza" in story.summary_path.with_name("resumen-anterior.md").read_text(encoding="utf-8")
    hilos = threads.load(story.threads_path)
    assert hilos[threads.OPEN] == ["(Turno 3) Averiguar quién robó el sello del puerto."]
    assert [threads.text_of(t) for t in hilos[threads.CLOSED]] == ["Devolver el anillo a Nela.", "Volver con Nela."]
    diary = memory.load(story.diary_path)
    # al Archivo (se puede recuperar); el último turno no se archiva nunca
    assert diary[memory.ARCHIVE] == ["(Turno 1) Compraste pan en el mercado.", "(Turno 4) Miraste las nubes."]
    assert diary[memory.ALWAYS] == ["Nela es mi hermana."]
    assert story.load_chronicle() == CHRONICLE  # la crónica sigue entera
    assert result["mensajes"][0].startswith("**Tu memoria, en orden**")
    assert "2 hilos resueltos, 2 momentos archivados y 2 contradicciones corregidas" in result["mensajes"][0]
    assert "El mundo cambia" in result["mensajes"][1]
    # la aventura nueva se prepara ya con la memoria limpia
    assert ANSWER["historia"] in client.next_prompt


def test_lo_tocado_a_mano_no_se_toca(tmp_path):
    answer = ANSWER | {"archivar": ["C2"], "corregir": [{"id": "C2", "bien": "Nela te vendió un anillo."},
                                                        {"id": "R2", "bien": "La posada se llama El Cuervo."}]}
    client, controller, conv, story = _ready(tmp_path, answer)
    # el jugador corrige en el Diario el resumen y un hilo: eso manda
    controller.diary_action(conv.id, "resumen", 1, "corregir", "La posada se llamaba La Garza, antes del incendio.")
    controller.diary_action(conv.id, "hilos", 0, "corregir", "Devolver el anillo a Nela cuanto antes.")
    controller.diary_action(conv.id, "momentos", 1, "corregir", "Nela te regaló un anillo de plata.")
    controller.next_adventure(conv.id)
    summary = story.load_summary()
    assert summary[0] == "La posada se llamaba La Garza, antes del incendio." and len(summary) == 2
    hilos = threads.load(story.threads_path)
    assert "(Turno 2) Devolver el anillo a Nela cuanto antes." in hilos[threads.OPEN]  # no se cierra
    assert "(Turno 2) Nela te regaló un anillo de plata." in story.load_chronicle()  # ni se corrige
    assert memory.load(story.diary_path)[memory.ARCHIVE] == []  # ni se archiva


def test_si_la_ia_falla_la_memoria_se_queda_como_estaba(tmp_path):
    client, controller, conv, story = _ready(tmp_path, OSError("sin conexión"))
    result = controller.next_adventure(conv.id)
    assert "El mundo cambia" in result["mensajes"][0]  # la aventura empieza igual
    assert story.load_summary() == ["Llegaste al pueblo.", "La posada se llamaba La Garza."]
    assert len(threads.load(story.threads_path)[threads.OPEN]) == 3


def test_plan_filtra_lo_que_no_vale():
    items = {"R": [], "C": [f"(Turno {i}) Algo {i}." for i in range(1, 11)], "H": ["(Turno 1) Hilo."], "V": []}
    answer = {"historia": "x", "cerrar": ["H1", "H9", "h1", True],
              "archivar": ["C1", "c2", 3, "C4", "C5", "C6", "C7", "C8", "C9", "C10", "nada"],
              "corregir": [{"id": "C1", "bien": "Algo 1"}, {"id": "Z1", "bien": "x"}, "mal", {"id": "C2", "bien": ""}]}
    done = tidy.plan(answer, items, hand={"algo 5"})
    assert done["cerrar"] == [0]
    assert done["archivar"] == [0, 1, 2, 3, 5, 6]  # sin el tocado a mano, sin los 3 últimos, máx. 60 %
    assert done["corregir"] == {}  # «Algo 1» ya decía eso; Z no existe; vacío no vale
    assert tidy.message({"historia": "", "cerrar": [], "archivar": [], "corregir": {}}) == ""
