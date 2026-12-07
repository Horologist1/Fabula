"""Que la idea del jugador mande (Miguel, 7 dic): lo pedido tiene que estar en el conflicto del mundo, no solo de
decorado, y el interés romántico tiene que parecerse a lo que pidió. Se comprueba en Python; si falta, se arregla."""
from fabula.models import world as W

SETUP = {"situacion": "mundo cubierto por oscuridad; han aparecido monstruos. alguna gente muestra poderes de mestizo",
         "interes": "rival noble", "romance": "sí"}
LAMP = {"situacion": "La oscuridad aprieta y hay monstruos fuera; los mestizos esconden sus poderes.",
        "amenaza_vigente": "Una promesa en voz baja os ata a un plan.",
        "amenaza_acecho": "El día en que la academia abra sus archivos.",
        "arranque": {"objetivo": "Reparar una lámpara", "motivo": "Orme te lo pide", "ubicacion": "El taller"},
        "mision": {"descripcion": "Reparar la lámpara del archivo", "rostro": "Teles"},
        "objetivo_final": "Devolver el cuaderno de Teles.", "resumen": "Teles y tú compartís oficio.",
        "localizaciones": [{"nombre": "La Escalera", "descripcion": "piedra", "objetivo": "subir", "porque": "sí"}]}


def test_si_la_idea_solo_es_decorado_se_reescribe_el_conflicto():
    assert not W.idea_kept(LAMP, SETUP)  # los monstruos solo estaban en la situación
    assert W.idea_kept(LAMP, {})  # sin idea, nada que comprobar

    class C:
        def chat_json(self, *a, **k):
            return {"amenaza_vigente": "Los monstruos cruzan la muralla cada noche.",
                    "mision": {"descripcion": "Descubrir qué atrae a los monstruos", "rostro": "Teles"},
                    "localizaciones": [], "objetivo_final": "Cerrar la grieta de los monstruos con tus poderes de mestizo."}
    out = W.respect_idea(C(), LAMP, SETUP)
    assert "monstruos" in out["amenaza_vigente"] and "monstruos" in out["mision"]["descripcion"]
    assert out["localizaciones"] == LAMP["localizaciones"]  # otro número de lugares, no
    assert out["situacion"] == LAMP["situacion"] and out["resumen"] == LAMP["resumen"]

    class Broken:
        def chat_json(self, *a, **k):
            raise OSError
    assert W.respect_idea(Broken(), LAMP, SETUP) == LAMP
    assert "{core}" in W.PROMPT and "CORAZÓN" in W.CORE_RULE


def test_el_interes_romantico_se_parece_a_lo_pedido():
    roles = {"rostro_aprovecha": "a", "rostro_acecho": "b", "rostro_cambia": "c"}
    data = {"interes_romantico": "rostro_cambia", "situacion": "Nubla",
            "rostro_aprovecha": {"nombre": "Orme", "oficio": "heredero noble de la academia", "pronombres": "él"},
            "rostro_acecho": {"nombre": "Isca", "oficio": "guarda", "pronombres": "ella"},
            "rostro_cambia": {"nombre": "Teles", "oficio": "lamparero del mercado", "edad": "20", "pronombres": "él"}}
    assert W.respect_romance_wish(None, data, SETUP, roles)["interes_romantico"] == "rostro_aprovecha"
    assert W.respect_romance_wish(None, data, SETUP | {"romance": "no"}, roles) == data

    class C:
        def chat_json(self, *a, **k):
            return {"nombre": "Otro", "edad": "40", "oficio": "noble rival de tu casa", "pronombres": "ella"}
    data["rostro_aprovecha"]["oficio"] = "prestamista"
    out = W.respect_romance_wish(C(), data, SETUP, roles)
    loved = out["rostro_cambia"]
    assert loved["oficio"] == "noble rival de tu casa"
    assert (loved["nombre"], loved["edad"], loved["pronombres"]) == ("Teles", "20", "él")  # lo demás se conserva


def test_el_arranque_en_publico_no_prohibe_la_fiesta_si_la_pides():
    """El arranque «En público» prohibía fiestas aunque el jugador hubiera marcado el elemento fiesta: el test de la
    auditoría de la creación fallaba al azar (1 de cada 8, cuando salía ese arranque)."""
    from fabula.models import starts
    assert "nada de fiestas" in starts.world_line("publico")
    assert "nada de fiestas" not in starts.world_line("publico", festive=True)
    assert "un mercado o una asamblea)" in starts.world_line("publico", festive=True)
