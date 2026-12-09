import base64
import io
import json

from fabula.models import portraits
from fabula.models.characters import LOOKS, PRONOUNS, ROLE, Character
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
    assert len(portraits.COLORS_EN) == len(portraits.COLORS) and portraits.TINTS_EN.keys() == portraits.MOODS.keys()
    ilo = Character("Ilo", "herrero", {LOOKS: "calvo"})
    assert short_prompt(ilo, DARK) == short_prompt(Character("Ilo", "herrero", {LOOKS: "calvo"}), DARK)
    assert short_prompt(ilo, DARK, seed_value=1) != short_prompt(ilo, DARK)  # otra semilla, otra composición


def test_si_la_traduccion_falla_va_el_aspecto_en_castellano():
    def broken(*args):
        raise OSError("sin conexión")

    p = short_prompt(Character("Ilo", "herrero", {LOOKS: "hombre calvo, barba pelirroja"}), DARK, translate=broken)
    assert p.endswith("hombre calvo, barba pelirroja")


def test_el_interes_romantico_va_tan_vestido_como_los_demas():
    """Con «small neckline» (y en local, «torso», «escote», «sensual») el modelo pintaba justo eso."""
    lia = Character("Lía", "bardo", {LOOKS: "mujer", ROLE: "interés romántico"})
    intense = short_prompt(lia, DARK | {"intensidad": "intensa"})
    assert "high neckline" in intense and "Confident pose" in intense and "small neckline" not in intense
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
    assert "The character is a woman." in local and "treinta años" in local and "camisa cerrada" in local
    assert "all fastened" in local and "chest" not in local
    assert dressed("chaqueta de cuero y vaqueros").endswith("Debajo, una camisa cerrada hasta el cuello.")
    assert "A woman." in short_prompt(ari, DARK) and "A man." not in short_prompt(ari, DARK)
    assert "The character is" not in prompt(Character("Ilo", "herrero", {LOOKS: "calvo"}), DARK)  # sin pronombres, como antes


def test_un_retrato_que_falla_no_deja_sin_retrato_a_los_demas(tmp_path):
    import pytest
    from fabula.models.portraits import paint_each
    calls = []

    def generate(text, seed):
        calls.append(text)
        if text == "tuvia":
            raise OSError("se ha cerrado la conexión")
        return b"png"

    jobs = [(tmp_path / f"{n}.png", n, 1) for n in ("miruna", "tuvia", "zalvador")]
    with pytest.raises(OSError, match="no se pudo pintar tuvia"):
        paint_each(generate, jobs)
    assert (tmp_path / "zalvador.png").exists() and not (tmp_path / "tuvia.png").exists()  # sigue con los demás
    assert calls.count("tuvia") == 2  # un reintento


def test_un_fallo_puntual_se_arregla_con_el_reintento(tmp_path):
    from fabula.models.portraits import paint_each
    tries = []

    def generate(text, seed):
        tries.append(text)
        if len(tries) == 1:
            raise ValueError("el motor de imágenes no ha devuelto ninguna imagen")
        return b"png"

    assert paint_each(generate, [(tmp_path / "a.png", "a", 1)]) == [tmp_path / "a.png"]


def test_el_jugador_elige_el_estilo_de_los_retratos():
    from fabula.models.characters import LOOKS, Character
    from fabula.models.portraits import STYLE, prompt, short_prompt
    nela = Character("Nela", "cazadora", {LOOKS: "mujer joven, trenza negra"})
    fantasy = {"generos": ["Fantasía"], "ambientacion": ["Fantasía"]}
    assert prompt(nela, fantasy).startswith(STYLE)  # sin elegir: el óleo de siempre
    manga = prompt(nela, fantasy | {"estilo_retratos": "manga"})
    assert "anime illustration" in manga and "oil" not in manga and "Background:" in manga  # lo común, igual
    assert "modern anime illustration" in short_prompt(nela, fantasy | {"estilo_retratos": "manga"})
    own = prompt(nela, fantasy | {"estilo_retratos": "grabado en blanco y negro"})
    assert "in this style: grabado en blanco y negro." in own
    assert "in this style: grabado en blanco y negro" in short_prompt(nela, fantasy | {"estilo_retratos": "grabado en blanco y negro"})
    city = {"generos": ["Terror"], "ambientacion": ["Contemporánea urbana"], "estilo_retratos": "cómic"}
    assert prompt(nela, city).startswith("A character portrait in modern comic book style")  # realista: sin «de fantasía»
    assert "Waist-up portrait, modern comic book" in short_prompt(nela, city)


def test_la_ambientacion_cambia_el_retrato():
    """Miguel: «no es lo mismo cyberpunk que cozy»."""
    ilo = Character("Ilo", "herrero", {LOOKS: "hombre de 40 años"})
    punk = portraits.prompt(ilo, {"ambientacion": ["Cyberpunk"]}, 5)
    cozy = portraits.prompt(ilo, {"generos": ["Cozy / slice of life"], "ambientacion": ["Pueblo o vida rural"]}, 5)
    assert "neon" in punk and "fantasy" not in punk and "neon" not in cozy
    assert "Cozy" in cozy and "countryside" in cozy and "cottage" not in punk
    assert "Cyberpunk world" in short_prompt(ilo, {"ambientacion": ["Cyberpunk"]})


def test_tu_retrato_lleva_tu_edad_y_los_principales_salen_guapos():
    aria = Character("Aria", "ladrona", {LOOKS: "pelo corto", PRONOUNS: "ella"})
    setup = {"nombre": "Aria", "edad": "35 a 50 años", "ambientacion": ["Fantasía"]}
    mine = portraits.prompt(aria, setup)
    assert "about 35 to 50 years old" in mine and "strikingly beautiful" in mine
    assert "over 65 years old" in portraits.prompt(aria, setup | {"edad": "más de 65 años"})
    teen = portraits.prompt(aria, setup | {"edad": "14 a 17 años"})
    assert "a teenager" in teen and "strikingly" not in teen and "harmonious" in teen
    ilo = Character("Ilo", "herrero", {LOOKS: "calvo", PRONOUNS: "él"})
    assert "strikingly" not in portraits.prompt(ilo, setup) and "harmonious" in portraits.prompt(ilo, setup)
    ilo.sections[ROLE] = "interés romántico"
    assert "strikingly handsome" in portraits.prompt(ilo, setup) and "years old" not in portraits.prompt(ilo, setup)


def test_cada_semilla_da_otra_cara_salvo_lo_que_diga_el_aspecto():
    ilo = Character("Ilo", "herrero", {LOOKS: "hombre"})
    faces = {portraits.variation(n) for n in range(0, 5000, 97)}
    assert len(faces) > 40 and all(" hair " in f for f in faces)
    assert " hair " not in portraits.variation(3, "pelo rizado y pelirrojo") and "skin" not in portraits.variation(3, "piel oscura")
    assert portraits.prompt(ilo, {}, 1) != portraits.prompt(ilo, {}, 2)

def test_el_mundo_que_escribe_el_jugador_manda_en_el_retrato():
    """Partida de Sanae (7 dic): con Fantasía, Histórica y «Japon feudal fantástico», solo contaban las dos primeras
    y, sin aspecto en la ficha, salió una pelirroja con capa de aventurera medieval."""
    setup = {"nombre": "Sanae", "pronombres": "ella", "edad": "20 a 25 años",
             "ambientacion": ["Fantasía", "Histórica", "Japon feudal fantástico"],
             "situacion": "Japon feudal fantástico inspirado en época Edo con casas feudales"}
    sanae = Character("Sanae", "heredera de la casa Teshima", {PRONOUNS: "ella"})
    for seed in range(0, 4000, 97):
        text = portraits.prompt(sanae, setup, seed)
        assert "época Edo" in text and "Fantasy world: medieval" not in text and "cloak" not in text
        assert not any(f"{color} hair" in text for color in portraits.HAIR_COLORS)
        assert "Who they are (in Spanish): heredera" in text and "Appearance (in Spanish)" not in text
    assert text.count("Japon feudal fantástico") == 1  # la ambientación propia, dentro de la idea: una vez
    assert "World: Japon feudal" in short_prompt(sanae, setup, 7) and "jacket" not in short_prompt(sanae, setup, 7)
    # sin mundo propio, como siempre
    plain = {k: v for k, v in setup.items() if k not in ("situacion",)} | {"ambientacion": ["Fantasía"]}
    assert "Fantasy world: medieval" in portraits.prompt(sanae, plain, 7) and portraits.own_world(plain) == ""


def test_una_mujer_sin_pelo_descrito_sale_mujer():
    """Halei (8 dic): «pelo no descrito, ropa no descrita» y una mandíbula cuadrada sorteada la pintaron de chico."""
    halei = Character("Halei", "Compañera de tribunal", {LOOKS: "Joven, mujer, complexión menuda, pelo no descrito, "
                                                                 "ropa no descrita.", PRONOUNS: "ella"})
    for n in range(40):
        p = portraits.prompt(halei, {"ambientacion": "Dark academia"}, n)
        assert "no descrit" not in p and "square jaw" not in p and "strong chin" not in p
        assert "hair" in p.split("Facial features:")[1] and p.endswith("A woman.")


def test_el_relleno_del_aspecto_se_quita():
    assert portraits.unsaid("Joven, mujer, pelo no descrito, ropa no descrita.") == "Joven, mujer."
    assert portraits.unsaid("Alta, pelo sin describir; ojos verdes") == "Alta; ojos verdes"
