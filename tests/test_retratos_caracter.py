"""Retratos según el carácter y aspectos variados (Miguel, 8 dic: «las imágenes deberían estar basadas en
descripciones y personalidad; deberíamos variar más las descripciones»)."""
import random

from fabula.models import portraits, world
from fabula.models.characters import LOOKS, PRONOUNS, SEEMS, Character


def test_cada_rostro_empieza_por_algo_distinto():
    rule = world.looks_rule(rng=random.Random(3))
    starts = [s for s in world.LOOK_OPENINGS if s in rule]
    assert len(starts) == 3 and all(k in rule for k in ("rostro_aprovecha", "rostro_acecho", "rostro_cambia"))
    assert "se le note el carácter" in rule and "lleva X sobre Y" in rule
    assert rule.startswith("aspecto (edad aproximada")


def test_el_retrato_sigue_su_caracter_y_lo_que_aparenta():
    borne = Character("Borne", "extremadamente metódico, suspira al pensar en el tiempo",
                      {LOOKS: "hombre delgado, pelo castaño pulcro, chaleco de cuero sobre camisa blanca",
                       SEEMS: "un artesano respetable", PRONOUNS: "él"})
    for seed in range(40):
        text = portraits.prompt(borne, {"ambientacion": ["Fantasía"]}, seed)
        assert "extremadamente metódico" in text and "what they show to others: un artesano respetable" in text
        assert "for instance" not in text and not any(e in text for e in portraits.EXPRESSIONS)
        assert not any(p in text for p in portraits.POSES[4:])  # la postura la pone su carácter
        # el carácter, antes que lo sorteado
        assert text.index("extremadamente metódico") < text.index("Facial features") if "Facial features" in text else True


def test_sin_caracter_la_expresion_se_sortea():
    nadie = Character("Nadie", "", {LOOKS: "mujer joven, trenza negra, capa verde", PRONOUNS: "ella"})
    assert any(e in portraits.prompt(nadie, {}, 7) for e in portraits.EXPRESSIONS)


def test_tu_retrato_con_tu_caracter_y_tu_carta():
    from fabula.controllers.painting import Painting
    from fabula.models import persona
    card = persona.draw(random.Random(1))
    me = Painting._protagonist({"nombre": "Aria", "quien": "tímida y curiosa", "aspecto": "pelo corto",
                                          "personalidad": card, "pronombres": "ella"})
    assert "tímida y curiosa" in me.description and persona.meaning(persona.clean(card)) in me.description


def test_tinta_y_grabado_sin_color():
    nela = Character("Nela", "cazadora", {LOOKS: "mujer joven, trenza negra"})
    setup = {"ambientacion": ["Histórica"], "generos": ["Terror"], "estilo_retratos": "tinta y grabado"}
    text = portraits.prompt(nela, setup, 5)
    assert "ink engraving" in text and not any(m in text for m in portraits.MOODS.values())
    short = portraits.short_prompt(nela, setup, 5)
    assert "ink engraving" in short and not any(t in short for t in portraits.TINTS_EN.values()) and "tones" not in short
    assert "dominant color" not in text


def test_libro_infantil_sin_aire_de_3d():
    """«Que no tenga NADA de Pixar» (10 dic): técnica de libro ilustrado a mano, sin «animated film», sin fondo
    desenfocado ni brillos, y lo que no se quiere escrito al final (con CFG 1 no hay negativos)."""
    from fabula.models import portraits
    from fabula.models.characters import LOOKS, PRONOUNS, Character
    c = Character(name="Nara", description="Curiosa y terca", sections={LOOKS: "Mujer joven, trenza", PRONOUNS: "ella"})
    setup = {"estilo_retratos": "libro infantil", "ambientacion": ["Cuento de hadas"], "nombre": "Nara"}
    text = portraits.prompt(c, setup, 3)
    assert "animated" not in text and "softly blurred" not in text and "glow" not in text
    assert "paper" in text and text.endswith(portraits.FINISH["libro infantil"])
    assert "3D" in portraits.art_style_en(setup) and "smooth" not in portraits.art_style_en(setup)
    otro = portraits.prompt(c, setup | {"estilo_retratos": "óleo"}, 3)
    assert "softly blurred" in otro and "Not a 3D render" not in otro
