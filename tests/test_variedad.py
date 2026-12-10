import pytest
"""Que el narrador no se repita: lo ya usado, la forma como baraja y la intensidad que sube y baja."""
import random

from fabula.models import repeats
from fabula.models.narrator_prompt import CLASSIC_SHAPES, beat_intensity, deal_shape
from fabula.models.world import INTENSITY
from tests.fakes import ARIA, StoryClient, analysis, make, play


def test_avisa_de_arranques_y_palabras_repetidas_pero_no_de_nombres():
    turns = ["La luz temblaba. Brenn te mira entre las sombras, con un escalofrío.",
             "La luz cae sobre las sombras del puerto. Brenn calla y sientes un escalofrío.",
             "Un susurro recorre las sombras."]
    note = repeats.note(turns)
    assert "«La luz temblaba Brenn…»" in note and "«Un susurro recorre las…»" in note
    assert "sombras" in note and "escalofrío" in note and "brenn" not in note.lower().split("no uses")[1]
    assert repeats.note([]) == "" and repeats.note(["Hola."]).startswith("Ya usado")


def test_la_forma_no_se_repite_hasta_acabar_la_baraja():
    rng, used, seen = random.Random(3), [], []
    n = len(CLASSIC_SHAPES)
    for _ in range(n * 3):
        pick, used = deal_shape("noir", used, rng)
        seen.append(pick)
    assert sorted(seen[:n]) == list(range(n))  # una vuelta entera sin repetir
    assert all(a != b for a, b in zip(seen, seen[1:]))  # nunca la misma dos turnos seguidos


def test_la_intensidad_baja_en_los_respiros_y_sube_en_los_picos():
    assert beat_intensity("intensa", "calma", INTENSITY).startswith(INTENSITY["media"])
    assert beat_intensity("intensa", "pico", INTENSITY).startswith(INTENSITY["intensa"])
    assert beat_intensity("media", "", INTENSITY) == INTENSITY["media"]
    assert beat_intensity("suave", "calma", INTENSITY) == INTENSITY["suave"]
    assert beat_intensity("", "pico", INTENSITY) == ""


def test_el_narrador_recibe_lo_que_ya_ha_usado_y_la_baraja_se_guarda(tmp_path):
    client = StoryClient([analysis()] * 3)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"narrador": "noir"})
    play(controller, conv.id, "Miro alrededor")
    play(controller, conv.id, "Sigo")
    assert "Ya usado en tus últimos turnos" in client.received[-2].content  # lo último antes de tu acción
    assert len(controller.story(conv.id).load_state()["formas"]) == 2


def test_charlar_no_fuerza_tension_ni_gasta_el_paso(tmp_path):
    from fabula.controllers.turn_prompt import is_roleplay
    assert is_roleplay("«¿De dónde eres?»") and is_roleplay("Le sonrío y le pregunto por su hermano")
    assert not is_roleplay("Abro la puerta y entro") and not is_roleplay("Ataco al guardia") and not is_roleplay("")
    controller, _ = make(tmp_path, StoryClient([]))
    from fabula.models.world import parse
    from tests.fakes import WORLD_JSON
    setup = ARIA | {"mundo": parse(WORLD_JSON)[0]}
    controller.rng.random = lambda: 0.0  # el azar diría «tensión»
    state = {"paso": 2, "pulso": ["respiro", 5]}
    assert controller._pulse(setup, state, None, "—Cuéntame más de tu pueblo.") == "rol"
    assert controller._pulse(setup, state, None, "Salgo corriendo") != "rol"


def test_los_personajes_van_a_por_algo_y_el_bardo_no_abre_con_preposicion():
    from fabula.controllers.turn_prompt import TurnPrompt
    from fabula.models.narrator_prompt import NARRATOR_PROMPT, NARRATOR_STYLES, STYLE_EXAMPLES
    line = TurnPrompt._purpose_line({"tema": "Mira explica por qué huyó."}, [])
    assert "habla desde lo que quiere" in line and "«Mira explica por qué huyó»" in line
    assert "qué necesitan" in NARRATOR_PROMPT
    assert "en presente" in NARRATOR_PROMPT
    first = STYLE_EXAMPLES["bardo"].split()[0].lower()
    assert first not in {"y", "en", "bajo", "con", "entre", "sobre", "tras", "desde"}
    assert "en orden natural" in NARRATOR_STYLES["bardo"]


def test_la_longitud_cambia_con_lo_que_pasa(tmp_path):
    from fabula.models.world import parse
    from tests.fakes import WORLD_JSON
    controller, _ = make(tmp_path, StoryClient([]))
    setup = ARIA | {"mundo": parse(WORLD_JSON)[0]}
    kinds = controller._kinds(setup)
    mission = kinds.index("mision")
    assert controller._length(setup, {"paso": 0}, "", "Empieza") == "larga"  # el prólogo
    assert controller._length(setup, {"paso": mission}, "rol", "«¿Y tú quién eres?»") == "corta"
    assert controller._length(setup, {"paso": mission}, "tension", "Abro la puerta y entro") == "media"
    assert controller._length(setup, {"paso": kinds.index("suceso")}, "", "Sigo") == "larga"


def test_mesa_de_rol_contesta_quien_toca_elipsis_y_recuerdos():
    from fabula.controllers.turn_prompt import TurnPrompt
    from fabula.models.characters import Character
    mira, bram = Character("Mira", "", {}), Character("Bram", "", {})
    assert TurnPrompt._addressee_line([mira, bram], "«Mira, ¿vienes?»", "rol") == "Contesta Mira; los demás, como mucho, un gesto."
    assert TurnPrompt._addressee_line([mira], "«Hola»", "rol") == ""  # sola, no hace falta
    assert TurnPrompt._addressee_line([mira, bram], "Ataco a Bram", "") == ""
    assert "elipsis" in TurnPrompt._ellipsis_line({"turnos_lugar": 5}, "tension")
    assert TurnPrompt._ellipsis_line({"turnos_lugar": 5}, "rol") == "" and TurnPrompt._ellipsis_line({}, "") == ""
    mira.add_memory("(Turno 1) Le salvaste del puerto.")
    assert TurnPrompt._memory_line({"turno": 3}, [mira]) and not TurnPrompt._memory_line({"turno": 4}, [mira])
    assert not TurnPrompt._memory_line({"turno": 3}, [bram])


def test_ritmo_que_crece_respiro_tras_gran_momento_y_viajes_en_una_linea(tmp_path):
    from fabula.controllers.turn_prompt import TurnPrompt, travel_line
    from fabula.models.world import parse
    from tests.fakes import WORLD_JSON
    assert TurnPrompt._rising(0.5, 0, 9) < 0.5 < TurnPrompt._rising(0.5, 8, 9)
    assert "en una frase" in travel_line("Voy al puerto a buscar a Mira") and travel_line("Espero hasta el alba")
    assert travel_line("Le pregunto por el puerto") == ""
    controller, _ = make(tmp_path, StoryClient([]))
    setup = ARIA | {"mundo": parse(WORLD_JSON)[0]}
    kinds = controller._kinds(setup)
    after = kinds.index("climax") + 1  # lo que viene después de un gran momento
    controller.rng.random = lambda: 0.0  # el azar diría «tensión»
    assert controller._pulse(setup, {"paso": after, "pulso": ["", 0]}) == "respiro"


def test_el_narrador_cuenta_claro():
    from fabula.models.narrator_prompt import CLASSIC_SHAPES, NARRATOR_PROMPT
    assert "quién habla" in NARRATOR_PROMPT
    assert not any("nadie más ve" in s or "antes de verse" in s for s in CLASSIC_SHAPES)


def test_pedir_pista_tras_rato_sin_avanzar(tmp_path):
    from fabula.models.world import parse
    from tests.fakes import WORLD_JSON
    from fabula.controllers.chat import HINT_AFTER
    client = StoryClient([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    setup = ARIA | {"mundo": parse(WORLD_JSON)[0]}
    controller.story(conv.id).save_setup(setup)
    mission = controller._kinds(setup).index("mision")
    assert not controller._hint_ready(setup, {"paso": mission, "turnos_en_paso": HINT_AFTER - 1})
    assert controller._hint_ready(setup, {"paso": mission, "turnos_en_paso": HINT_AFTER})
    assert not controller._hint_ready(setup, {"paso": 0, "turnos_en_paso": 9})  # el prólogo no es una misión
    assert controller.hint(conv.id) == {"accion": "hola"}  # lo que propone la IA (aquí, «ho» + «la»)
    assert "Objetivo ahora" in client.received[0].content and "Plan de este paso" in client.received[0].content


def test_en_una_mision_el_objetivo_no_salta_a_lo_que_hagas(tmp_path):
    from tests.fakes import WorldClient
    client = WorldClient([analysis() | {"objetivo": "Comprar pan"}] * 3)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "Empieza")  # el prólogo dura un turno: ya en la primera mini-misión
    result = play(controller, conv.id, "Compro pan")
    state = controller.story(conv.id).load_state()
    assert controller._kinds(controller.story(conv.id).load_setup())[state["paso"]] == "mision"
    assert result["objetivo"] != "Comprar pan" and result["mision"]


def test_cada_objetivo_lleva_su_porque_y_al_cambiar_de_paso_se_avisa(tmp_path):
    from fabula.models.world import _places
    from tests.fakes import WorldClient
    line = _places([{"nombre": "La Abadía", "descripcion": "ruinas", "objetivo": "Recuperar el badajo.",
                     "porque": "Porque sin él la campana no suena."}])[0]
    assert line.endswith("| Objetivo: Recuperar el badajo, porque sin él la campana no suena")
    client = WorldClient([analysis()] * 3)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    result = play(controller, conv.id, "Empieza")  # del prólogo a la primera mini-misión
    notes = [m["content"] for m in result["messages"] if m["role"] == "note"]
    # partida de Sanae (7 dic): el objetivo nuevo no se cuenta antes que la historia; en la barra, «por descubrir»
    assert not any(n.startswith("Ahora") or "Conseguido" in n for n in notes)
    assert result["objetivo"] == "" and result["objetivo_pendiente"]
    assert controller.sheets(conv.id)["objetivo"] == "" and controller.sheets(conv.id)["objetivo_pendiente"]
    result = play(controller, conv.id, "Miro a mi alrededor")  # el narrador ya lo ha planteado: ahora sí
    notes = [m["content"] for m in result["messages"] if m["role"] == "note"]
    assert "Ahora: Recoger aceite." in notes
    assert result["objetivo"] == "Recoger aceite" and not result["objetivo_pendiente"]
    assert "Ahora: " not in " ".join(m["content"] for m in play(controller, conv.id, "Sigo")["messages"])


def test_cada_carta_de_la_tirada_trae_el_elemento_de_su_mision():
    """Miguel: la tirada depende de la duración y cada carta es una mini-misión con su elemento."""
    from fabula.models import elements, omens
    from fabula.models.tarot import VISIONS
    assert all(elements.from_card(c) in elements.ELEMENTS and elements.from_card(c) != "fiesta" for c in VISIONS)
    assert elements.from_card("El Ermitaño") == "mentor" and elements.from_card("Dos de Espadas") == "traicion"
    setup = {"duracion": "larga"} | omens.draw_story({"duracion": "larga"}, random.Random(4))
    cards = omens.spread(setup)
    dealt = elements.from_spread(cards)
    assert [e["n"] for e in dealt] == list(range(1, 11))
    # lo marcado ocupa un hueco y se queda con la carta de ese hueco
    marked = elements.from_spread(cards, ["fiesta"])
    spot = next(e for e in marked if e.get("elegido"))
    assert spot["clave"] == "fiesta" and spot["carta"] == cards[spot["n"] - 1]["carta"]
    kinds = ["prologo"] + ["mision"] * 3 + ["suceso"] + ["mision"] * 7 + ["climax", "despues"]
    placed = elements.deal_spread(dealt, kinds)
    assert [e["paso"] for e in placed] == [i for i, k in enumerate(kinds) if k == "mision"]
    assert sum(1 for e in placed if e.get("rostro")) <= 6  # como mucho dos papeles por rostro
    short = elements.deal_spread(dealt[:3], kinds)  # menos elementos que misiones: cada uno en la de su carta
    assert [e["paso"] for e in short] == [1, 2, 3]
    # Miguel (7 dic): un elemento por acto, en la carta que lo abre; las demás cartas solo tiñen su misión
    few = elements.from_spread(cards, duration="larga")
    assert [e["n"] for e in few] == [1, 4, 9]
    missions = [i for i, k in enumerate(kinds) if k == "mision"]
    assert [e["paso"] for e in elements.deal_spread(few, kinds)] == [missions[n - 1] for n in (1, 4, 9)]
    assert [len(elements.from_spread(cards[:n], duration=d)) for n, d in ((3, "corta"), (5, "media"))] == [1, 2]


def test_la_carta_de_cada_mision_es_la_de_la_tirada(tmp_path):
    from tests.fakes import ARIA, WorldClient, analysis, make
    from fabula.models import omens
    client = WorldClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    cards = controller.draw_story({"duracion": "corta"})["cartas"]
    assert controller.start_story(conv.id, ARIA | cards | {"duracion": "corta"})
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    setup, state = story.load_setup(), story.load_state()
    kinds = controller._kinds(setup)
    missions = [i for i, k in enumerate(kinds) if k == "mision"]
    spread = omens.spread(setup)
    assert [state["cartas_pasos"][i]["carta"] for i in missions] == [c["carta"] for c in spread]
    assert [e["paso"] for e in state["elementos"]] == [missions[0]]  # corta: un acto, un elemento
    from fabula.models.world import places_rule, ROLES
    assert "va del antagonista" in places_rule(setup, 3, ROLES)  # cada lugar sigue su carta


def test_los_elementos_marcados_tienen_tope_segun_la_duracion():
    from fabula.models import elements
    many = ["mentor", "rival", "fiesta", "dilema"]
    assert [len(elements.marked({"duracion": d, "elementos": many})) for d in ("corta", "media", "larga")] == [1, 2, 3]


def test_la_tirada_del_formulario_ensena_huecos_y_elementos(tmp_path):
    from tests.fakes import make, FakeClient
    controller, _ = make(tmp_path, FakeClient())
    empty = controller.draw_story({"duracion": "larga"}, draw=False)
    assert len(empty["huecos"]) == 10 and not empty["tirada"] and empty["nombre"] == "Cruz celta"
    drawn = controller.draw_story({"duracion": "corta", "elementos": ["fiesta"]})
    assert [h["titulo"] for h in drawn["huecos"]] == ["El detonante", "El antagonista", "El desenlace"]
    assert [bool(c["elemento"]) for c in drawn["tirada"]] == [True, False, False]  # las otras solo tiñen su misión
    assert sum(c["elegido"] for c in drawn["tirada"]) == 1
    same = controller.draw_story(drawn["cartas"] | {"duracion": "corta"}, draw=False)  # al desmarcar: mismas cartas
    assert [c["carta"] for c in same["tirada"]] == [c["carta"] for c in drawn["tirada"]]
    assert not any(c["elegido"] for c in same["tirada"])


def test_un_elemento_repetido_en_la_tirada_vuelve_el_mismo():
    from fabula.models import elements
    cards = [{"clave": "rival", "n": 1, "carta": "El Emperador", "invertida": False},
             {"clave": "objeto", "n": 2, "carta": "El Mago", "invertida": False},
             {"clave": "rival", "n": 3, "carta": "Rey de Bastos", "invertida": True}]
    placed = elements.deal_spread(cards, ["prologo", "mision", "mision", "mision", "climax"])
    assert placed[0].get("rostro") and placed[2].get("vuelve") and not placed[2].get("rostro")
    line = " ".join(elements.narrator_lines(placed, 3))
    assert "Vuelve un elemento" in line and "el mismo personaje (nadie nuevo)" in line


def test_los_recursos_de_cada_voz_solo_con_intensidad_intensa():
    """Miguel: demasiados manierismos en suave/media; la voz va en vocabulario, tono y tiempo verbal."""
    from fabula.models.narrator_prompt import voice_block, STYLE_SHAPES
    plain = voice_block("noir", "", "", random.Random(0))
    strong = voice_block("noir", "", "", random.Random(0), strong=True)
    assert "recurso de esta voz" not in plain and "una comparación dura" in strong
    assert "Mantenla aunque" in plain and not STYLE_SHAPES  # mismas formas para todas las voces


def test_el_narrador_cuenta_con_peso_lo_que_hace_el_protagonista():
    from fabula.models.narrator_prompt import NARRATOR_PROMPT
    assert "Cuenta primero lo que hace el protagonista" in NARRATOR_PROMPT
    assert "No hables por él" in NARRATOR_PROMPT  # sin inventarle actos


def test_edades_en_franjas_de_cinco_y_rostros_con_edad():
    from fabula.models.world import AGE_BANDS, face_ages, age_rule, ROLES
    assert "25 a 30 años" in AGE_BANDS and "20 a 25 años" in AGE_BANDS
    for seed in range(20):
        ages = face_ages({"edad": "25 a 30 años"}, random.Random(seed))
        assert set(ages) == set(ROLES)
        near = [a for a in ages.values() if a in ("20 a 25 años", "25 a 30 años", "30 a 35 años")]
        assert len(near) >= 2 and "14 a 17 años" not in ages.values()  # dos cerca de ti, nunca un menor
    mentor = face_ages({"edad": "20 a 25 años", "papeles": {k: "te enseña lo que sabe" for k in ROLES}}, random.Random(1))
    assert all(AGE_BANDS.index(a) >= 4 for a in mentor.values())  # el papel de mentor pide más edad
    minor = face_ages({"edad": "14 a 17 años"}, random.Random(2))
    assert list(minor.values()).count("14 a 17 años") == 2
    assert "Edad de cada rostro: rostro_" in age_rule({"edad": "25 a 30 años", "edades_rostros": ages})


def test_el_globo_de_un_nombre_dice_quien_es_y_que_es_para_ti(tmp_path):
    """Miguel: al pasar por un nombre, contexto (oficio y qué es para ti), no sus manías."""
    from tests.fakes import ARIA, WorldClient, analysis, make
    controller, _ = make(tmp_path, WorldClient([analysis()]))
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA)
    from fabula.models.characters import Character, JOB, FOR_YOU
    story = controller.story(conv.id)
    story.characters.save(Character("Nela", "farera; habla sola y silba", {JOB: "farera del puerto", FOR_YOU: "te debe un favor"}))
    sheet = next(p for p in controller.sheets(conv.id, spoilers=True)["personajes"] if p["nombre"] == "Nela")
    assert sheet["oficio"] == "farera del puerto" and sheet["para_ti"] == "te debe un favor"


def test_las_ideas_escritas_a_mano_llegan_al_mundo_y_siguen_pesando():
    from fabula.models.world import premise
    assert "un duelo al amanecer" in premise({"ideas": "un duelo al amanecer"})


def test_avisa_de_frases_que_vuelven_y_de_copiar_al_jugador():
    from fabula.models import repeats
    turns = ["Mira tarda en responder. Fuera llueve.", "El tabernero cuenta monedas.",
             "Bram tarda en responder y se rasca la barba."]
    assert "tarda en responder" in repeats.phrases(turns)
    assert "«tarda en responder»" in repeats.note(turns)
    assert repeats.echoed("«No pienso volver a esa casa sin ti»", "—No pienso volver a esa casa sin ti —repites.")
    assert not repeats.echoed("«No pienso volver»", "Bram se encoge de hombros.")
    assert repeats.echo_rule("«Hola, Bram»") and not repeats.echo_rule("Abro la puerta.")


def test_lugares_y_genero_del_protagonista_fijos():
    from fabula.controllers.turn_prompt import fixed_places
    world = {"localizaciones": ["Valdeza: un pueblo de pescadores | Objetivo: x", "El Faro: viejo"]}
    assert fixed_places(world, ["La Lonja", "Valdeza"]) == ["Valdeza", "El Faro", "La Lonja"]


def test_la_charla_no_atasca_el_paso_para_siempre():
    import random
    from fabula.controllers.turn_prompt import TurnPrompt, STUCK_HELP
    tp = TurnPrompt.__new__(TurnPrompt)
    tp.rng = random.Random(1)
    setup = {"mundo": {}}
    tp._kinds = lambda s: ["prologo", "mision", "mision"]
    calm = {"paso": 1, "turno": 3, "inicio_paso": 2, "turnos_en_paso": 0}
    assert tp._pulse(setup, calm, None, "«¿Qué tal estás, Bram?»") == "rol"
    stuck = calm | {"atascado": STUCK_HELP}  # turnos sin avanzar (también los de charla)
    assert tp._pulse(setup, stuck, None, "«¿Qué tal estás, Bram?»") == "empuje"


def test_pistas_fijas_sin_repetir():
    from fabula.models import facts
    clues = facts.add_clues([], ["Iria vio a un hombre cojo junto al faro"])
    clues = facts.add_clues(clues, ["Iria vio un hombre cojo cerca del faro", "La cuerda estaba cortada a cuchillo"])
    assert len(clues) == 2 and "no cambia" in facts.clues_line(clues)


def test_el_plazo_llega_y_la_amenaza_actua_en_escena():
    import random
    from types import SimpleNamespace
    from fabula.controllers.turn_prompt import TurnPrompt, DEADLINE_TURNS
    tp = TurnPrompt.__new__(TurnPrompt)
    tp.rng = random.Random(1)
    tp._kinds = lambda s: ["prologo", "mision", "mision", "climax"]
    tp._odd_event = lambda *a: ""
    tp._echo = lambda *a: None
    tp._landmarks = lambda s: (0, 0)
    tp._ahead_line = lambda *a: ""
    story = SimpleNamespace(characters=SimpleNamespace(all=lambda: []))
    setup = {"mundo": {"amenaza_vigente": "La niebla avanza."}}
    state = {"paso": 1, "turno": 9, "plazo": {"texto": "antes del amanecer", "turno": 10 - DEADLINE_TURNS}}
    assert tp._event(story, setup, state, "")[0] == "plazo"
    state = {"paso": 1, "turno": 9, "turnos_en_paso": 3}
    assert tp._event(story, setup, state, "tension")[0] == "oposicion"
    assert tp._event(story, setup, state | {"opuesto": 1}, "tension")[0] != "oposicion"
    assert "Plazo en marcha" in tp._time_line({"turno": 2, "plazo": {"texto": "al mediodía", "turno": 2},
                                              "momento": "martes, 7:12"})


def test_el_analista_apunta_pistas_plazo_y_momento():
    from fabula.models.analyst import parse
    a = parse({"pistas": ["Tasca dice que la USB se borra a mediodía"], "plazo": "a mediodía",
               "momento": "lunes, 7:12"}, None)
    assert a.clues and a.deadline == "a mediodía" and a.moment == "lunes, 7:12"


def test_una_escena_eterna_se_cierra_si_o_si():
    from fabula.controllers.turn_prompt import TurnPrompt, SCENE_TURNS
    assert "ciérrala en este turno" in TurnPrompt._ellipsis_line({"turnos_lugar": 2 * SCENE_TURNS}, "rol")


def test_muletillas_en_los_dialogos_y_turno_copiado():
    from fabula.models import repeats
    turns = ["«Pues ya ves, Sorina», dice Marta.", "Marta suspira. «Pues ya ves… todo cambia».",
             "«Pues ya ves», repite ella."]
    assert "pues ya ves" in repeats.phrases(turns)
    before = "El forastero sonrió, un gesto seco que no alcanzó sus ojos. «Busco la esencia de la calma», replicó."
    assert repeats.copies(before, before) and not repeats.copies("Dejas caer el bolso y cantas fuerte.", before)


def test_ciudad_moderna_lleva_nombres_reales():
    from fabula.models.world import realistic
    assert realistic({"ambientacion": ["Ciudad moderna"]})
    assert not realistic({"ambientacion": ["Ciudad moderna", "Fantasía urbana"]})


def test_no_se_ve_el_trozo_que_copia_el_turno_anterior(tmp_path):
    from fabula.models import repeats
    prev = "Teyo dejó la herramienta sobre la mesa y te miró sin decir nada durante un buen rato largo."
    held = prev + "\nMarta se ríe."
    lines = held.split("\n")
    while len(lines) > 1 and repeats.copies(lines[0], prev):
        lines = lines[1:]
    assert lines == ["Marta se ríe."]


def test_la_salida_del_narrador_se_limpia_al_vuelo():
    from fabula.models import repeats
    prev = "Teyo dejó la herramienta sobre la mesa y te miró sin decir nada durante un buen rato largo."
    text = prev + "\nMarta se ríe, ahorita mismo, del pendejo de Teyo.\n¿A quién recurrirías ahora, o seguirías presionando a Teyo?"
    chunks = [text[i:i + 7] for i in range(0, len(text), 7)]
    out = "".join(repeats.clean_stream(chunks, prev))
    assert out.rstrip() == "Marta se ríe, ahora mismo, del idiota de Teyo."
    said = "Marta te mira.\n«¿Vienes conmigo o te quedas, Sorina?»"
    assert "".join(repeats.clean_stream([said])) == said  # la pregunta de un personaje se queda
    assert "".join(repeats.clean_stream(["¿Irías al faro o al puerto?"])) == "¿Irías al faro o al puerto?"


def test_objetos_y_hora_que_no_cambian():
    from fabula.models import facts
    objs = facts.add_objects([], ["el esquema dibujado con carbón", "una puerta de hierro macizo"])
    objs = facts.add_objects(objs, ["El esquema en arcilla", "la lámpara de aceite"])
    assert objs == ["el esquema dibujado con carbón", "una puerta de hierro macizo", "la lámpara de aceite"]
    assert "no les cambies material" in facts.objects_line(objs)
    assert facts.later_moment("martes, anochecer", "crepúsculo") == "martes, anochecer"
    assert facts.later_moment("tarde", "noche cerrada") == "noche cerrada"
    assert facts.later_moment("martes, noche", "miércoles, amanecer") == "miércoles, amanecer"


def test_el_plazo_puesto_al_empezar_la_mision_se_presenta():
    from fabula.controllers.turn_prompt import TurnPrompt
    line = TurnPrompt._time_line({"turno": 3, "plazo": {"texto": "antes del amanecer", "turno": 4, "nuevo": True}})
    assert "Plazo de esta misión: antes del amanecer" in line


def test_se_sabe_si_el_plazo_ya_se_ha_contado():
    from fabula.models import facts
    assert facts.mentions("Tienes hasta el amanecer, dice Tormo.", "antes del amanecer")
    assert facts.mentions("Dos días, ni uno más.", "en dos días como mucho")
    assert not facts.mentions("Isel rema.", "antes de la reunión de esta tarde")


def test_avisa_si_los_turnos_empiezan_por_la_misma_palabra():
    from fabula.models import repeats
    note = repeats.note(["El guardia joven tiembla.", "El canoso parpadea.", "Isel se ríe."])
    assert "ni por «el»" in note


def test_el_interes_romantico_tiene_la_edad_del_protagonista_tambien_al_regenerar():
    """Miguel: con un PJ de 19 años, el interés romántico salió de 29 y, al regenerar, de 34."""
    from fabula.models.world import AGE_BANDS, ROLES, ROMANCE_ROLE, age_rule, face_ages, respect_romance_age
    setup = {"edad": "18 a 20 años", "romance": "sí", "interes": "alguien de mi edad"}
    for seed in range(30):  # cada regeneración sortea edades nuevas: dos rostros siempre de tu franja
        ages = face_ages(setup, random.Random(seed))
        assert list(ages.values()).count("18 a 20 años") >= 2
        rule = age_rule(setup | {"edades_rostros": ages})
        assert "edad del protagonista" in rule
    mentors = face_ages(setup | {"papeles": {k: "te enseña lo que sabe" for k in ROLES}}, random.Random(3))
    assert "18 a 20 años" in mentors.values()  # aunque todos sean mentores, uno queda para el romance
    face = lambda n, edad: {"nombre": n, "edad": edad, "aspecto": f"Mujer de unos {edad} años, pelo corto", "pronombres": "ella"}
    # la IA eligió al de 34: pasa al rostro de su edad
    data = {"rostro_aprovecha": face("Ana", "34"), "rostro_acecho": face("Eva", "19"), "rostro_cambia": face("Lía", "52"),
            ROMANCE_ROLE[0]: "rostro_aprovecha"}
    assert respect_romance_age(data, setup)[ROMANCE_ROLE[0]] == "rostro_acecho"
    # ninguno de su edad: se le pone una dentro de su franja, también en el aspecto
    data |= {"rostro_acecho": face("Eva", "45")}
    fixed = respect_romance_age(data, setup)
    assert fixed[ROMANCE_ROLE[0]] == "rostro_aprovecha" and fixed["rostro_aprovecha"]["edad"] == "20"
    assert "20 años" in fixed["rostro_aprovecha"]["aspecto"] and "34" not in fixed["rostro_aprovecha"]["aspecto"]
    # siempre adulto, y si ya encaja no se toca
    assert respect_romance_age({"rostro_cambia": face("Sol", "16"), ROMANCE_ROLE[0]: "rostro_cambia"},
                               {"edad": "18 a 20 años"})["rostro_cambia"]["edad"] == "18"
    ok = {"rostro_cambia": face("Sol", "19"), ROMANCE_ROLE[0]: "rostro_cambia"}
    assert respect_romance_age(ok, setup) == ok
    assert AGE_BANDS.index("18 a 20 años") == 1


@pytest.mark.revision
def test_la_revision_rapida_arregla_solo_trozos_que_existen():
    from fabula.models import revise

    class Fake:
        def chat_json(self, messages, schema, **kw):
            return {"arreglos": [{"mal": "Ahora nada de tontas", "bien": "Ahora, nada de tonterías"},
                                 {"mal": "esto no está en el texto", "bien": "x"},
                                 {"mal": "la mecha que aún hueles a cera", "bien": "la mecha, que aún huele a cera"}]}

    text = "—Ahora nada de tontas —dice Isel, sopesando la mecha que aún hueles a cera."
    fixes = revise.review(Fake(), text)
    assert len(fixes) == 2
    assert revise.apply(text, fixes) == "—Ahora, nada de tonterías —dice Isel, sopesando la mecha, que aún huele a cera."


@pytest.mark.revision
def test_la_revision_cambia_el_turno_guardado(tmp_path):
    from fabula.controllers.chat import ChatController
    from fabula.models.conversation_store import ConversationStore
    from fabula.models.narrator_prompt import NARRATOR_PROMPT

    class Fake:
        model = "x"
        def chat_json(self, messages, schema, **kw):
            return {"arreglos": [{"mal": "nada de tontas", "bien": "nada de tonterías"}]}

    controller = ChatController(Fake(), ConversationStore(tmp_path / "t.db", NARRATOR_PROMPT), 8192, tmp_path / "p")
    conv = controller.create()
    controller.store.add_message(conv.id, "user", "Hola")
    controller.store.add_message(conv.id, "assistant", "Ahora nada de tontas.")
    fixed = controller._revise(conv.id, controller.story(conv.id), "Ahora nada de tontas.", "Turno 1")
    assert fixed == "Ahora nada de tonterías." and controller.store.get(conv.id).turns()[-1].content == fixed
    assert "«nada de tontas» → «nada de tonterías»" in (controller.story(conv.id).folder / "revisiones.md").read_text(encoding="utf-8")


@pytest.mark.revision
def test_con_ia_de_internet_la_revision_y_el_analista_van_a_la_vez(tmp_path):
    """Miguel, 7 dic: con DeepSeek, la revisión no espera al analista ni al revés (el turno queda antes)."""
    import threading
    from fabula.controllers.chat import ChatController
    from fabula.models import revise
    from fabula.models.conversation_store import ConversationStore
    from fabula.models.narrator_prompt import NARRATOR_PROMPT
    from tests.test_coherencia import analysis

    both = threading.Barrier(2, timeout=5)  # si no van a la vez, ninguna pasa de aquí y salta BrokenBarrierError

    class Fake:
        model, remote = "x", True
        def chat_json(self, messages, schema, **kw):
            both.wait()
            if schema is revise.SCHEMA:
                return {"arreglos": [{"mal": "nada de tontas", "bien": "nada de tonterías"}]}
            return analysis()

    controller = ChatController(Fake(), ConversationStore(tmp_path / "t.db", NARRATOR_PROMPT), 8192, tmp_path / "p")
    conv = controller.create()
    controller.store.add_message(conv.id, "user", "Hola")
    controller.store.add_message(conv.id, "assistant", "Ahora nada de tontas.")
    result = controller.analyze_last(conv.id)
    assert result["corregido"] == "Ahora nada de tonterías."
    assert controller.store.get(conv.id).turns()[-1].content == "Ahora nada de tonterías."


def test_nota_al_narrador_fija_corrige_y_manda_en_el_siguiente_turno(tmp_path):
    from fabula.controllers.chat import ChatController
    from fabula.models import memory
    from fabula.models.conversation_store import ConversationStore
    from fabula.models.narrator_prompt import NARRATOR_PROMPT

    class Fake:
        model = "x"
        def chat_json(self, messages, schema, **kw):
            assert "Iván sigue en la sala" in messages[0].content
            return {"arreglos": [{"mal": "Iván cruza la calle de enfrente", "bien": "Iván sigue en la sala"},
                                 {"mal": "no está en el turno", "bien": "x"}]}

    controller = ChatController(Fake(), ConversationStore(tmp_path / "t.db", NARRATOR_PROMPT), 8192, tmp_path / "p")
    conv = controller.create()
    controller.store.add_message(conv.id, "user", "Salgo a la calle")
    controller.store.add_message(conv.id, "assistant", "Llueve. Iván cruza la calle de enfrente.")
    result = controller.note(conv.id, "Iván sigue en la sala")
    assert result["corregido"] == "Llueve. Iván sigue en la sala."
    story = controller.story(conv.id)
    assert memory.load(story.diary_path)[memory.ALWAYS][0] == "Iván sigue en la sala"
    assert story.load_state()["nota_ahora"] == "Iván sigue en la sala"
    scene = controller._scene_message(story, story.load_state(), "Miro a Iván").content
    assert scene.startswith("Corrección del jugador")
    assert controller.note(conv.id, "   ") is None


def test_saltos_de_tiempo_y_escenas_atascadas_llegan_justo_antes_de_la_voz(tmp_path):
    """Tanda 2 (Gemma): tras «tres días después, en la capital» Carmen aparecía allí, y escenas de siete turnos
    iguales. El salto deja atrás a los de antes y la pauta va pegada a la acción, con un suceso si la escena no se
    mueve (mejor de un hilo abierto)."""
    from fabula.controllers.turn_prompt import leaves_alone, travel_line
    from fabula.models import threads
    from fabula.models.characters import MEMORIES, THOUGHTS, WANTS, Character
    assert leaves_alone("Tres días después, ya en la capital, busco la imprenta") and leaves_alone("Voy al puerto")
    assert leaves_alone("Tres días después, en la capital, llamo por el móvil que nunca tuvimos")  # tanda 3
    assert not leaves_alone("Vamos al puerto") and not leaves_alone("Al día siguiente vuelvo a la posada con Carmen")
    assert travel_line("Voy a buscar la llave") == "" and travel_line("Vuelvo a hablar con Mira") == ""
    assert "qué ha cambiado" in travel_line("Al día siguiente vuelvo a la posada")

    class Client(StoryClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            return {"no_cuadra": ""} if "no_cuadra" in schema["properties"] else super().chat_json(
                messages, schema, temperature, max_tokens)

    client = Client([])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    story = controller.story(conv.id)
    for name in ("Carmen", "Mira"):
        story.characters.save(Character(name, "", {THOUGHTS: "", MEMORIES: "", WANTS: ""}))
    threads.save(story.threads_path, {threads.OPEN: ["(Turno 2) La deuda con el impresor."], threads.CLOSED: []})
    story.save_state(story.load_state() | {"presentes": ["Carmen", "Mira"], "tema": "la deuda", "tema_turnos": 7})
    "".join(controller.send(conv.id, "Tres días después, ya en la capital, busco la imprenta"))
    system = [m.content for m in client.received if m.role == "system"]
    assert not any("### Carmen" in s or "### Mira" in s for s in system)  # se quedaron en el pueblo
    move = next(i for i, s in enumerate(system) if "va solo" in s)
    assert "La escena lleva 8 turnos sin moverse" in system[move] and "La deuda con el impresor." in system[move]
    assert move == len(system) - 2 and "Longitud" in system[-1]  # lo penúltimo: después solo la voz
    assert not any("turnos igual" in s for s in system)  # la pauta suave no se suma a la del suceso


def test_los_elementos_son_recursos_y_se_combinan_en_los_rostros():
    """Miguel (7 dic): un mentor, un rival o un interés romántico no son una trama, solo elementos que el jugador puede
    usar; y pueden salir combinados (un mentor puede ser el interés romántico)."""
    from fabula.models import elements
    mentor = {"clave": "mentor", "paso": 1, "carta": "El Ermitaño", "invertida": True, "rostro": True}
    loss = {"clave": "perdida", "paso": 3, "carta": "La Muerte", "invertida": False}
    role = elements.CHARACTER_ROLES["mentor"][0][1] + " y interés romántico"
    assert elements.character_elements(role, [loss, mentor]) == [mentor]
    assert elements.character_elements("otra cosa", [mentor]) == []
    # en su misión se presenta como recurso; después, solo junto a su ficha, sin repetirlo cada turno como orden
    now = " ".join(elements.narrator_lines([mentor, loss], 1))
    assert "puede usar" in now and "pídele" not in now.lower()
    assert elements.narrator_lines([mentor, loss], 2) == []
    assert "le pide consejo" in elements.use_line("Raúl", [mentor], role, 2) and not elements.use_line("Raúl", [mentor], role, 0)
    [row] = elements.resources([mentor], 2, {"Raúl": role, "Sara": "otra"})
    assert row["titulo"] == "Raúl · Un mentor" and row["uso"].startswith("Pídele consejo") and "Ermitaño" in row["carta"]
    # sin hueco libre, un elemento de personaje se combina con el rostro de su primera preferencia (dos como mucho)
    cast = elements.cast_roles(["mentor", "traicion", "aliado"])
    assert len(cast) == 2 and any("+" in held for held, _ in cast.values())
    assert set(elements.cast_keys(["mentor", "traicion", "aliado"])) == {"mentor", "traicion", "aliado"}


def test_mision_de_sirea_conseguido_solo_si_se_logra_y_el_objetivo_nuevo_sale_en_escena(tmp_path):
    """Partida de Sirea: «Conseguido» salía al pasar el paso por tiempo, el objetivo quedaba detrás de otros avisos y
    el nuevo solo estaba en el panel; saber dónde están los apuntes cerraba «Recuperar los apuntes»."""
    from tests.fakes import WorldClient

    def mission(done):
        # cumplida, solo ese turno: la parte siguiente no se cumple sola
        client = WorldClient([analysis()] + ([analysis() | {"paso_cumplido": True}] + [analysis()] * 12 if done
                                             else [analysis()] * 12))
        controller, _ = make(tmp_path / str(done), client)
        conv = controller.create()
        controller.start_story(conv.id, ARIA)
        controller.create_world(conv.id)
        play(controller, conv.id, "Empieza")  # ya en la primera mini-misión
        return controller, conv, client

    controller, conv, client = mission(True)
    story = controller.story(conv.id)
    state = story.load_state()
    state["claves_paso"] = {"1": {"clave": "la campana está en la torre norte", "pistas": []}}
    story.save_state(state)
    check = controller._step_goal(story.load_setup(), story.load_state(), controller._steps(story.load_setup(), state), 1)
    assert "si lo que pide es averiguar algo" in check and "no basta" in check
    for _ in range(4):
        result = play(controller, conv.id, "Subo a la torre y toco la campana")
        notes = [m for m in result["messages"] if m["role"] in ("note", "tarot")]
        if any(m["content"].startswith("Conseguido") for m in notes):
            break
    assert notes[0]["role"] == "note" and notes[0]["content"].startswith("Conseguido: ")  # el objetivo, lo primero
    play(controller, conv.id, "Miro alrededor")
    told = [m.content for m in client.received if m.role == "system"]
    assert any("Empieza una parte nueva" in t and "Que se entienda sin mirar el panel" in t for t in told)
    "".join(controller.send(conv.id, "Sigo"))  # solo el primer turno de la parte
    assert not any("Empieza una parte nueva" in m.content for m in client.received)

    controller, conv, _ = mission(False)
    story = controller.story(conv.id)
    play(controller, conv.id, "¿Ya está? ¿Qué falta?")  # a la segunda, el paso se da por pasado sin lograrlo
    notes = [m["content"] for m in play(controller, conv.id, "¿Ya está?")["messages"] if m["role"] == "note"]
    assert any(n.startswith("Queda pendiente: ") for n in notes) and not any("Conseguido" in n for n in notes)
    assert story.load_state()["misiones_pendientes"]  # se puede conseguir más tarde (partida de Dario)


def test_tanda_4_preguntas_repetidas_nombres_sin_presentar_y_lo_que_no_cuadra_junto_a_la_accion(tmp_path):
    from fabula.models import repeats, revise
    turns = ["—¿Qué buscas exactamente? —pregunta Raúl.", "Llueve.", "—¿Qué buscas exactamente? —insiste Raúl."]
    assert repeats.asked(turns) == ["¿Qué buscas exactamente?"]
    assert "«¿Qué buscas exactamente?»" in repeats.note(turns)
    ctx = revise.context(known=["Markos", "La Cuesta"], me="Efthymia")
    assert "ya conoce a: Markos, La Cuesta" in ctx and "se llama Efthymia" in ctx

    class Judge(StoryClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            if "no_cuadra" in schema["properties"]:
                return {"no_cuadra": "no lleva ningún cuchillo"}
            return super().chat_json(messages, schema, temperature, max_tokens)

    client = Judge([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    play(controller, conv.id, "Entro en la posada")
    "".join(controller.send(conv.id, "Saco el cuchillo que nunca he tenido"))
    system = [m.content for m in client.received if m.role == "system"]
    assert "no lleva el cuchillo" in system[-2]  # sin IA (tanda 5) y lo penúltimo: justo antes de la voz
    from fabula.models.facts import pulled_from_nowhere as pulled
    assert pulled("Saco una navaja de marfil que jamás he tenido", []).startswith("no lleva una navaja")
    assert pulled("Saco el fajo de billetes", []) and not pulled("Saco la llave y abro", [])
    assert not pulled("Saco el revólver", ["un revólver viejo"]) and not pulled("Cojo el cuchillo", [], "un cuchillo")


def test_al_llegar_al_climax_el_objetivo_de_la_mision_de_antes_no_se_queda(tmp_path):
    """Partida de Sanae (8 dic): tras cumplir la última misión, «La elección» seguía con su objetivo ya logrado."""
    from tests.fakes import WorldClient
    client = WorldClient([analysis()] + [analysis() | {"paso_cumplido": True}] * 60)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    story = controller.story(conv.id)
    setup = story.load_setup()
    story.save_setup(setup | {"mundo": setup["mundo"] | {"objetivo_final": "Decidir con Bram qué hacer con la campana"}})
    kinds = controller._kinds(story.load_setup())
    play(controller, conv.id, "Empieza")
    for i in range(40):
        before = story.load_state()
        if kinds[before["paso"]] == "climax":
            break
        result = play(controller, conv.id, f"Hago lo que toca {i}")
    else:
        pytest.fail("no se llegó al clímax")
    final = (story.load_setup()["mundo"].get("objetivo_final") or "").rstrip(".")
    goal = before["objetivo"]
    assert final and final.lower()[:20] in goal.lower()  # la meta final, no la misión de antes
    assert result["objetivo"] == "" and result["objetivo_pendiente"]  # se ve cuando la historia lo plantee


def test_al_cerrar_una_escena_el_narrador_abre_la_siguiente(tmp_path):
    """Miguel (8 dic): al acabar una escena, aviso con «Continuar» y el narrador presenta la siguiente con un
    «Hasta ahora…», sin esperar a que el jugador escriba."""
    from fabula.controllers.chat import OPENING_ASK, OPENING_SHOWN
    from tests.fakes import WorldClient
    client = WorldClient([analysis(), analysis() | {"paso_cumplido": True}] + [analysis()] * 6)
    controller, store = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    first = play(controller, conv.id, "Empieza")  # del prólogo a la primera misión: sin aviso, sigues jugando
    assert not first["abrir"] and first["cerrado"] == ""
    result = play(controller, conv.id, "Toco la campana")
    assert result["abrir"] and result["logrado"] and result["cerrado"].startswith("Conseguido: ")
    "".join(controller.send(conv.id, "lo que sea", opening=True))
    assert any("Hasta ahora" in m.content for m in client.received if m.role == "user")
    turns = store.get(conv.id).messages
    assert [m.content for m in turns if m.role == "user"][-1] == OPENING_SHOWN and "Hasta ahora" in OPENING_ASK
    assert not controller.analyze_last(conv.id)["abrir"]  # la escena ya está abierta: no se vuelve a pedir


def test_tanda_6_saltos_validos_objetos_que_no_se_sacan_y_segundo_borrador(tmp_path, monkeypatch):
    from fabula.models import facts, revise
    from fabula.models.facts import pulled_from_nowhere as pulled
    assert "viajar o dejar pasar días sí cuadra" in facts.CHECK_RULE
    assert pulled("Dejo caer la navaja abierta entre los pliegues de la manga", [])
    assert pulled("Palpo el revólver bajo la chaqueta", []) and not pulled("Palpo el revólver", ["revólver"])

    class Drafter:
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.system = messages[0].content
            return {"arreglos": [{"mal": "—El valle no olvida.", "bien": "—Aquí todos recuerdan lo del incendio."},
                                 {"mal": "no está en el texto", "bien": "x"}]}

    d = Drafter()
    text = "Llueve. —El valle no olvida. —Dolores se cruza de brazos."
    assert revise.dialogue_draft(d, text, known=["Dolores"]) == [("—El valle no olvida.",
                                                                  "—Aquí todos recuerdan lo del incendio.")]
    assert "ya conoce a: Dolores" in d.system

    # encendido con FABULA_CON=borrador, el turno guardado pasa por las dos revisiones
    class Client(StoryClient):
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            if messages[0].content.startswith("Eres editor de diálogos"):
                return {"arreglos": [{"mal": "hola", "bien": "hola, soy Mira"}]}
            if "arreglos" in schema["properties"]:
                return {"arreglos": []}
            return super().chat_json(messages, schema, temperature, max_tokens)

    monkeypatch.setenv("FABULA_CON", "borrador")
    client = Client([analysis()] * 3)
    controller, store = make(tmp_path, client)
    conv = controller.create()
    play(controller, conv.id, "Miro")
    last = store.get(conv.id).turns()[-1].content
    monkeypatch.delenv("FABULA_CON")
    assert last == "hola, soy Mira"
    assert "(borrador)" in (controller.story(conv.id).folder / "revisiones.md").read_text(encoding="utf-8")


def test_el_narrador_local_piensa_salvo_que_se_apague(monkeypatch):
    import io
    import json as _json
    from fabula.models import llm_client
    from fabula.models.conversation import Message
    sent = []

    def fake_urlopen(req, timeout=None):
        sent.append(_json.loads(req.data))
        return io.BytesIO(b'{"message": {"content": "hola"}}\n{"done": true}\n')

    monkeypatch.setattr(llm_client.urllib.request, "urlopen", fake_urlopen)
    client = llm_client.OllamaClient("http://x", "gemma", 4096)
    monkeypatch.delenv("FABULA_SIN", raising=False)
    assert "".join(client.stream_chat([Message("user", "hola")])) == "hola"
    monkeypatch.setenv("FABULA_SIN", "piensa")
    assert "".join(client.stream_chat([Message("user", "hola")])) == "hola"
    assert [b["think"] for b in sent] == [True, False]


def test_partida_de_dario_las_misiones_no_se_cierran_por_tiempo(tmp_path):
    """Partida de Dario (10 dic): las dos misiones se cerraron a los 6 turnos («Se queda sin hacer») mientras las
    estaba haciendo, y el agua que consiguió después no contó. Ahora solo cuentan los turnos sin avanzar: a los
    STUCK_ASK se pregunta; si la deja atrás, queda pendiente y se reconoce si la consigue más tarde."""
    from fabula.controllers.turn_prompt import STUCK_ASK, STUCK_HELP
    from tests.fakes import WorldClient
    class Client(WorldClient):  # solo el analista gasta la lista; lo demás (juez, revisión…), vacío
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            if "paso_cumplido" in schema.get("properties", {}) or "Diseñas el mundo" in messages[0].content:
                return super().chat_json(messages, schema, temperature, max_tokens)
            return {}

    moving = analysis() | {"avanza": True}
    client = Client([analysis()] + [moving] * 9 + [analysis()] * STUCK_ASK
                    + [analysis(), analysis(), analysis() | {"logra_pendiente": [1]}] + [analysis()] * 4)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"mecanicas": "no"})
    controller.create_world(conv.id)
    play(controller, conv.id, "Empieza")  # ya en la primera mini-misión
    story = controller.story(conv.id)
    step = story.load_state()["paso"]
    for _ in range(9):  # avanzando, aunque pasen muchos turnos, la misión sigue
        result = play(controller, conv.id, "Sigo con lo mío")
        assert not result["atasco"] and not result["cerrado"]
    assert story.load_state()["paso"] == step
    for k in range(STUCK_ASK):  # sin avanzar: a los STUCK_ASK, la pregunta
        result = play(controller, conv.id, "Doy vueltas")
    assert result["atasco"] and story.load_state()["atascado"] == STUCK_ASK
    assert controller.stuck_choice(conv.id, True)["mensaje"] == "Sigues con la misión."
    assert story.load_state()["atascado"] == STUCK_HELP and not controller.stuck(conv.id)
    story.save_state(story.load_state() | {"atascado": STUCK_ASK})
    assert controller.stuck_choice(conv.id, False)["dejar"]
    assert controller._pulse(story.load_setup(), story.load_state()) == "desenlace"
    result = play(controller, conv.id, "Lo dejo estar por ahora y sigo adelante.")
    state = story.load_state()
    assert state["paso"] == step + 1 and result["cerrado"].startswith("Queda pendiente: ")
    assert state["misiones_pendientes"] and "atascado" not in state
    play(controller, conv.id, "Sigo")
    assert any("Pendiente de antes" in m.content for m in client.received if m.role == "system")
    notes = [m["content"] for m in play(controller, conv.id, "Al final consigo lo de antes")["messages"]]
    assert any(n.startswith("Conseguido, aunque se había quedado pendiente: ") for n in notes)
    assert "misiones_pendientes" not in story.load_state()

