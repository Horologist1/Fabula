"""Cada personaje habla a su manera (Miguel, 7 dic: «¿podemos mejorar la manera de hablar de los PJ?»).

Tres piezas: los rostros nacen con «Habla» y una frase suya; los secundarios toman la voz de su figura del tarot y la
primera frase que dijeron; y la voz del narrador es para la narración, no para los diálogos."""
import random

import pytest

from fabula.models import cast
from fabula.models.characters import PROFILE, SAMPLE, VOICE, Character
from fabula.models.narrator_prompt import DIALOGUE_VOICES, voice_block
from tests.test_chat import ARIA, WorldClient, analysis, make, play


def test_la_ficha_en_escena_dice_como_habla_y_fuera_de_escena_no():
    c = Character("Nela", "cazadora de ecos", {VOICE: "seca, frases cortas", SAMPLE: "«No me sigas.»"})
    card = c.card("")
    assert "Habla: seca, frases cortas" in card and "«No me sigas.»" in card and "««" not in card
    assert "Habla" not in c.line()  # fuera de escena no gasta


def test_un_secundario_sin_voz_la_toma_de_su_figura():
    old = Character("Lio", "aprendiz", {PROFILE: "Sota de Espadas, invertida"})
    assert old.voice() == cast.voice("Sota de Espadas") and "Habla:" in old.card("")
    assert len({cast.voice(c) for c in cast.CARDS}) == 16  # las 16 figuras hablan distinto


def test_la_voz_del_narrador_no_es_la_de_los_dialogos():
    for style in ("noir", "clásico", "bardo"):
        assert DIALOGUE_VOICES in voice_block(style, "equilibrada", "neutro", "", random.Random(1))


def test_los_rostros_nacen_con_su_voz_y_el_mundo_la_pide(tmp_path):
    client = WorldClient([analysis()])
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    assert "habla (cómo habla" in client.world_prompt and "sin refranes" in client.world_prompt
    assert {"habla", "frase"} <= set(client.world_schema["properties"]["rostro_cambia"]["required"])
    bram = next(c for c in controller.story(conv.id).characters.all() if c.name == "Bram")
    assert bram.sections[VOICE].startswith("llano y pausado") and "campana" in bram.sections[SAMPLE]


def test_un_secundario_nuevo_guarda_su_voz_y_lo_primero_que_dijo(tmp_path):
    seen = {"nombre": "Ilse", "quien": "barquera", "quiere": "", "aspecto": "", "pronombres": "ella"}
    client = WorldClient([analysis(presentes=[seen | {"frase": "¡Sube, que se va la marea!"}]),
                          analysis(presentes=[seen | {"frase": "Otra cosa."}])] + [analysis()] * 3)
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    controller.start_story(conv.id, ARIA)
    controller.create_world(conv.id)
    for i in range(2):
        play(controller, conv.id, f"Hago algo {i}")
    ilse = next(c for c in controller.story(conv.id).characters.all() if c.name == "Ilse")
    assert ilse.sections[VOICE] == cast.voice(ilse.sections[PROFILE])
    assert ilse.sections[SAMPLE] == "¡Sube, que se va la marea!"


@pytest.mark.revision
def test_el_corrector_sabe_a_que_contesta_el_turno_y_el_genero_del_protagonista():
    """Partida de Ilya (7 dic): «No eres el único» a una protagonista, y réplicas ingeniosas que no decían nada."""
    from fabula.models import revise
    sent = []

    class Fake:
        def chat_json(self, messages, schema, **kw):
            sent.append(messages[0].content)
            return {"arreglos": [{"mal": "No eres el único", "bien": "No eres la única"}]}

    text = "—No eres el único, ¿eh? Aquí las apuestas se cruzan antes que las palabras."
    fixes = revise.review(Fake(), text, "Le digo que no es la única que espera", "ella")
    assert revise.apply(text, fixes).startswith("—No eres la única")
    assert "no es la única que espera" in sent[0] and "femenino (ella)" in sent[0]
    assert "suenan ingeniosas pero no dicen nada" in sent[0]
    assert "{context}" not in revise.PROMPT.format(language="", context="")
