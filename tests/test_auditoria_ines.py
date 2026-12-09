"""Arreglos de la auditoría de la versión de Inés (9 dic): elementos que no salen, rostros con artículo, la
orientación que matiza el hueco, órdenes que se contradicen, «a el», el tope del mundo, varias cosas contadas en un
turno y los nombres de los elementos."""
import re

from fabula.controllers.turn_prompt import MUST_TELL_TRIES
from fabula.models import analyst, cast, elements, omens, steps, world
from tests.test_chat import analysis, play
from tests.test_tirada_elementos import _world


def _missions(controller, setup):
    return [i for i, k in enumerate(controller._kinds(setup)) if k == "mision"]


def test_un_elemento_que_no_sale_se_deja_tras_los_intentos_y_no_bloquea_a_los_siguientes(tmp_path):
    _, controller, conv, story = _world(tmp_path)
    setup, state = story.load_setup(), story.load_state()
    m = _missions(controller, setup)
    # Maren (carta 1) no salió en la misión 1; en la 3 tampoco han salido ni Maren ni la ermita (carta 3)
    stuck = state | {"paso": m[2], "contado": [], "insistido": {}}
    assert controller._to_tell(stuck)[0] == "elemento:carta1"
    assert "Aún no ha salido Maren" in controller._step_line(setup, stuck)
    given_up = stuck | {"insistido": {"elemento:carta1": MUST_TELL_TRIES}}
    assert controller._to_tell(given_up)[0] == "elemento:carta3"  # pasa al siguiente
    assert "Aún no ha salido Maren" not in controller._step_line(setup, given_up)
    assert controller._force_tell(setup, given_up | {"turno": 9, "inicio_paso": 0})[0] == "elemento:carta3"
    # lo dejado sigue al final de la cola: si sale solo, se apunta igualmente
    assert controller._tell_queue(given_up)[-1][0] == "elemento:carta1"


def test_un_momento_que_no_sale_tampoco_tapa_al_elemento_de_su_mision(tmp_path):
    _, controller, conv, story = _world(tmp_path)
    setup, state = story.load_setup(), story.load_state()
    m = _missions(controller, setup)
    with_moment = state | {"paso": m[0], "contado": [], "momentos": {str(m[0]): "Se derrumba el puente"}}
    assert controller._to_tell(with_moment)[0] == f"momento:{m[0]}"
    dropped = with_moment | {"insistido": {f"momento:{m[0]}": MUST_TELL_TRIES}}
    assert controller._to_tell(dropped)[0] == "elemento:carta1"


def test_los_articulos_no_hacen_rostro_a_cualquier_elemento():
    faces = ["La Tejedora (hilandera)", "El Ciego", "Oslo Vane"]
    assert not elements.is_face("la llave de plata", faces)
    assert not elements.is_face("el puente roto", faces)
    assert elements.is_face("La Tejedora", faces)
    assert elements.is_face("el margrave Oslo", faces) and elements.is_face("Oslo", ["el margrave Oslo"])
    assert not elements.is_face("la torre de Oslo", faces, "lugar")  # un lugar no es una persona


def test_la_orientacion_matiza_el_hueco_en_vez_de_darle_la_vuelta():
    every = {name for slots in omens.SPREADS.values() for name, _ in slots}
    assert every <= set(omens.SLOT_SIDES)  # y los de antes de las tiradas anidadas, para las partidas empezadas
    rival = {"clave": elements.STORY, "nombre": "Orsk", "posicion": "El antagonista", "invertida": False}
    assert "a tu favor" not in elements.side(rival) and "punto débil" in elements.side(rival)
    assert "enemigo duro" in elements.side(rival | {"invertida": True})
    assert "a favor del protagonista" not in elements.narrator_lines([rival | {"paso": 2, "n": 2}], 2)[0]
    old = {"clave": "mentor", "invertida": True}  # partidas de antes, sin hueco: como siempre
    assert elements.side(old) == "en tu contra"


def test_el_mundo_pide_el_matiz_de_cada_hueco(tmp_path):
    client, *_ = _world(tmp_path)
    line = next(l for l in client.world_prompt.splitlines() if l.startswith("- t2"))
    assert "un enemigo duro" in line and "(invertida)" in line and "va en contra" not in line


def test_una_sola_longitud_y_sin_tono_sereno_en_el_prologo():
    w = {"ubicacion": "el pueblo de Grisal", "amenaza_vigente": "la niebla", "objetivo": "aceite", "motivo": "luz",
         "comienzo": "regreso"}
    text = steps.prologue(w, "Aria")
    assert "160-220" not in text and not re.search(r"\b(a|de) el\b", text) and "vuelve al pueblo" in text
    from fabula.models.narrator_prompt import NARRATOR_STYLES
    assert "sereno" not in NARRATOR_STYLES["clásico"]


def test_a_el_y_de_el_se_contraen():
    assert steps.contract("vuelve a el pueblo, sale de el puerto, va a El Cairo") == \
        "vuelve al pueblo, sale del puerto, va a El Cairo"


def test_cada_figura_tiene_una_voz_sin_contradicciones():
    assert set(cast.VOICES) == set(cast.CARDS)
    queen = cast.voice("Reina de Bastos")
    assert "tranquilas" not in queen or "exagera" not in queen
    assert cast.voice("Reina de Bastos, invertida") == queen and cast.voice("La Luna") == ""


def test_el_mundo_tiene_sitio_para_los_elementos(tmp_path):
    seen = {}

    class Big:
        model = "fake"

        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            seen.setdefault("tokens", max_tokens)
            raise OSError("basta")
    setup = {"duracion": "larga", "trama": "Aventura"} | {f"carta_{i}": "El Sol" for i in range(1, 11)}
    spread = omens.world_spread(setup)
    try:
        world.generate(Big(), setup, spread)
    except (OSError, ValueError, KeyError):
        pass
    assert seen["tokens"] == world.WORLD_TOKENS + world.ELEMENT_TOKENS * 10


def test_el_analista_puede_apuntar_varias_cosas_contadas():
    parsed = analyst.parse(analysis() | {"contado": True, "tambien": [2, 7, "x"]}, None, 2)
    assert parsed.told and parsed.also_told == [2]
    assert analyst.parse(analysis(), None, 0).also_told == []


def test_dos_elementos_en_un_turno_se_destapan_los_dos(tmp_path):
    client, controller, conv, story = _world(tmp_path)
    setup, state = story.load_setup(), story.load_state()
    m = _missions(controller, setup)
    story.save_state(state | {"paso": m[2], "contado": []})
    client.analyses = [analysis() | {"contado": True, "tambien": [1]}] * 5
    result = play(controller, conv.id, "Le pido a Maren que me lleve a la ermita.")
    told = story.load_state()["contado"]
    assert "elemento:carta1" in told and "elemento:carta3" in told
    shown = str(result["messages"])
    assert "es Maren" in shown and "la ermita del glaciar" in shown
    assert "tambien" in client.analyst_calls[-1] or "también" in client.analyst_calls[-1]


def test_los_nombres_de_los_elementos_pasan_por_la_revision_de_nombres():
    asked = {}

    class Namer:
        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            asked["prompt"] = messages[0].content
            return {"nombres": [{"viejo": "la ermita del glaciar", "nuevo": "el refugio de hielo"}]}
    w = {"nombre": "Brumagris", "localizaciones": [], "estilo_nombres": "cortos",
         "elementos": [{"n": 3, "nombre": "la ermita del glaciar", "que_es": "donde se aprende"}]}
    new, _ = world.rename_repeated(Namer(), w, [], ["la ermita del glaciar"])
    assert "la ermita del glaciar" in asked["prompt"] and new["elementos"][0]["nombre"] == "el refugio de hielo"
