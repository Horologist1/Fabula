"""Lo que falló en la partida de Celeste (romance, 7 dic 2026) y no debe volver:

- con DeepSeek, el narrador no recibía ningún turno anterior entero (la ventana era la de Ollama);
- el cuaderno pasaba de unas manos a otras sin que nadie lo moviera;
- Miguel preguntó cuatro veces «¿qué falta?, ¿podemos volver a casa?» y cada vez salía otra exigencia;
- la pista dio por hecho algo que no había pasado;
- la segunda aventura volvió a pedir el cuaderno ya entregado;
- las escenas románticas no se podían rolear aunque Teles estuviera loco por ella."""
from fabula.controllers.turn_prompt import (ROMANCE_FREE, asks_done, done_ask_line, is_roleplay, is_romantic,
                                            romance_line)
from fabula.models import analyst, facts
from fabula.models.characters import CharacterBook
from fabula.models.api_client import API_CONTEXT_TOKENS, AIClient, ApiClient
from fabula.models.world import finished_line
from tests.test_chat import ARIA, WorldClient, analysis, make, play


class BigClient(WorldClient):
    context_tokens = API_CONTEXT_TOKENS


def test_con_una_ia_de_internet_el_narrador_recibe_muchos_mas_turnos(tmp_path):
    small, _ = make(tmp_path / "a")
    big, _ = make(tmp_path / "b", BigClient([]))
    assert small.history_tokens == 8192 * 3 // 4 and small.recent_turns == 6
    assert big.history_tokens == API_CONTEXT_TOKENS * 3 // 4 and big.recent_turns == 16
    api = ApiClient("https://api.deepseek.com/v1", "clave", "deepseek-v4-pro")
    assert api.context_tokens == API_CONTEXT_TOKENS
    assert AIClient(type("Ollama", (), {"context_tokens": 8192, "model": "g"})(), api).context_tokens == API_CONTEXT_TOKENS


def test_quien_tiene_cada_cosa():
    f = facts.update(facts.empty(), ["cuaderno de registro", "lámpara abollada"], [], [], "", [], [])
    f = facts.update(f, [], [], [], "", [], [], [("el cuaderno de registro", "Muchacha de las trenzas")], "Celeste")
    assert f["llevas"] == ["lámpara abollada"]
    assert "cuaderno de registro: Muchacha de las trenzas" in facts.hands_line(f)
    assert "Muchacha de las trenzas" in facts.summary(f, [])
    f = facts.update(f, [], [], [], "", [], [], [("cuaderno", "Celeste")], "Celeste")  # vuelve a sus manos
    assert any("cuaderno" in i for i in f["llevas"]) and facts.hands_line(f) == ""
    f = facts.update(f, [], [], [], "", [], [], [("cuaderno de registro", "en el suelo del pasillo")])
    assert "en el suelo del pasillo" in facts.hands_line(f) and not any("cuaderno" in i for i in f["llevas"])


def test_el_analista_dice_quien_tiene_que():
    data = analysis() | {"en_manos": [{"objeto": "el cuaderno", "lo_tiene": "Orme"}, {"objeto": "", "lo_tiene": "x"}]}
    assert analyst.parse(data, None).moved == [("el cuaderno", "Orme")]
    assert analyst.parse(analysis(), None).moved == []


def test_que_falta_o_podemos_volver_a_casa():
    for asked in ("¿Pero podremos volver luego a casa?, pregunto", "Le pregunto si ya está todo resuelto",
                  "Pero si hemos traido todo lo necesario. ¿que necesitamos?", "¿Qué falta?"):
        assert asks_done(asked), asked
    for other in ("Le digo que me encantaria que me acompañe", "Firmo por los dos", "Entramos"):
        assert not asks_done(other), other
    assert "Ninguna condición nueva" in done_ask_line("entregar el cuaderno a Orme")


def test_a_la_segunda_pregunta_de_que_falta_la_mision_se_da_por_hecha(tmp_path):
    client = WorldClient([analysis()] * 12)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    play(controller, conv.id, "prólogo")
    assert story.load_state()["paso"] == 1
    play(controller, conv.id, "Le pregunto qué falta")
    assert "qué falta exactamente" in "\n".join(m.content for m in client.received)
    assert story.load_state()["paso"] == 1
    play(controller, conv.id, "¿Ya está? ¿Podemos volver a casa?")
    assert story.load_state()["paso"] == 2


def test_la_pista_conoce_los_hechos(tmp_path):
    from fabula.controllers.chat import HINT_PROMPT
    assert "{facts}" in HINT_PROMPT and "Los hechos mandan sobre el plan" in HINT_PROMPT


def test_otra_aventura_no_repite_la_meta_cumplida():
    line = finished_line({"objetivo_final": "Sacar el cuaderno de Teles del archivo", "objetivo": "Volver a la academia"},
                         "Tu casa")
    assert "Sacar el cuaderno de Teles del archivo" in line and "nunca repetirla" in line and "Tu casa" in line
    assert finished_line({}) == ""


def test_el_romance_se_rolea_segun_la_atraccion():
    for gesture in ("le cojo de la mano mientras salimos", "Le insisto. Quiero que me bese, o no me moveré",
                    "le doy un beso a Teles, dejándole ver parte de mi escote"):
        assert is_romantic(gesture), gesture
    assert is_roleplay("le cojo de la mano y le sonrío")
    assert not is_roleplay("le beso y salgo corriendo hacia la puerta")  # hay una acción que mueve la historia
    assert "nadie lo interrumpe" in romance_line("Teles", ROMANCE_FREE)
    assert "a medias" in romance_line("Teles", 4.5)
    assert "negativa amable" in romance_line("Orme", 0)


def test_con_mucha_atraccion_la_escena_romantica_no_la_corta_nada(tmp_path):
    teles = {"nombre": "Teles", "quien": "artesano", "quiere": "", "aspecto": "", "pronombres": "él"}
    client = WorldClient([analysis(presentes=[teles])] * 6)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    play(controller, conv.id, "prólogo")
    play(controller, conv.id, "Saludo a Teles")  # su ficha sale a la segunda aparición
    card = CharacterBook.find("Teles", story.characters.all())
    card.set_feelings(card.feelings | {"atracción": 8.0})
    story.characters.save(card)
    play(controller, conv.id, "Le cojo de la mano a Teles y le beso")
    sent = "\n".join(m.content for m in client.received)
    assert "Momento romántico con Teles" in sent and "nadie lo interrumpe" in sent
    assert story.load_state()["turno_rol"] is True  # no gasta turno de la misión
    assert controller.judge(conv.id, "Le insisto a Teles: quiero que me bese")["riesgo"] is False


def test_sin_romance_no_hay_escena_romantica(tmp_path):
    teles = {"nombre": "Teles", "quien": "artesano", "quiere": "", "aspecto": "", "pronombres": "él"}
    client = WorldClient([analysis(presentes=[teles])] * 6)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"romance": "no"})
    controller.create_world(conv.id)
    play(controller, conv.id, "prólogo")
    play(controller, conv.id, "Le cojo de la mano a Teles")
    assert "Momento romántico" not in "\n".join(m.content for m in client.received)
