"""El esqueleto de la aventura (spine.py, 7 dic): lo fijo se escribe una vez al empezar y el narrador solo ve
el trozo que toca."""
import pytest

from fabula.models import spine
from fabula.models.characters import Character
from fabula.models.steps import prepare_event
from fabula.models.story import Story
from fabula.models.world import parse
from tests.fakes import ARIA, WORLD_JSON, StoryClient, make

SPINE_JSON = {
    "hitos": ["Orsk vende la llave del faro a Nela.", "Aria abre el faro y la niebla retrocede.", "sobra"],
    "secreto": "El alcalde ahogó a los pescadores para quedarse el puerto",
    "final": "Hace falta la llave del faro y que Nela confiese ante el pueblo",
    "objetos": [{"nombre": "la llave del faro", "para": "abre la linterna"}],
    "lazos": [{"de": "Orsk", "con": "Nela", "lazo": "le debe dinero"}],
}


def world():
    w, _ = parse(WORLD_JSON)
    return w | {"forma": "3"}  # forma de hoy: la corta tiene dos partes (antes y después del giro)


def setup_corta():
    return ARIA | {"mundo": world(), "duracion": "corta"}


class SpineClient(StoryClient):
    def __init__(self):
        super().__init__([])
        self.prompts = []

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.prompts.append(messages[0].content)
        return SPINE_JSON


def test_el_esqueleto_se_limpia_y_tiene_un_hito_por_parte():
    data = spine.parse(SPINE_JSON, 2, "firma")
    assert data["hitos"] == ["Orsk vende la llave del faro a Nela", "Aria abre el faro y la niebla retrocede"]
    assert spine.hito(data, 1).startswith("Orsk") and spine.hito(data, 3) == ""
    line = spine.toward_line(data, 2)
    assert "acabar en: Aria abre el faro" in line and "Nela confiese" in line and "la llave del faro" in line
    assert spine.toward_line({}, 1) == ""


@pytest.mark.esqueleto
def test_se_escribe_con_tu_personaje_y_los_lazos_van_a_las_fichas(tmp_path):
    client = SpineClient()
    controller, store = make(tmp_path, client)
    conversation = controller.create()
    story = controller.story(conversation.id)
    setup = setup_corta() | {"pesa": "dejé a mi hermano en la cárcel"}
    story.save_setup(setup)
    for name in ("Orsk", "Nela"):
        story.characters.save(Character(name, "", {}))
    data = controller._ensure_spine(conversation.id, story)
    parts = controller._spine_parts(setup)
    assert len(data["hitos"]) == len(parts) and parts[-1].startswith("el clímax")
    assert "dejé a mi hermano" in client.prompts[0]  # lo que te pesa cuenta para los hitos
    assert spine.current(story.folder, setup) == data
    from fabula.models import arcs
    from fabula.models.characters import CharacterBook
    assert "Nela: le debe dinero" in CharacterBook.find("Orsk", story.characters.all())._items(arcs.LINKS)
    # mismo mundo y mismas frases: no se vuelve a pedir
    controller._ensure_spine(conversation.id, story)
    assert len(client.prompts) == 1
    # otras frases de «Tu personaje» antes de empezar: se rehace
    story.save_setup(setup | {"pesa": "dejé a mi hermano y quiero comprar una barca"})
    controller._ensure_spine(conversation.id, story)
    assert len(client.prompts) == 2
    # otro mundo: el de antes ya no vale
    assert spine.current(story.folder, setup | {"mundo": world() | {"mision": "otra"}}) == {}


def test_el_narrador_solo_ve_el_trozo_que_toca(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    setup = setup_corta()
    sp = spine.parse(SPINE_JSON, 2, spine.signature(setup))
    kinds = controller._kinds(setup)
    mission, event, climax = kinds.index("mision"), kinds.index("suceso"), kinds.index("climax")
    # en una misión, un solo objetivo a la vista: el hito no va (llega a través del objetivo de la misión)
    assert controller._part_line(setup, {"paso": mission}, sp) == ""
    # en el gran momento que abre la parte 2, su hito
    assert "esta parte acaba cuando: Aria abre el faro" in controller._part_line(setup, {"paso": event}, sp)
    assert "Orsk vende" not in controller._part_line(setup, {"paso": event}, sp)
    # en el clímax, cómo se puede lograr el final
    assert "Se puede lograr así: Hace falta la llave" in controller._step_line(setup, {"paso": climax}, "", sp)
    # sin esqueleto (partidas de antes), como siempre
    assert "acaba cuando" not in controller._part_line(setup, {"paso": event})
    assert spine.clue_line(sp).strip().startswith("La verdad") and "alcalde" in spine.clue_line(sp)


def test_al_llegar_a_una_parte_se_planea_hacia_su_hito_y_se_puede_reescribir(tmp_path):
    class EventClient(StoryClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.prompt, self.schema = messages[0].content, schema
            return {"localizaciones": [], "momento": "Nela huye con la llave.", "cierre": "Aria pierde la llave.",
                    "objetivo_parte": "Recuperar la llave de Nela", "hito": "Aria recupera la llave en el muelle."}

    client = EventClient([])
    controller, _ = make(tmp_path, client)
    story = Story(tmp_path / "p")
    setup = setup_corta()
    story.save_setup(setup)
    spine.save(story.folder, spine.parse(SPINE_JSON, 2, spine.signature(setup)))
    kinds = controller._kinds(setup)
    event = kinds.index("suceso")
    state = {"paso": event, "aventura": 1}
    controller._prepare_missions(story, setup, event, state)
    assert "acabar en: Aria abre el faro" in client.prompt and "hito" in client.schema["properties"]
    now = spine.load(story.folder)
    assert now["hitos"][1] == "Aria recupera la llave en el muelle"  # el jugador se salió del plan
    assert now["final"] == spine.parse(SPINE_JSON, 2)["final"]  # el final no cambia


def test_sin_esqueleto_el_prompt_de_la_parte_no_cambia():
    class Client:
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.prompt, self.schema = messages[0].content, schema
            return {"localizaciones": [], "momento": "x", "cierre": "y", "objetivo_parte": "Ir al faro"}

    client = Client()
    prepare_event(client, setup_corta(), "", 0, 0, "enlace", event=("El enlace", "algo"), part={})
    assert "esqueleto" not in client.prompt and "hito" not in client.schema["properties"]


@pytest.mark.esqueleto
def test_se_escribe_en_segundo_plano_sin_hacer_esperar(tmp_path):
    import time
    client = SpineClient()
    controller, _ = make(tmp_path, client)
    controller.spine_background = True
    conversation = controller.create()
    story = controller.story(conversation.id)
    story.save_setup(setup_corta())
    controller.plan_spine(conversation.id)
    controller.plan_spine(conversation.id)  # dos veces seguidas (protagonista y ficha): una sola llamada
    for _ in range(100):
        if spine.load(story.folder) and not controller._spine_running:
            break
        time.sleep(0.02)
    assert spine.load(story.folder)["secreto"].startswith("El alcalde")
    assert len(client.prompts) == 1
