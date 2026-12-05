"""Vigila que las instrucciones a la IA no vuelvan a contradecirse ni a repetirse (auditoría del 5 dic 2026).

Cuando algo sale mal en la narración, la tentación es añadir «no hagas X» al prompt. Si X sale de una plantilla,
la orden y la contraorden conviven y el modelo elige al azar. Estos tests fallan si eso vuelve a pasar:
arregla la plantilla, no añadas un parche."""
import json

from fabula.models import plots
from fabula.models.narrator_prompt import CLASSIC_SHAPES, NARRATOR_PROMPT, PROSE_LEVELS, STYLE_EXAMPLES, STYLE_SHAPES
from tests.test_chat import ARIA, StoryClient, analysis, make, play

# recursos que NARRATOR_PROMPT pide no usar como complicación fácil
CLICHES = ("ruido", "interrump", "irrump", "llama a la puerta", "sonido")


def test_las_plantillas_de_trama_no_piden_lo_que_el_narrador_tiene_prohibido():
    assert "un ruido" in NARRATOR_PROMPT  # la regla existe…
    text = json.dumps(plots.PLOTS, ensure_ascii=False).lower()
    assert not [c for c in CLICHES if c in text]  # …y ninguna plantilla la contradice


def test_las_formas_del_turno_no_piden_olores():
    shapes = CLASSIC_SHAPES + [s for group in STYLE_SHAPES.values() for s in group]
    assert not [s for s in shapes if "olor" in s]  # el prompt dice «los olores, muy de vez en cuando»


def test_la_prosa_no_decide_el_largo_de_las_frases():
    assert not [k for k, v in PROSE_LEVELS.items() if "frase" in v]  # eso lo marca el estilo (noir: cortas)


def test_la_voz_va_una_sola_vez_por_turno(tmp_path):
    client = StoryClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"narrador": "noir", "prosa": "elaborada", "intensidad": "intensa"})
    play(controller, conv.id, "Empieza la historia")
    sent = "\n".join(m.content for m in client.received)
    assert sent.count(STYLE_EXAMPLES["noir"]) == 1
    assert sent.count(PROSE_LEVELS["elaborada"]) == 1
    assert sent.count("no suavices la oscuridad") == 1
