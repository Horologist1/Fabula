"""Objetivos que el juego sepa reconocer (Miguel, 8 dic): un resultado que se comprueba con un sí o un no, no un
proceso que depende de que alguien acepte («Convencer a Haruki de cruzar» no se cumplía nunca)."""
from fabula.models import steps
from fabula.models.ideas import OBJECTIVE_VERBS
from fabula.models.world import RESULT_RULE, objectives, places_rule, process_goal


def test_un_proceso_no_es_un_objetivo():
    for goal in ("Convencer a Haruki de cruzar", "Pedirle a Haruki que cruce", "Investigar el golpeteo",
                 "Conseguir que Eleni te presente a dos patrones", "Hablar con Eleni", "Vigilar a Guiomar"):
        assert process_goal(goal), goal
    for goal in ("Cruzar el camino de las estelas", "Conseguir el sello del registro", "Averiguar quién compró las "
                 "parcelas", "Salir del valle", "Segar el trigo", "Hacerte con el mapa de Nia"):
        assert not process_goal(goal), goal
    assert not any(process_goal(v) for v in OBJECTIVE_VERBS)
    assert "convencer" not in objectives("recoger, convencer, seguir a alguien, rescatar")


def test_al_escribir_objetivos_se_pide_un_resultado():
    assert RESULT_RULE in steps.REFRESH_PROMPT.format(mission="", toward="", title="", planned="", story="", facts="",
                                                       done="", result=RESULT_RULE, language="", kinds="")
    assert RESULT_RULE in steps.PART_PROMPT
    assert RESULT_RULE in places_rule({}, 3, {})


def test_un_objetivo_de_proceso_no_sustituye_al_planeado():
    class Client:
        def chat_json(self, *args, **kwargs):
            return {"objetivo": "Convencer a Haruki de cruzar juntos", "porque": "solo juntos entraréis"}
    assert steps.refresh_goal(Client(), "m", "t", "p", "s")["objetivo"] == ""


def test_el_analista_mira_la_condicion_sin_el_porque():
    assert steps.condition("Cruzar el camino, porque solo así entras en Iwayama (en El Santuario)") \
        == "Cruzar el camino (en El Santuario)"
    assert steps.condition("Quemar el pliego, porque si Orme lo lee, la ronda te busca") == "Quemar el pliego"
