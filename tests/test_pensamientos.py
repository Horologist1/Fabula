"""Pensamientos de los personajes (models/thoughts.py): quién piensa y qué se le pide al analista."""
import random

from fabula.models import thoughts
from fabula.models.characters import HIDES, VOICE, Character


def _c(name, **sections):
    return Character(name, "", {"Pensamientos": "", "Recuerdos": "", "Quiere": ""} | sections)


def test_piensa_a_quien_hablas_aunque_haya_pensado_hace_poco():
    iria, bruno = _c("Iria"), _c("Bruno")
    state = {"pensado": {"Iria": 9, "Bruno": 2}}
    assert thoughts.choose([iria, bruno], "Le pregunto a Iria qué ha visto.", "Iria duda. Bruno mira.", state, 10) is iria


def test_sin_que_le_hables_el_tiempo_sin_pensar_desempata():
    iria, bruno = _c("Iria"), _c("Bruno")
    state = {"pensado": {"Iria": 9, "Bruno": 2}}
    assert thoughts.choose([iria, bruno], "Miro alrededor.", "Iria y Bruno callan.", state, 10) is bruno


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
