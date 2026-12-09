"""«Tu personaje» antes que el mundo (Miguel, 9 dic: «el mundo me asigna una profesión y luego yo escribo otra»):
Tu historia → primer repaso (idea central, nombre del mundo y estilo de nombres) → Tu personaje → Mundo."""
from fabula.models import premise
from tests.fakes import ARIA, WorldClient, make

BASE = {"idea": "Un pueblo de faros donde la niebla se lleva a quien miente.", "nombre": "Cala Muda",
        "estilo_nombres": "gallegos antiguos: Xoana, Brais, Uxía, Anxo", "para_ti": "La niebla vuelve y nadie dice por qué."}


class BaseClient(WorldClient):
    def __init__(self, replies=()):
        super().__init__(list(replies))
        self.base_prompt = ""

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "no digas quién es, a qué se dedica" in messages[0].content:
            self.base_prompt = messages[0].content
            return BASE
        if messages[0].content.startswith("Este es el mundo recién creado"):  # premise.check: lo sigue
            self.check_prompt = messages[0].content
            return {"gancho": "La niebla vuelve.", "encaja": True}
        return super().chat_json(messages, schema, temperature, max_tokens)


def test_el_primer_repaso_va_antes_que_tu_personaje(tmp_path):
    client = BaseClient()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"nombre": "", "quien": "", "eres": "", "pesa": ""})
    assert controller.prepare_base(conv.id) == {"base": {"nombre": "Cala Muda", "para_ti": BASE["para_ti"]}}
    assert "ladrona" not in client.base_prompt  # nada del protagonista: aún no existe
    story = controller.story(conv.id)
    setup = story.load_setup()
    assert setup["trama"] and setup["papeles"] and not setup["mundo"]  # la trama ya está decidida, el mundo no
    assert controller.base_view(conv.id)["nombre"] == "Cala Muda"
    # luego, tu personaje; el mundo se crea con él y con la base: mismo nombre, misma idea
    assert controller.save_protagonist(conv.id, "Uxía", "ella", "farera que no sabe mentir", "30 a 35 años")
    controller.save_player(conv.id, [1, 1, 1, 1], ["", "", "", ""], {"eres": "enciendo el faro del cabo"})
    controller.create_world(conv.id)
    world = story.load_setup()["mundo"]
    assert world["nombre"] == "Cala Muda" and world["idea_central"] == BASE["idea"]
    assert "enciendo el faro del cabo" in client.world_prompt and "farera que no sabe mentir" in client.world_prompt
    assert "«Cala Muda»" in client.world_prompt and BASE["estilo_nombres"] in client.world_prompt
    assert "enciendo el faro del cabo" in client.check_prompt  # el repaso de después también ve a tu personaje


def test_cambiar_la_historia_borra_la_base(tmp_path):
    client = BaseClient()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.prepare_base(conv.id)
    folder = controller.story(conv.id).folder
    assert premise.load_base(folder)
    controller.start_story(conv.id, ARIA | {"concepto": "otra cosa"})
    assert not premise.load_base(folder)
    # pasar a 14-17 años cambia la historia (fuera el dark romance): también hay que repasarla otra vez
    controller.prepare_base(conv.id)
    controller.save_protagonist(conv.id, "Aria", "ella", "", "14 a 17 años")
    assert not premise.load_base(folder)


def test_los_nombres_sugeridos_suenan_a_la_base(tmp_path):
    class Names(BaseClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            if messages[0].content.startswith("Propón") and "nombres de pila" in messages[0].content:
                self.names_prompt = messages[0].content
                return {"nombres": ["Brais", "Uxía"]}
            return super().chat_json(messages, schema, temperature, max_tokens)
    client = Names()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.prepare_base(conv.id)
    controller.suggest_names({"pronombres": "ella"}, conv.id)
    assert BASE["estilo_nombres"] in client.names_prompt


def test_tu_retrato_de_tu_personaje_sobrevive_al_mundo(tmp_path):
    """Se pinta en «Tu personaje», que ahora va antes: crear el mundo solo borra los retratos de los rostros."""
    from fabula.controllers.painting import PROTAGONIST_FILE
    controller, _ = make(tmp_path, BaseClient())
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    story = controller.story(conv.id)
    folder = controller._portraits_dir(story)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / PROTAGONIST_FILE).write_bytes(b"png")
    (folder / "rostro-viejo.png").write_bytes(b"png")
    controller.create_world(conv.id)
    assert (folder / PROTAGONIST_FILE).exists() and not (folder / "rostro-viejo.png").exists()


def test_el_creador_por_la_web_en_su_orden_nuevo(tmp_path, monkeypatch):
    """Como lo llama la página: historia → base → tu personaje (ficha, frases, edad) → mundo."""
    import pytest
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from fabula.views import web
    controller, _ = make(tmp_path, BaseClient())
    monkeypatch.setattr(web, "controller", controller)
    http = TestClient(web.app, base_url="http://localhost")
    cid = controller.create().id
    assert http.put(f"/conversations/{cid}/story", json={k: v for k, v in ARIA.items() if k in web.StorySetup.model_fields and v != ""}).status_code == 200
    assert http.post(f"/conversations/{cid}/base").json()["base"]["nombre"] == "Cala Muda"
    assert http.get(f"/conversations/{cid}/base").json()["base"]["nombre"] == "Cala Muda"
    sheet = http.get(f"/conversations/{cid}/player").json()
    assert [a["puntos"] for a in sheet["aptitudes"]] == [1, 1, 1, 1]
    assert http.put(f"/conversations/{cid}/protagonist", json={"nombre": "Uxía", "pronombres": "ella",
                                                                "edad": "30 a 35 años"}).status_code == 200
    assert http.put(f"/conversations/{cid}/player", json={"puntos": [2, 1, 1, 0], "descripciones": ["", "", "", ""],
                                                           "eres": "farera", "pesa": "", "aspecto": ""}).status_code == 200
    world = http.post(f"/conversations/{cid}/world").json()
    assert world["mundo"] and "ficha" not in world
    assert http.get(f"/conversations/{cid}/player").json()["aptitudes"][0]["puntos"] == 2
    assert http.post("/conversations/999/base").status_code == 404
