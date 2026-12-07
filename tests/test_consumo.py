"""Lo que cuesta cada llamada a la IA (models/usage.py)."""
from tests.test_chat import StoryClient, analysis, make, play


def test_cada_llamada_a_la_ia_apunta_lo_que_tarda_y_gasta(tmp_path):
    from fabula.models import usage
    client = StoryClient([analysis()])
    client.last_usage = {"contexto": 3000, "respuesta": 200}
    controller, _ = make(tmp_path, client)
    conv = controller.create()
    play(controller, conv.id, "Hola")
    rows = {r["nombre"]: r for r in controller.usage(conv.id)}
    assert set(rows) == {"Narrador", "Analista", "Revisión del texto"}
    assert rows["Analista"]["veces"] == 1 and rows["Analista"]["contexto"] == 3000 and rows["Narrador"]["segundos"] >= 0
    path = controller.story(conv.id).folder / "consumo.json"
    for _ in range(usage.KEPT + 5):
        usage.record(path, "analista", 1.0, None)
    assert usage.view(path)[1]["veces"] == usage.KEPT  # solo las últimas
