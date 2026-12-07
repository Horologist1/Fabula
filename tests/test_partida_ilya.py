"""Fallos vistos en la partida de Ilya (7 dic, DeepSeek, modo libre) y su arreglo."""
import pytest

from fabula.controllers.turn_prompt import GOAL_STALL, goal_line, goes_for_goal
from fabula.models import rumors


def test_ir_directo_al_objetivo_no_inventa_trabas_y_el_atasco_se_resuelve():
    goal = "Matricularse en la Cátedra de Cincelado, porque tu madre te envió"
    assert goes_for_goal("Me matriculo y pregunto cuándo es el examen", goal)
    assert not goes_for_goal("Me río y sigo a Iria", goal)
    assert "no inventes requisitos nuevos" in goal_line("Me matriculo", goal, 0, False)
    assert goal_line("Me río", goal, GOAL_STALL, False) == ""  # con misiones, el paso ya se fuerza solo
    assert "que se resuelva ya" in goal_line("Me río", goal, GOAL_STALL, True)  # en modo libre, no


def test_el_capitulo_espera_a_que_cambie_lo_que_persigues():
    base = {"turno": rumors.CHAPTER_TURNS, "capitulo_turno": 0}
    assert not rumors.chapter_due(base | {"objetivo_turnos": 3})
    assert rumors.chapter_due(base | {"objetivo_turnos": 0})
    assert rumors.chapter_due(base | {"turno": rumors.CHAPTER_TURNS + rumors.CHAPTER_WAIT, "objetivo_turnos": 9})


def test_los_rumores_del_capitulo_saben_el_genero_del_protagonista():
    sent = []

    class Fake:
        def chat_json(self, messages, schema, **kw):
            sent.append(messages[0].content)
            return {"repaso": "", "persigue": "", "rumores": []}

    rumors.chapter(Fake(), "memoria", 1, [], [], "Ilya", pronouns="ella")
    assert "Ilya, en femenino (ella)" in sent[0]


def test_el_pensamiento_no_repite_el_anterior():
    from fabula.models.analyst import analyze
    sent = []

    class Fake:
        def chat_json(self, messages, schema, **kw):
            sent.append(messages[0].content)
            return {"presentes": [], "pensamiento": {"tono": "=", "texto": ""}, "cronica": ""}

    analyze(Fake(), "Hola", "Iria sonríe.", "Iria", last_thought="Ilya no se arredra.")
    assert "Lo último que pensó fue «Ilya no se arredra.»" in sent[0]
    assert "lo pedido o intentado no es lo hecho" in sent[0]


@pytest.mark.revision
def test_la_revision_quita_lo_que_el_narrador_pone_en_tu_boca():
    from fabula.models import revise

    class Fake:
        def chat_json(self, messages, schema, **kw):
            return {"arreglos": [{"mal": "—Venimos a matricularla —anuncias. ", "bien": ""},
                                 {"mal": "El conserje", "bien": ""}]}  # vaciar otra cosa, no

    text = "—Venimos a matricularla —anuncias. El conserje te mira."
    assert revise.apply(text, revise.review(Fake(), text)) == "El conserje te mira."


def test_los_nombres_libres_llevan_su_genero_y_el_narrador_ve_de_los_dos():
    from fabula.models.world import _spare_names, free_names, spare_gender, spare_line
    spare = _spare_names(["Nela (ella)", "Bram (él)", "Tieva (mujer)", "Orsk", "Nela (ella)", "Lia (ella)",
                          "Isel (ella)", "Mara (ella)"], [{"nombre": "Orsk"}])
    assert spare[:3] == ["Nela (ella)", "Bram (él)", "Tieva (ella)"] and spare_gender("Bram (él)") == "él"
    assert free_names({"nombres_libres": spare}, ["Nela Brumosa"])[0] == "Bram (él)"
    line = spare_line(spare, 4)
    assert "Bram (él)" in line and line.count("(ella)") == 2  # mitad y mitad, aunque haya más de un género


def test_sugerir_nombres_pide_todos_del_genero_elegido():
    from fabula.models.world import suggest_names
    sent = []

    class Fake:
        def chat_json(self, messages, schema, *a, **kw):
            sent.append(messages[-1].content)
            return {"nombres": ["Lucía"]}

    suggest_names(Fake(), {"pronombres": "ella", "generos": []})
    assert "Todos de mujer" in sent[0]


@pytest.mark.revision
def test_el_editor_de_dialogos_sabe_lo_ya_contado():
    from fabula.models import revise
    sent = []

    class Fake:
        def chat_json(self, messages, schema, **kw):
            sent.append(messages[0].content)
            return {"arreglos": [{"mal": "con el aire que sube", "bien": "mientras los demás trabajan"}]}

    text = "—¿Vas a ir con ese cuaderno o vas a quedarte aquí, con el aire que sube?"
    fixes = revise.review(Fake(), text, "Cojo la badila", "ella", "Teo te tiende una badila.")
    assert revise.apply(text, fixes).endswith("mientras los demás trabajan?")
    assert "Teo te tiende una badila." in sent[0] and "acaba de llegar" in sent[0]
