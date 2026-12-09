"""Lo que consigues sale en su propio aviso (Miguel, 9 dic)."""
from fabula.models import facts


def test_un_objeto_nuevo_se_anuncia_y_uno_que_ya_llevabas_no():
    had = ["una linterna"]
    now = facts.update(facts.empty() | {"llevas": had}, ["un fragmento de madera", "la linterna"], [], [], "", [], [])
    new = [i for i in now["llevas"] if not any(facts.same_item(i, h) for h in had)]
    assert new == ["un fragmento de madera"]


def test_la_carta_de_tu_tirada_entra_en_juego_con_su_elemento():
    from fabula.controllers.chat import ChatController
    from fabula.models import omens
    setup = {"duracion": "corta", "carta_1": "Dos de Bastos", "carta_2": "La Luna, invertida", "carta_3": "El Sol"}
    pos = omens.spread(setup)[1]["posicion"]
    kinds = ["prologo", "mision", "mision", "mision", "climax", "despues"]
    card = {"carta": "La Luna", "invertida": True}
    elem = {"clave": "rival", "carta": "La Luna", "invertida": True, "paso": 2}
    line, merged = ChatController._played_line(setup, kinds, 2, "El puerto", card, [elem])
    assert line.startswith(f"**Entra en juego tu carta 2 ({pos}) · El puerto**") and "*La Luna, invertida* —" in line
    assert "en tu contra" in line and merged == [elem]
    world, none = ChatController._played_line(setup, kinds, 4, "El final", {"carta": "La Torre", "invertida": False}, [])
    assert world.startswith("**El mundo juega una carta · El final**") and none == []
