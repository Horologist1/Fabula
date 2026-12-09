"""Pensamientos de los personajes (models/thoughts.py): quién piensa y qué se le pide al analista."""
import random

import pytest

from fabula.models import thoughts
from fabula.models.characters import HIDES, VOICE, Character


def _c(name, **sections):
    return Character(name, "", {"Pensamientos": "", "Recuerdos": "", "Quiere": ""} | sections)


@pytest.mark.parametrize("player, scene, who", [
    ("Le pregunto a Iria qué ha visto.", "Iria duda. Bruno mira.", "Iria"),  # piensa a quien hablas, aunque pensara hace poco
    ("Miro alrededor.", "Iria y Bruno callan.", "Bruno"),  # sin que le hables, desempata el tiempo sin pensar
])
def test_quien_piensa(player, scene, who):
    iria, bruno = _c("Iria"), _c("Bruno")
    state = {"pensado": {"Iria": 9, "Bruno": 2}}
    assert thoughts.choose([iria, bruno], player, scene, state, 10).name == who


def test_la_instruccion_lleva_su_voz_lo_ultimo_que_penso_y_el_porque_del_cambio():
    c = _c("Iria", **{VOICE: "frases cortas, seca"})
    c.add_thought("+", "Me cae bien.")
    a = thoughts.ask(c, {}, 5, 1, roleplay=False, rng=random.Random(1))
    text = thoughts.rule(a, "Ilya o «él»")
    assert "frases cortas, seca" in text and "«Me cae bien.»" in text and "que se entienda por qué" in text


def test_uno_de_cada_tres_no_va_sobre_el_jugador():
    c = _c("Iria")
    asks = [thoughts.ask(c, {"pensamientos": n}, 5, 1, False, random.Random(0)) for n in range(6)]
    assert [a.about_other for a in asks] == [False, False, True, False, False, True]
    assert "NO sobre el jugador" in thoughts.rule(asks[2], "tú")


def test_en_charla_puede_callar_pero_no_mas_de_dos_turnos_seguidos():
    c = _c("Iria")
    assert thoughts.ask(c, {"ultimo_pensamiento": 9}, 10, 1, True).may_skip
    assert not thoughts.ask(c, {"ultimo_pensamiento": 6}, 10, 1, True).may_skip
    assert not thoughts.ask(c, {"ultimo_pensamiento": 9}, 10, 1, False).may_skip


def test_deja_asomar_lo_que_oculta_solo_tras_varias_escenas_y_no_seguido():
    c = _c("Iria", **{HIDES: "trabaja para el gremio"})

    class Always:
        def random(self):
            return 0.0

    assert not thoughts.ask(c, {}, 10, 1, False, Always()).hides  # aún no la conoces
    a = thoughts.ask(c, {}, 10, 3, False, Always())
    assert a.hides and "trabaja para el gremio" in thoughts.rule(a, "tú")
    state = {}
    thoughts.done(state, a, 10)
    assert not thoughts.ask(c, state, 12, 4, False, Always()).hides  # hace poco que dejó asomar algo
    assert state["pensado"]["Iria"] == 10 and state["ultimo_pensamiento"] == 10


def test_el_pensamiento_se_lee_entero_aunque_se_alargue():
    """Miguel, 9 dic: «no se llegan a leer todos los pensamientos». Se cortaban a 25 palabras con «…»."""
    from fabula.models import analyst
    largo = ("No sé por qué ha vuelto a mirarme así, como si supiera lo que guardo en el cajón de la cocina "
             "desde que murió mi hermano, y eso me asusta más que cualquier lobo del bosque.")
    assert len(largo.split()) > 25
    got = analyst.parse({"pensamiento": {"tono": "-", "texto": largo}}, "Mira").thought
    assert got == ("-", largo)
    enorme = " ".join(["Tengo miedo de lo que dirá mañana."] * 12)
    text = analyst.parse({"pensamiento": {"tono": "=", "texto": enorme}}, "Mira").thought[1]
    assert text.endswith(".") and "…" not in text and len(text.split()) <= analyst.THOUGHT_WORDS
