"""Vigila que las instrucciones a la IA no vuelvan a contradecirse ni a repetirse (auditoría del 5 dic 2026).

Cuando algo sale mal en la narración, la tentación es añadir «no hagas X» al prompt. Si X sale de una plantilla,
la orden y la contraorden conviven y el modelo elige al azar. Estos tests fallan si eso vuelve a pasar:
arregla la plantilla, no añadas un parche."""
import json

from fabula.models import plots
from fabula.models.narrator_prompt import CLASSIC_SHAPES, NARRATOR_PROMPT, PROSE_LEVELS, STYLE_EXAMPLES, STYLE_SHAPES
from tests.fakes import ARIA, StoryClient, analysis, make, play

# recursos que NARRATOR_PROMPT pide no usar como complicación fácil
CLICHES = ("ruido", "interrump", "irrump", "llama a la puerta", "sonido")


def test_las_plantillas_de_trama_no_piden_lo_que_el_narrador_tiene_prohibido():
    assert "un ruido" in NARRATOR_PROMPT  # la regla existe…
    text = json.dumps(plots.PLOTS, ensure_ascii=False).lower()
    assert not [c for c in CLICHES if c in text]  # …y ninguna plantilla la contradice


def test_las_bolsas_de_ideas_tampoco():
    from fabula.models import ideas
    text = json.dumps({k: v for k, v in vars(ideas).items() if k.isupper()}, ensure_ascii=False).lower()
    assert not [c for c in CLICHES if c in text]


def test_los_ganchos_de_cierre_van_en_un_solo_sitio(tmp_path):
    from tests.fakes import WorldClient
    client = WorldClient([analysis()] * 3)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    play(controller, conv.id, "Empieza")
    play(controller, conv.id, "Sigo")
    sent = [m.content for m in client.received if m.role == "system"]
    # en la voz, lo último (salvo en un respiro o un turno de rol)…
    assert not [m for m in sent[:-1] if "cerrar el turno" in m]  # …y en ningún otro sitio


def test_las_formas_del_turno_no_piden_olores():
    shapes = CLASSIC_SHAPES + [s for group in STYLE_SHAPES.values() for s in group]
    assert not [s for s in shapes if "olor" in s]  # el prompt pide detalles de lo que se ve o se oye


def test_la_prosa_no_decide_el_largo_de_las_frases():
    assert not [k for k, v in PROSE_LEVELS.items() if "frase" in v]  # eso lo marca el estilo (noir: cortas)


def test_la_voz_va_una_sola_vez_por_turno(tmp_path):
    client = StoryClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"narrador": "noir", "intensidad": "intensa"})
    play(controller, conv.id, "Empieza la historia")
    sent = "\n".join(m.content for m in client.received)
    assert sent.count(STYLE_EXAMPLES["noir"]) == 1
    # la prosa va con el narrador (Miguel, 9 dic): el noir, directa
    assert sent.count(PROSE_LEVELS["directa"]) == 1 and PROSE_LEVELS["elaborada"] not in sent
    assert sent.count("no suavices la oscuridad") == 1


class LongTurnsClient(StoryClient):
    """Narraciones largas (unas 200 palabras): con poco contexto no caben enteras todas."""
    def __init__(self):
        super().__init__([])
        self.summarized = []

    def stream_chat(self, messages):
        self.received = messages
        yield "Palabra " * 160

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        if "Resume estos turnos" in messages[0].content:
            self.summarized.append(messages[1].content)
            return {"resumen": "Pasaron cosas."}
        return analysis()


def test_ningun_turno_se_queda_sin_llegar_ni_entero_ni_resumido(tmp_path):
    from fabula.controllers.chat import ChatController
    from fabula.models.conversation_store import ConversationStore
    client = LongTurnsClient()
    controller = ChatController(client, ConversationStore(tmp_path / "t.db", "eres un narrador"),
                                max_context_tokens=2400, stories_dir=tmp_path / "p")
    conv = controller.create()
    for i in range(1, 9):
        play(controller, conv.id, f"acción {i}")
        controller.wait_summary()  # el resumen va en segundo plano, tras el análisis
        sent = "\n".join(m.content for m in client.received)
        for j in range(1, i):  # cada turno anterior llega entero o ya está resumido
            assert f"acción {j}" in sent or any(f"acción {j}" in s for s in client.summarized), (i, j)
    assert client.summarized  # con 10 turnos de margen fijo, aquí aún no se habría resumido nada


# Lo fijo de cada turno (prompt, mundo, escena, voz) con el mundo de prueba de los tests. Uno real es más grande, y
# lo que ocupa esto se le quita a los turnos anteriores que el narrador recibe enteros. Si este test falla, no subas
# el límite sin más: mira qué se ha añadido y si ya se dice en otro sitio.
# Lo fijo de cada turno (todo lo que no son los turnos anteriores). Historia: unos 8.900 el 5 dic 2026, tras la
# auditoría; 9.300-9.520 el 6 dic; hasta 9.950 el 7 dic (y el tope, subido tres veces). Limpieza del 7 dic: fuera las
# órdenes repetidas o contradichas, 9.490-9.680 con 60 semillas. Se prueba con semillas fijas: antes el azar de la voz
# hacía que fallara de vez en cuando sin cambiar nada. Si lo superas, mira qué sobra antes de subirlo.
# Limpieza de la tarde del 7 dic (prompt del narrador en frases cortas, idioma, edad, fantasía, clave de la misión):
# de 9.409 a 9.126 con estas semillas; el tope baja de 9.750 a 9.500.
# Voz de cada personaje (7 dic): el que está en escena trae su «Habla» y una frase suya: 9.432.
# Prosa unida al narrador (9 dic): se mide con el bardo (prosa elaborada), el más largo ahora.
# Ortografía (9 dic, hilo de misiones y clímax): diálogos con raya y dos americanismos más, ~95 caracteres: 9.588.
# Sin partidas de antes (9 dic): el personaje de prueba hace la tirada de la historia, como todas las partidas; con
# eso cambia el azar de cada semilla (otros papeles, plazos y voces), no lo que se envía: 9.883.
# Sin costumbrismo (10 dic, partida de Aline: «todo demasiado de pueblo»), salvo el acogedor, ~150: 10.040.
FIXED_CHARS_MAX = 10050
SEEDS = range(6)


def test_lo_fijo_de_cada_turno_no_crece_sin_darnos_cuenta(tmp_path):
    import random
    from fabula.controllers.chat import ChatController
    from fabula.models.conversation_store import ConversationStore
    from tests.fakes import WorldClient
    biggest = 0
    for seed in SEEDS:
        client = WorldClient([analysis(presentes=[{"nombre": "Bram", "quien": "", "quiere": ""}])
                              | {"lugar": "El Muelle Mudo", "tema": "buscar el badajo"}] * 20)
        controller = ChatController(client, ConversationStore(tmp_path / f"t{seed}.db", NARRATOR_PROMPT),
                                    max_context_tokens=8192, stories_dir=tmp_path / f"p{seed}")
        controller.rng = random.Random(seed)
        conv = controller.create()
        controller.start_story(conv.id, ARIA | {"narrador": "bardo", "duracion": "larga"})
        controller.create_world(conv.id)
        for i in range(10):
            play(controller, conv.id, f"Hago algo {i}")
            biggest = max(biggest, sum(len(m.content) for m in client.received if m.role == "system"))
    assert biggest <= FIXED_CHARS_MAX, biggest


def test_las_bolsas_no_piden_refranes_ni_profecias():
    """El narrador prohíbe refranes y el mundo, profecías (salvo con su elemento): las ideas sorteadas no pueden
    pedirlos (limpieza del 7 dic: «se inventa refranes» y «una profecía que todos interpretan distinto»)."""
    from fabula.models import ideas
    text = json.dumps({k: v for k, v in vars(ideas).items() if k.isupper()}, ensure_ascii=False).lower()
    assert "refran" not in text and "profec" not in text
