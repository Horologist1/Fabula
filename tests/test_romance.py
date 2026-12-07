"""El romance (Miguel, 7 dic): «Más de un pretendiente» (otros rostros coquetean contigo y, si insistes con quien te
aprecia, cede) y el romance como trama principal (sube su peso, no la intensidad)."""
from fabula.controllers.turn_prompt import TurnPrompt
from fabula.models import romance, suitors
from fabula.models.characters import CharacterBook
from tests.test_chat import ARIA, WorldClient, analysis, make, play

FACES = [{"nombre": "Nela", "papel": "interés romántico", "pronombres": "ella", "edad": "26"},
         {"nombre": "Orsk", "papel": "tu rival de siempre", "pronombres": "él", "edad": "28", "oficio": "herrero"},
         {"nombre": "Tieva", "papel": "quien te ayuda", "pronombres": "ella", "edad": "30"},
         {"nombre": "Pim", "papel": "aprendiz", "pronombres": "él", "edad": "15"}]


def test_los_otros_pretendientes_se_eligen_entre_los_rostros():
    on = {"pretendientes": "sí", "romance": "sí", "duracion": "media"}
    picked = suitors.pick(FACES, on, "Nela")
    assert set(picked) == {"Orsk", "Tieva"}  # nunca el interés romántico ni un menor
    assert suitors.pick(FACES, on | {"duracion": "corta"}, "Nela") in (["Orsk"], ["Tieva"])
    assert suitors.pick(FACES, on | {"pretendientes_quien": "también el rival"}, "Nela")[0] == "Orsk"  # lo escrito manda
    assert suitors.pick(FACES, on | {"interes_pronombres": "ella"}, "Nela") == ["Tieva"]  # el género pedido
    assert suitors.pick(FACES, on | {"romance": "no"}, "Nela") == []
    assert suitors.pick(FACES, on | {"edad": "14-17"}, "Nela") == []
    assert suitors.pick(FACES, {"romance": "sí"}, "Nela") == []  # sin la casilla, nadie más


def test_coquetean_de_vez_en_cuando_y_ceden_si_insistes():
    assert suitors.flirt_line("Orsk", "Nela", 3) and "Nela" in suitors.flirt_line("Orsk", "Nela", 3)
    assert suitors.flirt_line("Orsk", "Nela", 4) == ""  # no en cada turno
    state = {}
    assert not suitors.insisting(state, "Tieva")
    suitors.count(state, "Tieva")
    assert suitors.insisting(state, "Tieva")
    assert suitors.warm({"afinidad": 5, "atracción": 0}, True)["atracción"] == 0.5
    assert suitors.warm({"afinidad": 2, "atracción": 0}, True)["atracción"] == 0  # si no le caes bien, no
    assert suitors.can_insist({"romance": "sí"}) and not suitors.can_insist({"romance": "no"})
    assert not suitors.can_insist({"romance": "sí", "edad": "14-17"})


def test_con_la_casilla_los_pretendientes_nacen_atraidos_e_insistir_ablanda(tmp_path):
    tieva = {"nombre": "Tieva", "quien": "", "quiere": "", "aspecto": "", "pronombres": "ella"}
    client = WorldClient([analysis(presentes=[tieva])] * 8)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"pretendientes": "sí", "pretendientes_quien": "Orsk", "duracion": "corta"})
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    wooers = story.load_state()["pretendientes"]
    book = {c.name: c for c in story.characters.all()}
    assert wooers == ["Orsk"] and all(book[n].feelings["atracción"] == suitors.START for n in wooers)
    assert "Tieva" not in wooers and book["Tieva"].feelings["atracción"] == 0
    play(controller, conv.id, "prólogo")
    play(controller, conv.id, "Saludo a Tieva")
    play(controller, conv.id, "Le cojo de la mano a Tieva")
    assert "empieza a ceder" not in client.received[-1].content + "".join(m.content for m in client.received[-6:])
    play(controller, conv.id, "Le cojo de la mano a Tieva otra vez")
    sent = "\n".join(m.content for m in client.received[-8:])
    assert "insistes y empieza a ceder" in sent
    assert CharacterBook.find("Tieva", story.characters.all()).feelings["atracción"] >= 0.5


def test_sin_la_casilla_insistir_tambien_ablanda_pero_nadie_mas_coquetea(tmp_path):
    tieva = {"nombre": "Tieva", "quien": "", "quiere": "", "aspecto": "", "pronombres": "ella"}
    client = WorldClient([analysis(presentes=[tieva])] * 8)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    assert "pretendientes" not in controller.story(conv.id).load_state()
    for text in ("prólogo", "Saludo a Tieva", "Le cojo de la mano a Tieva", "Le cojo de la mano a Tieva otra vez"):
        play(controller, conv.id, text)
    sent = "\n".join(m.content for m in client.received)
    assert "insistes y empieza a ceder" in sent and "coquetea un poco contigo" not in sent


def test_con_sin_romance_insistir_no_sirve(tmp_path):
    tieva = {"nombre": "Tieva", "quien": "", "quiere": "", "aspecto": "", "pronombres": "ella"}
    client = WorldClient([analysis(presentes=[tieva])] * 8)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"romance": "no"})
    controller.create_world(conv.id)
    for text in ("prólogo", "Saludo a Tieva", "Le cojo de la mano a Tieva", "Le cojo de la mano a Tieva otra vez"):
        play(controller, conv.id, text)
    assert "empieza a ceder" not in "\n".join(m.content for m in client.received)


def test_en_una_historia_de_amor_la_escena_romantica_pesa_mas():
    love = {"trama": ["romance"], "romance": "sí", "intensidad": "intensa"}
    other = {"trama": ["misterio", "romance"], "romance": "sí", "intensidad": "intensa"}
    kiss = "Le beso despacio"
    assert romance.is_main(love) and not romance.is_main(other)
    assert TurnPrompt._love_scene(love, "rol", kiss) and not TurnPrompt._love_scene(other, "rol", kiss)
    assert not TurnPrompt._love_scene(love, "rol", "Le pregunto por el camino")
    assert not TurnPrompt._love_scene(love | {"edad": "14-17"}, "rol", kiss)


def test_el_vinculo_se_ve_en_la_ficha_del_interes_romantico(tmp_path):
    controller, _ = make(tmp_path, WorldClient([analysis()] * 4))
    conv = controller.create()
    controller.start_story(conv.id, ARIA)  # dark romance: el romance es la trama principal
    controller.create_world(conv.id)
    sheets = {c["nombre"]: c for c in controller.sheets(conv.id, spoilers=True)["personajes"]}
    assert "vinculo" in sheets["Nela"] and "vinculo" not in sheets["Orsk"]
    steps = [("Prólogo", "x"), ("Misión 1", "algo. Vínculo con Nela: chispa, un roce que nadie admite."),
             ("Misión 2", "algo. Vínculo con Nela: acercamiento, un momento a solas."), ("La crisis", "y"),
             ("La elección", "z")]
    kinds = ["prologo", "mision", "mision", "suceso", "climax"]
    assert romance.stage(steps, kinds, 0, "La crisis") == ""
    assert romance.stage(steps, kinds, 2, "La crisis").startswith("acercamiento")
    assert romance.stage(steps, kinds, 3, "La crisis") == romance.STAGES["crisis"]
    assert romance.stage(steps, kinds, 4, "La crisis") == romance.STAGES["eleccion"]


# --- cada trama con su peso (Miguel, 7 dic): la charla que es el corazón de la trama principal no es una pausa ---

from fabula.controllers.turn_prompt import TERROR_CALM, is_inquiry  # noqa: E402


def test_en_un_misterio_interrogar_es_investigar():
    mystery = {"trama": ["misterio"]}
    assert is_inquiry("¿Dónde estabas anoche?") and is_inquiry("Le pregunto por la llave")
    assert not is_inquiry("Le sonrío y me siento")
    assert TurnPrompt._core_scene(mystery, "rol", "Le pregunto por la llave")
    assert not TurnPrompt._core_scene(mystery, "rol", "Le sonrío y me siento")
    assert not TurnPrompt._core_scene({"trama": ["aventura"]}, "rol", "Le pregunto por la llave")
    assert not TurnPrompt._core_scene(mystery, "tension", "Le pregunto por la llave")


def test_en_la_intriga_y_los_secretos_hablar_es_la_accion():
    for plot in ("intriga", "secretos"):
        assert TurnPrompt._core_scene({"trama": [plot]}, "rol", "Le digo que el duque ya lo sabe")
    assert not TurnPrompt._core_scene({"trama": ["venganza", "intriga"]}, "rol", "Le digo que el duque ya lo sabe")


def _turn(tmp_path, setup_extra, texts, analyses=8):
    tieva = {"nombre": "Tieva", "quien": "", "quiere": "", "aspecto": "", "pronombres": "ella"}
    client = WorldClient([analysis(presentes=[tieva])] * analyses)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | setup_extra)
    controller.create_world(conv.id)
    for text in texts:
        play(controller, conv.id, text)
    return controller, conv, client


def test_interrogar_en_un_misterio_cuenta_para_el_paso_y_se_ven_las_pistas(tmp_path):
    controller, conv, client = _turn(tmp_path, {"generos": ["Misterio"], "interes": ""},
                                     ["prólogo", "Saludo a Tieva", "Le pregunto a Tieva dónde estaba anoche"])
    story = controller.story(conv.id)
    assert story.load_setup()["trama"][0] == "misterio"
    assert story.load_state()["turno_rol"] is False
    assert "interrogar es investigar" in "\n".join(m.content for m in client.received)
    state = story.load_state()
    story.save_state(state | {"halladas": ["La puerta estaba abierta"]})
    assert controller.sheets(conv.id)["protagonista"]["pistas"] == ["La puerta estaba abierta"]


def test_en_el_terror_la_calma_no_quita_el_miedo_y_lo_amable_va_sin_plazos(tmp_path):
    controller, conv, client = _turn(tmp_path, {"generos": ["Terror"], "interes": ""},
                                     ["prólogo", "Saludo a Tieva", "Le sonrío a Tieva"])
    assert TERROR_CALM.strip() in "\n".join(m.content for m in client.received[-8:])
    assert TurnPrompt()._beat({"trama": ["terror"]}, {}, "respiro") == ""
    assert TurnPrompt()._beat({"trama": ["aventura"]}, {}, "respiro") == "calma"


def test_lo_amable_va_sin_plazos_y_con_charlas_con_sitio(tmp_path):
    assert TurnPrompt()._length({"trama": ["cozy"]}, {}, "rol", "Hola, ¿qué tal?") == "media"
    assert TurnPrompt()._length({"trama": ["aventura"]}, {}, "rol", "Hola, ¿qué tal?") == "corta"
    tieva = {"nombre": "Tieva", "quien": "", "quiere": "", "aspecto": "", "pronombres": "ella"}
    client = WorldClient([analysis(presentes=[tieva]) | {"plazo": "antes del anochecer"}] * 4)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"generos": ["Cozy"], "interes": "", "registro": "amable"})
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    play(controller, conv.id, "prólogo")
    play(controller, conv.id, "Saludo a Tieva")
    if story.load_setup()["trama"][0] == "cozy":
        assert "plazo" not in story.load_state()


def test_en_una_historia_de_amor_el_mundo_gira_alrededor_del_vinculo():
    from fabula.models.world import plot_fields
    love = plot_fields({"trama": ["romance"], "romance_tipo": "amigos"})
    assert romance.WORLD_NOTE.strip() in love["plot"] and "no copies esta guía" in love["vigente"]
    assert "lo pone a prueba" in love["vigente"]  # «amigos» ya es un obstáculo, no «una amistad que funciona»
    other = plot_fields({"trama": ["misterio", "romance"]})
    assert romance.WORLD_NOTE.strip() not in other["plot"] and "no copies" not in other["vigente"]
