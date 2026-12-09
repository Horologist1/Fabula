"""«Quién eres» y «Tu pasado» pesan en el juego (Miguel, 9 dic, eligió «mecánica con dos campos»; world.DEFINERS)."""

from fabula.controllers.chat import ChatController
from fabula.controllers.turn_prompt import PAST_EVERY, PAST_FIRST, PAST_WINDOW, TurnPrompt
from fabula.models.world import DEFINERS, aptitudes
from tests.fakes import ARIA, WorldClient, analysis, make, play


def test_solo_dos_frases():
    assert DEFINERS == {"eres": "Quién eres", "pesa": "Tu pasado"}


def test_quien_eres_da_una_carta_mas_si_la_accion_se_apoya_en_ello(tmp_path):
    verdict = {"riesgo": True, "aptitud": "ingenio", "dificultad": "media", "motivo": "abrir la cerradura",
               "estorba": False, "percepcion": False, "oficio": True}
    client = WorldClient([verdict, dict(verdict, oficio=False)])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    points = next(a["puntos"] for a in aptitudes(story.load_setup()["mundo"]) if a["palo"] == "Espadas")
    v = controller.judge(conv.id, "Abro la cerradura como me enseñó el gremio")
    assert "ladrona que huye de su gremio" in client.analyst_calls[-1]  # el árbitro sabe quién eres
    dealt = controller.start_trial(conv.id, v["palo"], v["dificultad"])
    assert dealt["oficio"] and len(dealt["mano"]) == max(1, points + 2 + 1)
    played = controller.play_card(conv.id, dealt["mano"][0])
    assert "con lo que eres" in played["mensajes"][0]
    story.save_state(story.load_state() | {"prueba": {}})
    v = controller.judge(conv.id, "Empujo la puerta")
    dealt = controller.start_trial(conv.id, v["palo"], v["dificultad"])
    assert not dealt["oficio"] and len(dealt["mano"]) == max(1, points + 2)


def test_sin_quien_eres_el_arbitro_no_lo_pregunta(tmp_path):
    verdict = {"riesgo": True, "aptitud": "ingenio", "dificultad": "media", "motivo": "x", "oficio": True}
    client = WorldClient([verdict])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"eres": "", "def_mios": "sí"})
    controller.create_world(conv.id)
    assert controller.judge(conv.id, "Abro la cerradura")["oficio"] is False
    assert "- oficio:" not in client.analyst_calls[-1]


def test_tu_pasado_vuelve_de_vez_en_cuando():
    setup = {"pesa": "dejé a mi hermano en la cárcel y quiero sacarlo", "def_mios": "sí"}
    assert TurnPrompt._past_line(setup, {"turno": PAST_FIRST - 2}) == ""  # aún no
    line = TurnPrompt._past_line(setup, {"turno": PAST_FIRST - 1})
    assert "dejé a mi hermano" in line and "afronta" in line
    told = PAST_FIRST
    assert TurnPrompt._past_line(setup, {"turno": told, "pasado": {"turno": told}}) == ""  # no tan seguido
    assert TurnPrompt._past_line(setup, {"turno": told + PAST_EVERY - 1, "pasado": {"turno": told}})
    assert TurnPrompt._past_line({"pesa": "", "def_mios": "sí"}, {"turno": 20}) == ""  # sin pasado, nada


def test_afrontar_tu_pasado_da_influencia_y_esquivarlo_no(tmp_path):
    setup = {"pesa": "dejé a mi hermano en la cárcel", "def_mios": "sí"}
    controller, _ = make(tmp_path)
    state = {"pasado": {"turno": 5, "abierto": True}, "mazos": {"numeros": [], "descarte_numeros": []}}
    from fabula.models.tarot import new_decks
    state["mazos"] = new_decks(controller.rng)
    assert ChatController._past_open(setup, state, 5) == ""  # el turno en que vuelve aún no cuenta
    assert ChatController._past_open(setup, state, 6) == setup["pesa"]
    assert controller._face_past(setup, state, 6, False) == "" and state["pasado"]["abierto"]
    gained = controller._face_past(setup, state, 7, True)
    assert gained.startswith("Afrontas tu pasado: ganas una carta de Influencia") and len(state["influencia"]) == 1
    assert not state["pasado"]["abierto"] and controller._face_past(setup, state, 7, True) == ""
    # si pasan los turnos sin afrontarlo, se cierra
    late = {"pasado": {"turno": 5, "abierto": True}, "mazos": state["mazos"]}
    assert controller._face_past(setup, late, 5 + PAST_WINDOW + 1, True) == "" and not late["pasado"]["abierto"]
    # sin mecánicas no hay Influencia, pero también se cierra
    calm = {"pasado": {"turno": 5, "abierto": True}, "mazos": state["mazos"]}
    assert controller._face_past(setup | {"mecanicas": "no"}, calm, 6, True) == "" and not calm["pasado"]["abierto"]


def test_el_analista_pregunta_si_lo_afrontas_solo_cuando_ha_vuelto(tmp_path):
    client = WorldClient([analysis(), analysis() | {"pasado": True}, analysis()])
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"pesa": "dejé a mi hermano en la cárcel"})
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    play(controller, conv.id, "Empieza")
    assert "acaba de volver algo de su pasado" not in client.analyst_calls[-1]
    turn = story.load_state().get("turno", 0)
    story.save_state(story.load_state() | {"pasado": {"turno": turn, "abierto": True}})
    play(controller, conv.id, "Le planto cara a mi hermano")
    assert "dejé a mi hermano en la cárcel" in client.analyst_calls[-1]
    assert any(m.content.startswith("Afrontas tu pasado") for m in store.get(conv.id).messages)
