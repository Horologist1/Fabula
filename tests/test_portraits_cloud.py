import base64
import io
import json

from fabula.models import portraits
from fabula.models.characters import LOOKS, ROLE, Character
from fabula.models.portraits import API_PROMPT_MAX, CloudPainter, short_prompt

DARK = {"generos": ["Fantasía oscura"], "intensidad": "media"}
LONG = "mujer joven de mirada afilada, " * 30  # un aspecto larguísimo


def test_el_prompt_corto_cabe_y_conserva_el_estilo():
    nela = Character("Nela", "cazadora orgullosa", {LOOKS: LONG})
    p = short_prompt(nela, DARK, translate=lambda looks, who, clothes, room: "young woman, " * 100)
    assert len(p) <= API_PROMPT_MAX and "oil painting" in p and "clean plain" in p and "high neckline" in p
    assert "Nela" not in p and not p.endswith(",")


def test_la_composicion_es_la_misma_que_con_el_motor_local():
    assert len(portraits.POSES_EN) == len(portraits.POSES) and len(portraits.LIGHTS_EN) == len(portraits.LIGHTS)
    assert len(portraits.COLORS_EN) == len(portraits.COLORS) and portraits.TINTS_EN.keys() == portraits.TINTS.keys()
    ilo = Character("Ilo", "herrero", {LOOKS: "calvo"})
    assert short_prompt(ilo, DARK) == short_prompt(Character("Ilo", "herrero", {LOOKS: "calvo"}), DARK)
    assert short_prompt(ilo, DARK, attempt=1) != short_prompt(ilo, DARK)  # al repintar, otra composición


def test_si_la_traduccion_falla_va_el_aspecto_en_castellano():
    def broken(*args):
        raise OSError("sin conexión")

    p = short_prompt(Character("Ilo", "herrero", {LOOKS: "hombre calvo, barba pelirroja"}), DARK, translate=broken)
    assert p.endswith("hombre calvo, barba pelirroja")


def test_solo_el_interes_romantico_de_una_historia_intensa_puede_llevar_escote():
    lia = Character("Lía", "bardo", {LOOKS: "mujer", ROLE: "interés romántico"})
    assert "small neckline" in short_prompt(lia, DARK | {"intensidad": "intensa"})
    assert "high neckline" in short_prompt(lia, DARK)


def test_pinta_con_la_api_de_imagenes_de_infomaniak(tmp_path, monkeypatch):
    class FakeAI:
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            assert "calvo" in messages[-1].content
            return {"en": "bald man, red beard"}

    painter = CloudPainter("https://api.infomaniak.com/2/ai/42/openai/v1", "k", FakeAI())
    assert painter.api.base_url == "https://api.infomaniak.com/1/ai/42/openai"
    sent = []

    def request(path, body=None, timeout=120):
        sent.append((path, body))
        return io.BytesIO(json.dumps({"data": [{"b64_json": base64.b64encode(b"JPEG").decode()}]}).encode())

    monkeypatch.setattr(painter.api, "_request", request)
    text = painter.prompt(Character("Ilo", "herrero", {LOOKS: "hombre calvo"}), DARK)
    assert text.endswith("bald man, red beard")
    out = tmp_path / "imagenes" / "ilo.png"
    assert painter([(out, text, 1)]) == [out] and out.read_bytes() == b"JPEG"
    assert sent[0][0] == "/images/generations" and sent[0][1]["model"] == "flux"
    assert sent[0][1]["size"] == "1024x1792" and len(sent[0][1]["prompt"]) <= API_PROMPT_MAX


def test_el_retrato_dice_el_genero_y_tapa_el_torso():
    from fabula.models.characters import PRONOUNS
    from fabula.models.portraits import dressed, prompt
    assert dressed("joven delgado, sin camisa, pelo largo") == "joven delgado, pelo largo"
    assert dressed("camisa abierta y botas, con el pecho descubierto") == "camisa cerrada y botas"
    ari = Character("Ari", "arquera", {LOOKS: "treinta años, pelo corto, camisa abierta", PRONOUNS: "ella"})
    local = prompt(ari, DARK)
    assert "Personaje: Es una mujer. treinta años" in local and "camisa cerrada" in local
    assert "pecho, los hombros y el vientre quedan tapados" in local
    assert "A woman." in short_prompt(ari, DARK) and "A man." not in short_prompt(ari, DARK)
    assert "Es un" not in prompt(Character("Ilo", "herrero", {LOOKS: "calvo"}), DARK)  # sin pronombres, como antes
