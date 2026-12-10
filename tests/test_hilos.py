"""Los hilos de la historia, el tema de la escena y el objetivo de cada parte de la aventura."""
from fabula.models import threads
from fabula.models.story import Story
from fabula.models.world import parse
from tests.fakes import ARIA, WORLD_JSON, StoryClient, analysis, make, play


def world():
    w, _ = parse(WORLD_JSON)
    return w


def test_comprobaciones_de_los_hilos():
    t = {threads.OPEN: [], threads.CLOSED: []}
    threads.update(t, ["Prometiste a Nela volver antes del alba", "¿Quién robó el mapa?", "Uno de más"], [], 3)
    assert t[threads.OPEN] == ["(Turno 3) Prometiste a Nela volver antes del alba.", "(Turno 3) ¿Quién robó el mapa?"]
    threads.update(t, ["prometiste a nela volver antes del alba."], [], 4)  # repetido: no se abre otra vez
    assert len(t[threads.OPEN]) == 2
    assert threads.update(t, [], [1, 9, True], 5) == ["Prometiste a Nela volver antes del alba."]
    assert t[threads.CLOSED] == ["(Turno 5) Prometiste a Nela volver antes del alba."]
    for i in range(threads.MAX_OPEN + 3):  # demasiados: los más antiguos se dan por cerrados
        threads.update(t, [f"Hilo {i}"], [], 6)
    assert len(t[threads.OPEN]) == threads.MAX_OPEN and "Hilo 0" not in threads.for_analyst(t)


def test_el_analista_abre_y_cierra_hilos_y_el_narrador_sigue_el_tema(tmp_path):
    client = StoryClient([
        analysis() | {"hilos_nuevos": ["Prometiste a Mira volver con el mapa."], "hilos_cerrados": [],
                      "tema": "Mira explica por qué huyó del puerto"},
        analysis() | {"hilos_nuevos": [], "hilos_cerrados": [1], "tema": ""},
    ])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    story = controller.story(conv.id)

    play(controller, conv.id, "Le prometo volver")
    assert "Prometiste a Mira volver con el mapa." in story.threads_path.read_text(encoding="utf-8")
    assert controller.sheets(conv.id)["hilos"] == ["Prometiste a Mira volver con el mapa."]

    "".join(controller.send(conv.id, "¿Por qué huiste?"))
    scene = next(m.content for m in client.received if "Tema de la escena" in m.content)
    assert "Mira explica por qué huyó del puerto" in scene and "sigue con él" in scene
    assert "Hilos abiertos de la historia" in scene and "volver con el mapa" in scene
    controller.analyze_last(conv.id)
    assert "1. Prometiste a Mira volver con el mapa." in client.analyst_calls[-1]  # numerados para cerrarlos
    assert controller.sheets(conv.id)["hilos"] == []  # cerrado
    assert story.load_state()["tema"] == "Mira explica por qué huyó del puerto"  # sin tema nuevo, sigue el de antes


def test_cada_parte_tiene_su_objetivo_escrito_al_llegar_con_el_cierre_de_la_anterior(tmp_path):
    class EventClient(StoryClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.prompt, self.schema = messages[0].content, schema
            return {"localizaciones": [], "momento": "Brenn traiciona a Aria en el puerto.",
                    "cierre": "Aria salvó a Brenn y se quedó con la llave; la deuda con Mira sigue abierta.",
                    "objetivo_parte": "Averiguar quién paga a Brenn."}

    client = EventClient([])
    controller, _ = make(tmp_path, client)
    story = Story(tmp_path / "p")
    threads.save(story.threads_path, {threads.OPEN: ["(Turno 2) Le debes un favor a Mira."], threads.CLOSED: []})
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    story.save_setup(setup)
    kinds = controller._kinds(setup)
    first = kinds.index("mision")
    assert controller._part(setup, {"paso": first}) == (1, world()["mision"].rstrip("."))  # la parte 1: la misión
    link = kinds.index("suceso")
    state = {"paso": link}
    controller._prepare_missions(story, setup, link, state)
    assert "Le debes un favor a Mira" in client.prompt and "objetivo_parte" in client.schema["properties"]
    assert state["partes"] == {"2": "Averiguar quién paga a Brenn"}
    # y es el objetivo desde ya (partida de Dario, 10 dic: volvía la misión del mundo, ya hecha a medias)
    assert state["objetivo"] == "Averiguar quién paga a Brenn"
    assert story.load_log()[-1].startswith("- Cierre de la parte 1: Aria salvó a Brenn")
    assert "objetivo de esta parte (parte 2): Averiguar quién paga a Brenn." in \
        controller._scene_message(story, state, "").content
    # el clímax no abre una parte nueva: no pide objetivo
    controller._prepare_missions(story, setup, kinds.index("climax"), {"paso": kinds.index("climax")})
    assert "objetivo_parte" not in client.schema["properties"]


def test_en_la_tension_de_una_mision_el_narrador_ve_lo_que_se_avecina(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    kinds, steps = controller._kinds(setup), controller._steps(setup)
    mission = kinds.index("mision")
    ahead = controller._ahead_line(setup, {"paso": mission})
    assert "no lo reveles" in ahead and steps[kinds.index("suceso")][1] in ahead
    assert controller._ahead_line(setup, {"paso": 0}) == ""  # en el prólogo, no


def test_una_decision_vuelve_unos_turnos_despues_con_su_carta(tmp_path):
    from fabula.models import decisions
    client = StoryClient([analysis() | {"decision": "Perdonaste a Brenn aunque te había robado."}]
                         + [analysis() for _ in range(decisions.ECHO_MAX + 1)])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    story = controller.story(conv.id)
    play(controller, conv.id, "Le perdono")
    entry = story.load_state()["decisiones"][0]
    assert entry["texto"] == "Perdonaste a Brenn aunque te había robado" and "carta" in entry
    assert controller.sheets(conv.id)["decisiones"] == ["Perdonaste a Brenn aunque te había robado"]
    seen = None
    for turn in range(2, decisions.ECHO_MAX + 3):
        "".join(controller.send(conv.id, "Sigo"))
        if any("vuelve una decisión" in m.content for m in client.received):
            seen = turn
            assert "Perdonaste a Brenn" in next(m.content for m in client.received if "vuelve una decisión" in m.content)
            result = controller.analyze_last(conv.id)
            assert any("Vuelve tu decisión" in m["content"] for m in result["messages"])
            break
        controller.analyze_last(conv.id)
    assert seen == entry["vuelve"]  # justo en el turno que le tocaba, y solo una vez
    assert story.load_state()["decisiones"][0]["vuelto"]
    "".join(controller.send(conv.id, "Sigo"))
    assert not any("vuelve una decisión" in m.content for m in client.received)


def test_el_pulso_sigue_lo_que_pide_la_escena(tmp_path):
    from fabula.controllers.turn_prompt import MAX_STEP_TURNS, STUCK_HELP
    controller, _ = make(tmp_path, StoryClient([]))
    story = Story(tmp_path / "p")
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    mission = controller._kinds(setup).index("mision")
    controller.rng.random = lambda: 0.99  # a suertes saldría respiro
    # la misión lleva varios turnos sin avanzar: el mundo echa una mano
    assert controller._pulse(setup, {"paso": mission, "atascado": STUCK_HELP}) == "empuje"
    # muchos turnos, pero avanzando: sin empuje (partida de Dario, 10 dic: las misiones ya no tienen tope de tiempo)
    assert controller._pulse(setup, {"paso": mission, "turnos_en_paso": MAX_STEP_TURNS + 3}) == "respiro"
    # un hilo olvidado vuelve, y no otra vez hasta pasados unos turnos
    threads.save(story.threads_path, {threads.OPEN: ["(Turno 1) Le debes un favor a Mira."], threads.CLOSED: []})
    state = {"paso": mission, "turno": 9, "inicio_paso": 7}
    assert controller._pulse(setup, state, story) == "retomar"
    assert "Le debes un favor a Mira." in controller._scene_message(story, state, "", "retomar").content
    assert controller._pulse(setup, state | {"retomado": 8}, story) == "respiro"
    assert controller._pulse(setup, {"paso": mission, "turno": 3}, story) == "respiro"  # aún es reciente
    # una decisión que vuelve ya es el suceso del turno
    echo = {"texto": "Mentiste a Brenn", "turno": 1, "vuelve": 10, "vuelto": False, "carta": "El Sol", "invertida": False}
    assert controller._pulse(setup, state | {"decisiones": [echo]}, story) == ""


def test_el_mundo_se_mueve_fuera_de_escena(tmp_path):
    from fabula.models import offscreen
    from fabula.models.analyst import parse as parse_analysis
    controller, _ = make(tmp_path, StoryClient([]))
    story = Story(tmp_path / "p")
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    kinds = controller._kinds(setup)
    reveal, twist = controller._landmarks(setup)
    assert kinds[reveal] == kinds[twist] == "suceso" and reveal == twist  # la corta: un solo suceso, el giro
    mission = kinds.index("mision")
    move = {"nombre": "Brenn", "paso": mission, "carta": "El Sol", "invertida": True}
    state = {"paso": mission, "amenaza": 3, "movimientos": [move]}
    # el director deja entrar UNA sola cosa nueva por turno, por prioridad; lo demás espera
    key, line = controller._event(story, setup, state, "tension")
    assert key == "movimiento" and "Brenn" in line and "fuera de escena" in line
    assert "pista" not in line and "se acerca" not in line
    told = state | {"movimientos": [move | {"contado": True}]}  # ya contado: ahora le toca a la pista
    assert controller._event(story, setup, told, "tension")[0] == "pista"
    assert controller._event(story, setup, told | {"pistas": 2}, "tension")[0] == "amenaza"
    assert controller._event(story, setup, told | {"pistas": 2}, "respiro") == ("", "")  # en un respiro, nada
    assert controller._event(story, setup, told, "retomar") == ("", "")  # «retomar» ya es lo nuevo del turno
    assert controller._event(story, setup, state, "retomar")[0] == "movimiento"  # salvo la noticia del rostro
    echo = {"texto": "Mentiste a Brenn", "turno": 1, "vuelve": 1, "vuelto": False, "carta": "El Sol", "invertida": False}
    assert controller._event(story, setup, state | {"decisiones": [echo]}, "tension")[0] == "eco"  # la decisión, antes
    after = controller._event(story, setup, {"paso": twist + 1, "amenaza": 6, "pistas": 2}, "tension")
    assert after[0] != "amenaza"  # ya estalló
    assert parse_analysis({"pista_secreto": True}, None).clue and not parse_analysis({}, None).clue
    assert offscreen.advance(offscreen.THREAT_SLOTS) == offscreen.THREAT_SLOTS


def test_personajes_con_arco_lazos_y_tu_pasado_a_prueba(tmp_path):
    from fabula.models import arcs
    from fabula.models.characters import ROLE, Character
    client = StoryClient([analysis(presentes=[{"nombre": "Brenn", "quien": "x", "quiere": ""},
                                              {"nombre": "Mira", "quien": "y", "quiere": ""}])
                          | {"lazos": [{"de": "Brenn", "a": "Mira", "lazo": "le debe dinero"}]}])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    story = controller.story(conv.id)
    for name in ("Brenn", "Mira"):
        story.characters.save(Character(name, "alguien", {ROLE: "rostro"}))
    story.save_state({"presentes": ["Brenn", "Mira"]})
    play(controller, conv.id, "Les miro")
    brenn = next(c for c in story.characters.all() if c.name == "Brenn")
    assert brenn._items(arcs.LINKS) == ["Mira: le debe dinero"]
    assert next(s for s in controller.sheets(conv.id)["personajes"] if s["nombre"] == "Brenn")["lazos"]

    setup = ARIA | {"mundo": world(), "duracion": "corta", "pesa": "Delaté a mi hermano"}
    story.save_setup(setup)
    kinds = controller._kinds(setup)
    mission = kinds.index("mision")
    state = {"paso": mission, "turnos_en_paso": arcs.TEST_TURN, "presentes": ["Brenn", "Mira"]}
    if controller._odd_event(setup, state, mission):  # lo extraño le gana ese turno: la prueba espera al siguiente
        assert controller._event(story, setup, state, "") == ("", "")
        state["turnos_en_paso"] += 1
    event = controller._event(story, setup, state, "")
    assert event[0] != "prueba_pasado"  # tu pasado es contexto, no trama (Miguel, 6 dic): ya no se pone a prueba
    scene = controller._scene_message(story, state, "", "", event[1]).content
    assert "Brenn → Mira: le debe dinero" in scene
    assert "Arco de Brenn: persigue lo que quiere" in scene
    last = len(kinds) - 3  # una mini-misión de la última parte
    assert kinds[last] == "mision"
    turn_card = {"carta": "La Torre", "invertida": True}
    lines = controller._arc_lines(setup, {"paso": last, "arcos": {"Brenn": turn_card}}, story.characters.all())
    assert any(l.startswith("Arco de Brenn") and "no retorno" in l and "ruptura" in l for l in lines)


def test_memoria_por_prioridades_y_diario(tmp_path):
    from fabula.models import memory
    client = StoryClient([analysis(cronica="Mira te regaló un anillo de plata.")] + [analysis()] * 30)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    story = controller.story(conv.id)
    play(controller, conv.id, "Hablo con Mira")
    for i in range(9):  # el momento se queda atrás: ya no está en los turnos que el narrador recibe enteros
        play(controller, conv.id, f"Camino {i}")

    # cuando venga al caso: vuelve si la escena lo toca, y no si no
    "".join(controller.send(conv.id, "Le enseño a Mira el anillo de plata"))
    assert any("Viene al caso" in m.content and "anillo de plata" in m.content for m in client.received)
    controller.analyze_last(conv.id)
    "".join(controller.send(conv.id, "Miro las nubes"))
    assert not any("Viene al caso" in m.content for m in client.received)
    controller.analyze_last(conv.id)

    # el Diario: fijar, corregir, archivar, recuperar y añadir
    diary = controller.sheets(conv.id)["diario"]
    moment = diary["momentos"][0]
    assert moment["texto"] == "Mira te regaló un anillo de plata."
    diary = controller.diary_action(conv.id, "momentos", moment["i"], "corregir", "Mira te regaló un anillo de oro.")
    assert "(Turno 1) Mira te regaló un anillo de oro." in story.load_chronicle()  # conserva el turno
    diary = controller.diary_action(conv.id, "momentos", moment["i"], "fijar")
    assert diary["siempre"][0]["texto"] == "Mira te regaló un anillo de oro."
    "".join(controller.send(conv.id, "Miro las nubes"))
    assert any(m.content.startswith("Siempre presente") and "anillo de oro" in m.content for m in client.received)
    controller.analyze_last(conv.id)
    diary = controller.diary_action(conv.id, "momentos", moment["i"], "archivar")
    assert diary["momentos"] == [] and diary["archivo"][0]["texto"] == "Mira te regaló un anillo de oro."
    "".join(controller.send(conv.id, "Le enseño a Mira el anillo de oro"))
    assert not any("Viene al caso" in m.content for m in client.received)  # archivado: ya no se envía
    controller.analyze_last(conv.id)
    diary = controller.diary_action(conv.id, "archivo", 0, "recuperar")
    assert diary["archivo"] == [] and len(diary["momentos"]) == 1
    diary = controller.diary_action(conv.id, "siempre", -1, "añadir", "Nela es mi hermana")
    assert [e["texto"] for e in diary["siempre"]] == ["Mira te regaló un anillo de oro.", "Nela es mi hermana"]
    diary = controller.diary_action(conv.id, "siempre", 0, "quitar")
    assert [e["texto"] for e in diary["siempre"]] == ["Nela es mi hermana"]
    assert memory.load(story.diary_path)[memory.ARCHIVE] == ["Mira te regaló un anillo de oro."]
    assert controller.diary_action(conv.id, "siempre", 5, "corregir", "x") is None  # fuera de rango
    assert controller.diary_action(conv.id, "resumen", 0, "fijar") is None  # acción que no vale ahí
    # un hilo fijado deja de ser hilo
    threads.save(story.threads_path, {threads.OPEN: ["(Turno 2) Le debes un favor a Mira."], threads.CLOSED: []})
    diary = controller.diary_action(conv.id, "hilos", 0, "fijar")
    assert diary["hilos"] == [] and diary["siempre"][-1]["texto"] == "Le debes un favor a Mira."


def test_el_diario_por_la_web(tmp_path, monkeypatch):
    import pytest
    from fastapi import HTTPException
    from fabula.views import web
    controller, _ = make(tmp_path, StoryClient([]))
    conv = controller.create()
    monkeypatch.setattr(web, "controller", controller)
    result = web.edit_diary(conv.id, web.DiaryEdit(seccion="siempre", accion="añadir", texto="Odio el mar"))
    assert result["siempre"][0]["texto"] == "Odio el mar"
    with pytest.raises(HTTPException):
        web.edit_diary(conv.id, web.DiaryEdit(seccion="x", accion="y"))


def test_todo_se_ata_a_la_mision_principal(tmp_path):
    from fabula.models import offscreen
    controller, _ = make(tmp_path, StoryClient([]))
    story = Story(tmp_path / "p")
    w = world() | {"objetivo_final": "Destronar al Conde antes del invierno."}
    setup = ARIA | {"mundo": w, "duracion": "corta"}
    story.save_setup(setup)
    mission = controller._kinds(setup).index("mision")
    scene = controller._scene_message(story, {"paso": mission}, "", "tension").content
    assert "Rumbo:" not in scene and "Objetivo:" in scene  # en una misión, un solo objetivo a la vista: el del paso
    assert "estorbe o complique la misión" in scene
    big = next(i for i, k in enumerate(controller._kinds(setup)) if k == "suceso")
    scene = controller._scene_message(story, {"paso": big}, "", "").content  # en un gran momento, el rumbo entero
    assert "objetivo final" in scene and "Destronar al Conde antes del invierno" in scene
    assert "nada suelto" in scene
    assert controller.sheets  # el panel sigue enseñando solo el objetivo de la parte
    assert controller._part(setup, {"paso": mission})[1] == w["mision"].rstrip(".")
    move = {"nombre": "Brenn", "paso": 1, "carta": "El Sol", "invertida": False}
    assert "afecta a la misión" in offscreen.narrator_line(move)


def test_lo_extrano_del_acto_i_varia_de_partida_en_partida(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    seen_forms, seen_turns = set(), set()
    for name in ["Velmora", "Ardana", "Coruxe", "Trevia", "Lumbre", "Osaria", "Pelaya", "Quiro", "Rasca", "Sabín"]:
        setup = ARIA | {"mundo": world() | {"nombre": name}, "duracion": "corta"}
        mission = controller._kinds(setup).index("suceso") - 1  # la última misión antes del giro
        first = controller._step_line(setup, {"paso": mission, "turnos_en_paso": 0})
        second = controller._step_line(setup, {"paso": mission, "turnos_en_paso": 1})
        assert ("algo extraño" in first) != ("algo extraño" in second)  # en uno solo de los dos primeros turnos
        odd = first if "algo extraño" in first else second
        assert "una sola vez" in odd
        assert "algo extraño" not in controller._step_line(setup, {"paso": mission, "turnos_en_paso": 2})
        seen_turns.add("algo extraño" in first)
        seen_forms.add(odd.partition("ocurre algo extraño")[2].partition("(")[2].partition(")")[0])
        assert controller._step_line(setup, {"paso": mission, "turnos_en_paso": 1}) == second  # fijo dentro de la partida
    assert seen_turns == {True, False} and len(seen_forms) >= 2  # ni el mismo turno ni la misma forma siempre


def test_al_cambiar_de_parte_la_ia_repasa_toda_la_memoria_antes_de_planear(tmp_path):
    """La pausa entre partes: el análisis no planea la parte nueva, la deja para weave, que lee antes TODA la
    memoria (crónica antigua incluida, Diario, hilos, decisiones, rostros) y planea con ese repaso."""
    from fabula.models import memory

    class WeaveClient(StoryClient):
        def __init__(self):
            super().__init__([])
            self.reviewed, self.prompts = "", []

        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.prompts.append(messages[0].content)
            if "repaso" in schema["properties"]:
                self.reviewed = messages[1].content
                return {"repaso": "Aria tiene la llave; la deuda con Mira debe pesar ahora."}
            if "resumen" in schema["properties"]:
                return {"resumen": "Aria llegó al puerto y prometió cosas."}
            if "localizaciones" in schema["properties"]:
                return {"localizaciones": [], "momento": "Brenn la traiciona.", "cierre": "Aria salió del puerto.",
                        "objetivo_parte": "Averiguar quién paga a Brenn."}
            return analysis() | {"paso_cumplido": True}

    client = WeaveClient()
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    story = controller.story(conv.id)
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    story.save_setup(setup)
    kinds = controller._kinds(setup)
    link = kinds.index("suceso")
    story.add_chronicle("(Turno 1) Aria encontró una llave oxidada en la bodega.")  # lo más antiguo también llega
    memory.save(story.diary_path, {memory.ALWAYS: ["Mira es mi hermana."], memory.ARCHIVE: []})
    threads.save(story.threads_path, {threads.OPEN: ["(Turno 2) Le debes un favor a Mira."], threads.CLOSED: []})
    story.save_state({"paso": link - 1, "turnos_en_paso": 5, "decisiones": [{"texto": "Dejaste ir a Brenn",
                                                                                "turno": 1, "vuelve": 99, "vuelto": False}]})
    "".join(controller.send(conv.id, "Salgo del puerto"))
    result = controller.analyze_last(conv.id)
    assert result["tejer"] and story.load_state()["tejer"] == link
    assert not any("objetivo_parte" in p for p in client.prompts[1:])  # aún no se ha planeado nada

    woven = controller.weave(conv.id)
    for text in ("llave oxidada", "Mira es mi hermana", "Le debes un favor a Mira", "Dejaste ir a Brenn"):
        assert text in client.reviewed
    assert "Repaso de toda la historia" in client.prompts[-1] and "Aria tiene la llave" in client.prompts[-1]
    state = story.load_state()
    assert "tejer" not in state and state["partes"] == {"2": "Averiguar quién paga a Brenn"}
    assert woven["mensajes"][0]["content"] == "**La historia se teje** · Parte 2: Averiguar quién paga a Brenn"
    assert controller.weave(conv.id) == {"mensajes": []}  # ya hecho: no se repite


def test_si_la_pagina_no_pide_la_pausa_se_hace_antes_de_narrar(tmp_path):
    class Client(StoryClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            if "repaso" in schema["properties"]:
                return {"repaso": "Todo sigue."}
            if "localizaciones" in schema["properties"]:
                return {"localizaciones": [], "momento": "Algo cambia.", "objetivo_parte": "Seguir a Brenn."}
            return analysis()

    controller, _ = make(tmp_path, Client([]))
    conv = controller.create()
    story = controller.story(conv.id)
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    story.save_setup(setup)
    link = controller._kinds(setup).index("suceso")
    story.save_state({"paso": link, "tejer": link})
    "".join(controller.send(conv.id, "Sigo"))
    state = story.load_state()
    assert "tejer" not in state and state["repaso"] == "Todo sigue." and state["partes"]["2"] == "Seguir a Brenn"


def test_si_la_memoria_no_cabe_se_resume_por_trozos(tmp_path):
    from fabula.models import review

    class Client:
        calls = []

        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.calls.append(messages[1].content)
            return {"resumen": "Condensado."} if "resumen" in schema["properties"] else {"repaso": "Hecho."}

    client = Client()
    long = [("Crónica", [f"(Turno {i}) Pasó una cosa larguísima número {i} " + "y más " * 30 for i in range(200)])]
    assert review.review(client, long, 1) == "Hecho."
    assert 2 <= len(client.calls) <= review.MAX_CHUNKS + 1  # unos pocos resúmenes y el repaso
    assert "Condensado." in client.calls[-1]
    assert review.estimate_tokens(client.calls[-1]) <= review.BUDGET
    assert review.review(client, [("Vacío", [])], 1) == ""


def test_la_mision_tiene_su_respuesta_y_se_cierra_con_un_desenlace(tmp_path):
    """Tanda 3 (Miguel): con «descifrar la cifra» el narrador no sabía la respuesta y la escena daba vueltas 8 turnos;
    al agotarse el tiempo, el «empuje» no servía y la misión pasaba en silencio."""
    from fabula.controllers.turn_prompt import MAX_STEP_TURNS
    from fabula.models.steps import clue_line, outcome_line
    controller, _ = make(tmp_path, StoryClient([]))
    story = Story(tmp_path / "p")
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    mission = controller._kinds(setup).index("mision")
    key = {"clave": "la cifra es la fecha en que Antonio vendió la casa", "pistas": ["Sofía vio la venta"]}
    state = {"paso": mission, "turno": 2, "inicio_paso": 2, "claves_paso": {str(mission): key}}
    line = controller._step_line(setup, state)
    assert key["clave"] in line and "Sofía vio la venta" in line and "dale una pista" in line
    assert "Ya toca" in clue_line(key, MAX_STEP_TURNS // 2, MAX_STEP_TURNS)  # a media misión, la clave entera
    # el analista la da por cumplida en cuanto se sepa
    assert key["clave"] in controller._step_goal(setup, state, controller._steps(setup, state), mission)
    # el jugador la deja atrás: el juego escribe lo que pasa
    controller.rng.random = lambda: 0.99
    assert controller._pulse(setup, state | {"turnos_en_paso": MAX_STEP_TURNS - 1}) != "desenlace"  # sin tope de tiempo
    last = state | {"dejar_paso": mission}
    assert controller._pulse(setup, last) == "desenlace"
    text = controller._scene_message(story, last, "Miro el libro", "desenlace").content
    assert "ESTE TURNO" in text and key["clave"] in text
    assert "se adelanta" in outcome_line(key, "", "Mira", "Brenn", True)
    assert "Mira aparece" in outcome_line(key, "", "Mira", "Brenn", False)
    # sin clave, el objetivo
    assert "Abrir la caja" in outcome_line({}, "Abrir la caja, porque sí", "", "", False)
    # sin clave (falló la llamada), la regla corta solo con objetivos de averiguar o encontrar
    assert clue_line({}, 1, 6, "Descifrar la cifra del libro") and not clue_line({}, 1, 6, "Recoger aceite")


def test_una_sola_orden_por_turno():
    from fabula.controllers.turn_prompt import one_order
    # tanda 3: respiro + «llega el plazo» + escena atascada a la vez. Ahora el plazo manda y el pulso no se envía
    assert one_order("respiro", "plazo", "llega el plazo", True) == ("plazo", "llega el plazo", "suceso")
    assert one_order("desenlace", "plazo", "x", True) == ("", "", "pulso")  # el desenlace de la misión, antes que nada
    assert one_order("empuje", "pista", "x", False) == ("", "", "pulso")  # el empuje ya es lo nuevo: la pista espera
    assert one_order("rol", "eco", "x", False) == ("", "", "pulso")  # al rol no se le interrumpe
    assert one_order("rol", "", "", True) == ("", "", "atasco")  # salvo si la charla da vueltas
    assert one_order("tension", "", "", True) == ("", "", "atasco")
    assert one_order("tension", "", "", False) == ("", "", "")
