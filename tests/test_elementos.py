"""Los elementos de la historia: cuáles salen, en qué paso entran, su carta y lo que ven el narrador y el panel."""
import random

from fabula.models import elements
from fabula.models.tarot import new_decks
from fabula.models.steps import adventure_kinds
from tests.test_chat import ARIA, StoryClient, make
from tests.test_nueve_preguntas import world


def test_sorpresa_sortea_unos_pocos_y_elegir_respeta_lo_marcado():
    rng = random.Random(1)
    assert len(elements.choose({"elementos_modo": "sorpresa", "duracion": "corta"}, rng)) == 2
    assert len(set(elements.choose({"elementos_modo": "sorpresa", "duracion": "larga"}, rng))) == 3
    marked = {"elementos_modo": "elegir", "elementos": ["rival", "Un mentor", "rival", "no existe"]}
    assert elements.choose(marked, rng) == ["rival", "mentor"]
    assert elements.choose({"elementos_modo": "elegir", "elementos": []}, rng) == []
    assert elements.choose({}, rng) == []  # partidas de antes: sin elementos


def test_cada_elemento_va_a_un_paso_de_la_aventura_con_su_carta():
    kinds = adventure_kinds(world(), "media")
    rng = random.Random(3)
    dealt = elements.deal(list(elements.ELEMENTS), kinds, new_decks(rng), rng)
    assert len(dealt) == len(elements.ELEMENTS)
    assert all(kinds[e["paso"]] in elements.SLOT_KINDS for e in dealt)  # nunca en el prólogo, el clímax ni después
    assert len({e["carta"] for e in dealt}) == len(dealt)  # cada uno con su carta
    few = elements.deal(["mentor", "traicion"], kinds, new_decks(rng), rng)
    assert few[0]["clave"] == "mentor" and few[0]["paso"] < few[1]["paso"]  # el mentor pronto, la traición tarde
    assert elements.deal(["mentor"], ["prologo", "climax", "despues"], new_decks(rng), rng) == []


def test_el_narrador_recibe_el_elemento_de_su_paso_y_recuerda_los_anteriores():
    dealt = [{"clave": "mentor", "paso": 1, "carta": "El Sol", "invertida": False},
             {"clave": "traicion", "paso": 3, "carta": "La Luna", "invertida": True}]
    now = " ".join(elements.narrator_lines(dealt, 1))
    assert "un mentor" in now and "El Sol" not in now and "sincera" in now and "traición" not in now  # sin el significado de la carta: tiñe solo la del paso
    later = " ".join(elements.narrator_lines(dealt, 3))
    assert "La Luna" not in later and "el peor momento" in later and "historia aparte" in later
    # en el panel, con «sorpresa» no se sabe qué hay hasta que llega; con «elegir», se ve el nombre pero no la carta
    assert elements.panel(dealt, 1, "sorpresa", False)[1] == {"titulo": "Elemento sorpresa", "carta": ""}
    assert elements.panel(dealt, 1, "elegir", False)[1] == {"titulo": "Una traición", "carta": ""}
    assert elements.panel(dealt, 1, "sorpresa", False)[0]["carta"].startswith("El Sol")


def test_el_paso_con_elemento_llega_al_narrador(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    setup = ARIA | {"mundo": world(), "duracion": "corta"}
    state = {"paso": 1, "elementos": [{"clave": "cuenta_atras", "paso": 1, "carta": "El Carro", "invertida": True}]}
    line = controller._step_line(setup, state)
    assert "una cuenta atrás" in line and "El Carro" not in line and "se acorta de golpe" in line


def test_al_crear_el_mundo_se_reparten_los_elementos_y_se_guardan(tmp_path):
    from tests.test_chat import FreePlotClient, analysis
    client = FreePlotClient([analysis()])
    controller, _ = make(tmp_path, client)
    client.controller = controller
    conv = controller.create()
    controller.start_story(conv.id, ARIA | {"duracion": "media", "elementos_modo": "elegir",
                                            "elementos": ["mentor", "dilema"]})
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
    assert elements.panel(placed, 0, "tirada", False)[[e["clave"] for e in placed].index(elements.OWN)]["titulo"] \
        == "un dragón que me debe un favor"
