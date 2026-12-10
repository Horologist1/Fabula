"""Nombres de lugar variados (Miguel, 9 dic: «suenan muy parecidos todos»)."""
import random

from fabula.models import world as W
from fabula.models.ideas import PLACE_NAME_FORMS, SETTING_PLACE_FORMS
from fabula.models.used_names import UsedNames

USED = ["Barrio Atocha", "Barrio Olmo", "Barrio Cenicero", "Valle Gris", "Valle Roto", "Casa Ordás", "Nela", "Bram",
        "hombre corpulento"]


def test_cada_lugar_lleva_su_forma_y_las_de_su_ambientacion():
    forms = W.place_forms({"ambientacion": ["cyberpunk"]}, 3, random.Random(1))
    assert len(set(forms)) == 3
    assert sum(f in SETTING_PLACE_FORMS["cyberpunk"] for f in forms) == 2
    assert len(W.place_forms({}, 14, random.Random(2))) == 14  # aventura larga: alcanza aunque se repita


def test_sin_ejemplos_que_gemma_copie():
    assert not any("«" in f for f in PLACE_NAME_FORMS + [f for fs in SETTING_PLACE_FORMS.values() for f in fs])


def test_la_regla_pide_formas_en_orden_y_prohibe_las_palabras_gastadas():
    rule = W.place_names_rule({"mundo": {"estilo_nombres": "cortos, del norte"}}, 3, USED, random.Random(3))
    assert "el 1.º" in rule and "el 3.º" in rule and "cortos, del norte" in rule
    assert "Barrio" in rule and "Valle" in rule and "Viejo" in rule
    assert "Ordás" not in rule  # una sola vez: no está gastada


def test_lo_que_pide_el_jugador_no_cuenta_como_gastado():
    assert "Taberna" not in W.worn_words(USED, {"concepto": "Llevo una taberna en el puerto"})


def test_lugares_que_se_parecen_se_renombran():
    class Namer:
        prompt = ""

        def chat_json(self, messages, schema, temperature=0, max_tokens=500):
            Namer.prompt = messages[0].content
            return {"nombres": [{"viejo": "Barrio Sur", "nuevo": "Los Tintes"},
                                {"viejo": "El Molino Viejo", "nuevo": "Barrio Molino"}]}  # este repite: no vale
    w = {"nombre": "Isla Corva", "estilo_nombres": "cortos",
         "localizaciones": ["Barrio Olmo: calles", "Barrio Sur: mercado", "El Molino Viejo: harina", "Casa Lenz: casa"]}
    new, _ = W.rename_repeated(Namer(), w, [], ["Zzz"])
    places = W._place_names(new)
    assert places == ["Barrio Olmo", "Los Tintes", "El Molino Viejo", "Casa Lenz"]
    assert "sin estas palabras" in Namer.prompt and "barrio" in Namer.prompt


def test_nombres_usados_sin_descripciones(tmp_path):
    used = UsedNames(tmp_path / "n.json")
    used.add("hombre corpulento", "Guardia 1", "El dueño del taller", "Isabella Santos (Latinoamericana)", "La Grada 9",
             "Doña Elena", "Nela")
    assert used.all() == ["Isabella Santos", "La Grada 9", "Doña Elena", "Nela"]


def test_en_fantasia_de_pueblo_los_nombres_no_son_de_pueblo():
    """Miguel, 10 dic: fantasía + vida rural daba Fresneda, Tejarcillo o Junquera como nombres de persona. Ahora cada
    mundo inventado sortea cómo suenan sus nombres, y la regla prohíbe palabras del castellano como nombre."""
    import random
    from fabula.models import world
    from fabula.models.ideas import NAME_SOUNDS
    setup = {"ambientacion": ["Fantasía", "Pueblo o vida rural"], "fantasia": "contenida"}
    styles = {world.names_fields(setup, random.Random(i))["names_style"] for i in range(30)}
    assert len(styles) > 5 and all("{" not in s and any(x in s for x in NAME_SOUNDS) for s in styles)
    rule = world.names_fields(setup)["names_rule"]
    assert "plantas" in rule and "raros" not in rule


def test_cada_ambientacion_sortea_su_sonido_de_nombres():
    """Miguel, 10 dic: «lo adaptamos a las demás ambientaciones»."""
    import random
    from fabula.models import world
    from fabula.models.ideas import SETTING_NAME_SOUNDS
    cases = {"Ciencia ficción": "ciencia ficci", "Cuento de hadas": "cuento", "Postapocalíptica": "postapocal",
             "Cyberpunk": "cyberpunk", "Histórica": "histór", "Contemporánea urbana": "urbana",
             "Pueblo o vida rural": "rural", "Instituto o universidad": "instituto", "Guerra": "guerra"}
    for setting, key in cases.items():
        style = world.names_fields({"ambientacion": [setting]}, random.Random(1))["names_style"]
        assert "{" not in style and any(x in style for x in SETTING_NAME_SOUNDS[key]), setting
    # fantasía + pueblo: mandan los de fantasía, nunca «un pueblo de Galicia»
    rural = SETTING_NAME_SOUNDS["rural"]
    for i in range(30):
        style = world.names_fields({"ambientacion": ["Pueblo o vida rural", "Fantasía"]}, random.Random(i))["names_style"]
        assert not any(x in style for x in rural)
    # una ambientación escrita a mano sigue como antes
    assert world.names_fields({"ambientacion": ["Madrid, 1990"], "fantasia": "ninguna"})["names_style"].endswith("de allí).")
