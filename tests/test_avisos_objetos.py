"""Lo que consigues sale en su propio aviso (Miguel, 9 dic)."""
from fabula.models import facts


def test_un_objeto_nuevo_se_anuncia_y_uno_que_ya_llevabas_no():
    had = ["una linterna"]
    now = facts.update(facts.empty() | {"llevas": had}, ["un fragmento de madera", "la linterna"], [], [], "", [], [])
    new = [i for i in now["llevas"] if not any(facts.same_item(i, h) for h in had)]
    assert new == ["un fragmento de madera"]
