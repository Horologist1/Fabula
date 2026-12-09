"""Los elementos de la historia: cuáles salen, en qué paso entran, su carta y lo que ven el narrador y el panel."""
import random

from fabula.models import elements
from tests.fakes import ARIA, StoryClient, make
from tests.test_nueve_preguntas import world


def test_con_la_tirada_salen_los_marcados_y_sin_ella_ninguno():
    from fabula.models import omens
    rng = random.Random(1)
    marked = {"duracion": "larga", "elementos": ["rival", "Un mentor", "rival", "no existe"]}
    assert elements.choose(marked, rng) == []  # sin tirada todavía
    assert elements.choose(marked | omens.draw_story(marked, rng), rng) == ["rival", "mentor"]




def test_el_narrador_recibe_el_elemento_de_su_paso_y_recuerda_los_anteriores():
    dealt = [{"clave": "mentor", "paso": 1, "carta": "El Sol", "invertida": False},
             {"clave": "traicion", "paso": 3, "carta": "La Luna", "invertida": True}]
    now = " ".join(elements.narrator_lines(dealt, 1))
    assert "un mentor" in now and "El Sol" not in now and "sincera" in now and "traición" not in now  # sin el significado de la carta: tiñe solo la del paso
    later = " ".join(elements.narrator_lines(dealt, 3))
    assert "La Luna" not in later and "el peor momento" in later and "historia aparte" in later
    # en el panel, el que trae una carta no se sabe hasta que llega; el que marcó el jugador, el nombre sin la carta
    assert elements.panel(dealt, 1, False)[1] == {"titulo": "Elemento sorpresa", "carta": ""}
    marked = [dealt[0], dealt[1] | {"elegido": True}]
    assert elements.panel(marked, 1, False)[1] == {"titulo": "Una traición", "carta": ""}
    assert elements.panel(dealt, 1, False)[0]["carta"].startswith("El Sol")


def test_el_paso_con_elemento_llega_al_narrador(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    state = {"paso": 1, "elementos": [{"clave": "cuenta_atras", "paso": 1, "carta": "El Carro", "invertida": True}]}
    line = controller._step_line(setup, state)
    assert "una cuenta atrás" in line and "El Carro" not in line and "se acorta de golpe" in line


def test_al_crear_el_mundo_se_reparten_los_elementos_y_se_guardan(tmp_path):
    from tests.fakes import FreePlotClient, analysis
    client = FreePlotClient([analysis()])
    controller, _ = make(tmp_path, client)
    client.controller = controller
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"duracion": "media", "elementos": ["mentor", "dilema"]})
    assert controller.story(conv.id).load_setup()["elementos"] == ["mentor", "dilema"]  # se guarda en historia.md
    controller.create_world(conv.id)
    dealt = controller.story(conv.id).load_state()["elementos"]
    assert [e["clave"] for e in dealt] == ["mentor", "dilema"] and all(e["paso"] > 0 for e in dealt)
    panel = controller.sheets(conv.id)["elementos"]
    assert [p["titulo"] for p in panel] == ["Un mentor", "Un dilema"] and panel[0]["carta"] == ""  # aún boca abajo


def test_la_pagina_recibe_la_lista_de_elementos_del_servidor():
    # web.index() cambia este hueco por elements.NAMES: la lista solo se escribe en elements.py
    from pathlib import Path
    html = (Path(__file__).parent.parent / "src/fabula/views/static/index.html").read_text(encoding="utf-8")
    assert html.count("{/*elementos*/}") == 1


def test_la_pagina_carga_sus_estilos_y_su_codigo_aparte():
    # index.html solo tiene el esqueleto; estilos en fabula.css y código en fabula.js, con fecha para no usar uno viejo
    from fabula.views.web import index
    html = index().body.decode("utf-8")
    assert "/static/fabula.css?v=" in html and "/static/fabula.js?v=" in html
    assert "const ELEMENTS = {" in html and "{/*elementos*/}" not in html


def test_el_elemento_propio_ocupa_un_hueco_y_llega_con_su_texto():
    """Miguel (7 dic): un hueco para escribir libremente un elemento que salga sí o sí."""
    from fabula.models import omens
    setup = {"duracion": "media", "elementos": ["rival", "mentor"], "elemento_propio": "  un dragón   que me debe un favor "}
    assert elements.own(setup) == "un dragón que me debe un favor"
    assert elements.marked(setup) == [elements.OWN, "rival"]  # el tuyo, el primero; el tope sigue siendo 2
    assert elements.marked({"duracion": "corta", "elementos": [elements.OWN]}) == []  # sin texto, no cuenta
    assert elements.OWN not in elements.NAMES and elements.OWN not in elements.TWISTS  # ni casilla ni giro
    setup |= omens.draw_story(setup, random.Random(2))
    cards = omens.spread(setup)
    dealt = elements.from_spread(cards, elements.marked(setup), "media", elements.own(setup))
    mine = next(e for e in dealt if e["clave"] == elements.OWN)
    assert mine["elegido"] and mine["texto"] == "un dragón que me debe un favor"
    placed = elements.deal_spread(dealt, ["prologo", "mision", "mision", "suceso", "mision", "climax", "despues"])
    step = next(e for e in placed if e["clave"] == elements.OWN)
    assert elements.name(step) == "un dragón que me debe un favor"
    assert "un dragón que me debe un favor" in elements.reveal_line(step)
    assert any("un dragón que me debe un favor" in line for line in elements.narrator_lines(placed, step["paso"]))
    assert elements.panel(placed, 0, False)[[e["clave"] for e in placed].index(elements.OWN)]["titulo"] \
        == "un dragón que me debe un favor"
