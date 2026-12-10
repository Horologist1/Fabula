"""El lateral, en dos líneas (Miguel, 10 dic): tu personaje y el tipo de historia en palabras de jugador."""
from fabula.models.plots import kind_label


def test_la_ambientacion_acompana_a_la_trama_y_concuerda():
    assert kind_label({"generos": ["Supervivencia"], "ambientacion": ["Contemporánea urbana"]}) == "Supervivencia urbana"
    assert kind_label({"generos": ["Thriller"], "ambientacion": ["Fantasía"]}) == "Thriller de fantasía"
    assert kind_label({"generos": ["Misterio"], "ambientacion": ["Histórica"]}) == "Misterio histórico"
    assert kind_label({"generos": ["Secretos de familia"], "ambientacion": ["Histórica"]}) == "Secretos de familia históricos"


def test_segunda_trama_detras_y_lo_escrito_tal_cual():
    assert kind_label({"generos": ["Aventura", "Romance"], "ambientacion": ["Postapocalíptica"]}) \
        == "Aventura postapocalíptica, con romance"
    assert kind_label({"generos": ["Piratas"], "ambientacion": []}) == "Piratas"
    assert kind_label({"generos": [], "ambientacion": ["Fantasía"]}) == "Fantasía"
    assert kind_label({}) == ""
