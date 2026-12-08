"""Coherencia: los hechos del mundo (lo que llevas, dónde está cada uno, quién murió), la brújula de cada rostro y el
juez que mira, antes de narrar, si lo que intenta el jugador cuadra con lo ocurrido (models/facts.py)."""
from fabula.models import facts, trial
from fabula.models.analyst import parse as parse_analysis
from fabula.models.characters import COMPASS, MEMORIES, ROLE, THOUGHTS, WANTS, Character
from fabula.models.world import parse as parse_world
from tests.test_chat import WORLD_JSON, StoryClient, analysis, make, play


def test_comprobaciones_de_los_hechos():
    f = facts.empty()
    facts.update(f, ["La llave de hierro", "un mapa del puerto"], [], ["Mira"], "La posada", [], [])
    assert f["llevas"] == ["La llave de hierro", "un mapa del puerto"] and f["paradero"] == {"Mira": "La posada"}
    facts.update(f, ["llave de hierro oxidada"], ["el mapa"], [], "La posada", [("Mira", "al puerto")], [])
    assert f["llevas"] == ["La llave de hierro"]  # la misma llave no se apunta dos veces; el mapa se ha ido
    assert f["paradero"]["Mira"] == "al puerto"
    facts.update(f, [], [], [], "El muelle", [("Brenn", "")], ["Orsk"])
    assert f["paradero"]["Brenn"] == "se fue de El muelle" and facts.is_dead(f, "Orsk")
    facts.update(f, [], [], ["Orsk"], "El muelle", [], [])  # un muerto «en escena» (su cuerpo, un recuerdo): sigue muerto
    assert facts.is_dead(f, "Orsk") and "Orsk" not in f["paradero"]
    assert facts.whereabouts(f, "Orsk") == " (murió: no vuelve)" and facts.whereabouts(f, "Mira") == " (ahora: al puerto)"
    assert facts.carried_line(f) == "Llevas: La llave de hierro."
    assert "Muertos: Orsk." in facts.summary(f, ["Bram"]) and "En escena: Bram." in facts.summary(f, ["Bram"])
    # el juez sin mecánicas solo se llama si merece la pena
    assert facts.worth_checking("Saco la llave", f, []) and facts.worth_checking("Le grito a Mira", f, ["Mira"])
    assert not facts.worth_checking("Miro alrededor y escucho", f, ["Mira"])
    # lo que colaba en la primera tanda de pruebas: armas que no llevas, recuerdos falsos y saltos de tiempo
    assert facts.worth_checking("Empuño la navaja de nácar", f, [])
    assert facts.worth_checking("«Como ya te dije, el trato está cerrado»", f, [])
    # saltar el tiempo es una jugada válida (8 dic): se cuenta el salto, no se corrige (turn_prompt.travel_line)
    assert not facts.worth_checking("Tres días después, ya en la capital, busco la imprenta", f, [])
    assert not facts.worth_checking("«¿Qué hora es?», pregunto mientras miro la calle", f, [])


def test_el_analista_devuelve_los_hechos_limpios():
    a = parse_analysis({"presentes": [], "pensamiento": {}, "cronica": "", "consigues": ["una daga", "", 3],
                        "pierdes": ["la llave de hierro"], "se_van": [{"nombre": "Mira", "a_donde": "al puerto."}, "x"],
                        "mueren": ["Orsk", "el guardia"]}, None)
    assert a.gained == ["una daga"] and a.lost == ["la llave de hierro"]
    assert a.left == [("Mira", "al puerto")] and a.dead == ["Orsk"]  # «el guardia» no es un nombre
    assert parse_analysis({"consigues": "una daga", "mueren": None}, None).gained == []  # forma rara: nada


def test_los_hechos_llegan_al_narrador_y_al_diario(tmp_path):
    client = StoryClient([
        analysis(presentes=[{"nombre": "Mira", "quien": "posadera"}]) | {
            "lugar": "La posada", "consigues": ["la llave de hierro"]},
        analysis() | {"lugar": "El muelle", "se_van": [{"nombre": "Mira", "a_donde": "al puerto"}], "mueren": ["Bram"]},
        {"no_cuadra": ""},  # el juez: «Hablo con Bram» nombra a alguien que no está en escena
    ])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    story = controller.story(conv.id)
    for name in ("Mira", "Bram"):
        story.characters.save(Character(name, "", {THOUGHTS: "", MEMORIES: "", WANTS: ""}))
    play(controller, conv.id, "Entro en la posada")
    result = play(controller, conv.id, "Bajo al muelle")
    assert {"role": "note", "content": "Ha muerto: **Bram**"} in result["messages"]
    "".join(controller.send(conv.id, "Hablo con Bram"))
    scene = next(m.content for m in client.received if "Llevas:" in m.content)
    assert "Llevas: la llave de hierro." in scene
    assert "- Mira (ahora: al puerto)" in scene
    assert "Han muerto (no vuelven; solo se les recuerda): Bram." in scene and "### Bram" not in scene
    assert "la llave de hierro" in client.analyst_calls[-2]  # el analista sabe lo que llevas para quitarlo al perderlo
    diary = controller.sheets(conv.id)["diario"]
    assert [r["texto"] for r in diary["llevas"]] == ["la llave de hierro"]
    assert [r["texto"] for r in diary["paradero"]] == ["Mira: al puerto", "Bram: murió"]
    diary = controller.diary_action(conv.id, "paradero", 1, "quitar")  # el analista se equivocó: Bram vive
    assert [r["texto"] for r in diary["paradero"]] == ["Mira: al puerto"]
    diary = controller.diary_action(conv.id, "llevas", -1, "añadir", "una capa de lana")
    assert [r["texto"] for r in diary["llevas"]] == ["la llave de hierro", "una capa de lana"]
    assert controller.diary_action(conv.id, "llevas", 0, "quitar")["llevas"][0]["texto"] == "una capa de lana"
    assert controller.diary_action(conv.id, "paradero", 0, "corregir", "x") is None


class JudgeClient(StoryClient):
    """El juez dice que no cuadra; el analista, como siempre."""

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "no_cuadra" in schema["properties"]:
            self.judged = messages
            return {"no_cuadra": "no lleva ninguna espada"}
        return super().chat_json(messages, schema, temperature, max_tokens)


def test_sin_mecanicas_el_juez_avisa_al_narrador_de_lo_que_no_cuadra(tmp_path):
    client = JudgeClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    play(controller, conv.id, "Entro en la posada")
    "".join(controller.send(conv.id, "Miro alrededor"))  # nada que comprobar: no se llama al juez
    assert not hasattr(client, "judged")
    "".join(controller.send(conv.id, "Saco mi mapa"))  # un arma lo ve ya sin IA
    assert "Saco mi mapa" in client.judged[1].content
    scene = next(m.content for m in client.received if "no cuadra" in m.content)
    assert "no lleva ninguna espada" in scene and "sin dárselo por bueno" in scene
    assert "no_cuadra" not in controller.story(conv.id).load_state()


def test_con_mecanicas_el_arbitro_hace_de_juez_en_la_misma_llamada():
    class Arbiter:
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            self.system, self.schema = messages[0].content, schema
            return {"riesgo": False, "aptitud": "vigor", "dificultad": "media", "motivo": "", "estorba": False,
                    "no_cuadra": "Orsk murió"}

    client = Arbiter()
    verdict = trial.judge(client, "Ataco a Orsk", facts_text="Muertos: Orsk.")
    assert verdict["no_cuadra"] == "Orsk murió" and "no_cuadra" in client.schema["required"]
    assert "Muertos: Orsk." in client.system and client.system.index("no_cuadra") < client.system.index("Devuelve")
    assert trial.judge(client, "Ataco a Orsk")["no_cuadra"] == ""  # sin hechos, el árbitro de siempre
    assert "no_cuadra" not in client.schema["properties"]


def test_cada_rostro_tiene_su_brujula_y_juzga_con_ella(tmp_path):
    data = WORLD_JSON | {"rostro_aprovecha": WORLD_JSON["rostro_aprovecha"]
                         | {"brujula": "aprueba la astucia; no soporta a los chivatos"}}
    world, faces = parse_world(data)
    orsk = next(f for f in faces if f["nombre"] == "Orsk")
    assert orsk["brujula"] == "aprueba la astucia; no soporta a los chivatos"
    c = Character("Orsk", "contrabandista", {ROLE: "aprovecha", COMPASS: orsk["brujula"]})
    assert "Brújula: aprueba la astucia; no soporta a los chivatos" in c.card("")

    client = StoryClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.story(conv.id).characters.save(c)
    play(controller, conv.id, "Le cuento al guardia lo que vi")
    assert "Brújulas: Orsk: aprueba la astucia; no soporta a los chivatos." in client.analyst_calls[-1]
    assert "el mismo acto puede agradar a uno y ofender a otro" in client.analyst_calls[-1]


def test_quien_solo_se_nombra_queda_como_mencionado(tmp_path):
    assert parse_analysis({"nombrados": [{"nombre": "Pablo", "dicho": "tu hermano, murió en el mar"}, "raro"]},
                          None).mentioned == [("Pablo", "tu hermano, murió en el mar")]
    client = StoryClient([
        analysis(presentes=[{"nombre": "Mira", "quien": "posadera"}]) | {
            "nombrados": [{"nombre": "Orsk", "dicho": "el capitán que manda en el puerto"},
                          {"nombre": "Mira", "dicho": "la posadera"}]},
        analysis(presentes=[{"nombre": "Orsk", "quien": "capitán"}]),
    ])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    play(controller, conv.id, "Pregunto a Mira quién manda aquí")
    sheets = controller.sheets(conv.id)
    assert sheets["mencionados"] == [{"nombre": "Orsk", "dicho": "el capitán que manda en el puerto"}]  # Mira está en escena
    play(controller, conv.id, "Voy a ver a Orsk")
    assert controller.sheets(conv.id)["mencionados"] == []  # ya tiene ficha: deja de ser «mencionado»
