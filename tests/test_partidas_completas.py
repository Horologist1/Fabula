"""Partidas completas (9 dic): el clímax pasaba por tiempo sin enfrentamiento, «Conseguido» salía al forzar el cierre,
los objetivos se repetían, el dilema no salía nunca y los diálogos llegaban con comillas inglesas."""
from fabula.controllers.turn_prompt import CLIMAX_FACE_AT, DILEMMA_AT
from fabula.models import offscreen, revise
from fabula.models.facts import is_deadline
from fabula.models.steps import goal_title, tidy_goal
from fabula.models.story import Story
from fabula.models.world import clean_world, parse
from tests.fakes import ARIA, WORLD_JSON, StoryClient, make


def world():
    w, _ = parse(WORLD_JSON)
    return w


def test_el_climax_se_enfrenta_y_se_decide(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    setup = ARIA | {"mundo": world() | {"objetivo_final": "Recuperar la campana de la torre"}, "duracion": "corta",
                    "mecanicas": "no"}
    climax = controller._kinds(setup).index("climax")
    base = {"paso": climax, "turno": 10, "inicio_paso": 10}
    pulses = [controller._pulse(setup, base | {"turnos_en_paso": n}) for n in range(controller._climax_last(setup, base) + 1)]
    assert pulses[CLIMAX_FACE_AT] == "enfrenta" and pulses[-1] == "decide"
    assert all(p == "climax" for p in pulses[CLIMAX_FACE_AT + 1:-1]) and not any(pulses[:CLIMAX_FACE_AT])
    last = base | {"turnos_en_paso": controller._climax_last(setup, base)}
    story = Story(tmp_path / "p")
    story.save_setup(setup)
    text = controller._scene_message(story, last, "Me lanzo a por la campana", "decide").content
    assert "ESTE TURNO" in text and "Recuperar la campana de la torre" in text and "ya decidido" in text


def test_el_dilema_sale_una_vez_por_mision(tmp_path):
    controller, _ = make(tmp_path, StoryClient([]))
    setup = ARIA | {"mundo": world(), "duracion": "media"}
    mission = controller._kinds(setup).index("mision")
    controller.rng.random = lambda: 0.99
    state = {"paso": mission, "turno": 4, "inicio_paso": 4 - DILEMMA_AT, "turnos_en_paso": DILEMMA_AT, "pulso": ["", 0]}
    assert controller._pulse(setup, state) == "dilema"
    story = Story(tmp_path / "p")
    story.save_setup(setup)
    text = controller._scene_message(story, state, "Sigo", "dilema").content
    assert "{dilema}" not in text and "decisión dura" in text
    assert controller._pulse(setup, state | {"dilema_paso": [1, mission]}) != "dilema"


def test_dialogos_con_raya_y_erratas_fijas():
    assert revise.polish('"Tómalo," dice Adrián. "Es la ruta."') == "—Tómalo —dice Adrián—. Es la ruta."
    assert revise.polish('"¿Vienes?" pregunta Ana.') == "—¿Vienes? —pregunta Ana."
    assert revise.polish('Grita "¡fuera!" y se va.') == "Grita «¡fuera!» y se va."
    assert revise.polish("Vas a el muelle, junto a El Crisol,, con diesel.") == "Vas al muelle, junto a El Crisol, con diésel."
    assert revise.polish_fixes("Todo bien.\n—Hola —dice Ana.") == []


def test_objetivos_plazos_y_mundo_limpios():
    assert tidy_goal("Buscar el diagrama en el Archivo,.") == "Buscar el diagrama en el Archivo"
    assert tidy_goal("Hablar con Elvira, porque necesario para entrar") == "Hablar con Elvira, porque es necesario para entrar"
    assert tidy_goal("Robar la llave, porque proteger a la niña") == "Robar la llave, para proteger a la niña"
    assert tidy_goal("Ver a don álvaro, porque elvira lo sabe", ["Elvira Ruiz", "Don Álvaro"]) == \
        "Ver a Don Álvaro, porque Elvira lo sabe"
    assert goal_title("Obtener la aprobación de la Reina para entrar") == "La aprobación de la Reina"
    assert is_deadline("antes del cambio de guardia") and is_deadline("en dos días")
    assert not is_deadline("En cuestión de segundos") and not is_deadline("Determinar el tiempo antes del fallo")
    clean = clean_world({"objetivo_final": "Que la Reina de Copas ceda", "mision": "Que el refugio [Ceniza] aguante",
                         "tirada": ["Reina de Copas"]}, [], {})
    assert "Copas" not in clean["objetivo_final"] and clean["mision"] == "Que el refugio Ceniza aguante"
    assert clean["tirada"] == ["Reina de Copas"]


def test_con_todos_en_escena_el_de_la_trama_mueve_a_escondidas():
    assert offscreen.pick_mover(["Ana", "Brenn"], ["Ana", "Brenn"], [], "Brenn") == "Brenn"
    assert offscreen.pick_mover(["Ana", "Brenn"], ["Ana", "Brenn"], [], "") == ""
    import random
    from fabula.models.tarot import new_decks
    rng = random.Random(1)
    entry = offscreen.move("Brenn", 2, new_decks(rng), rng, hidden=True)
    assert "a espaldas" in offscreen.narrator_line(entry) and "a tus espaldas" in offscreen.reveal_line(entry)
