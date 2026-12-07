"""Lo común a todos los tests."""
import pytest


@pytest.fixture(autouse=True)
def sin_revision(monkeypatch, request):
    """Los clientes falsos de los tests contestan en orden a cada llamada: la revisión rápida del turno (revise.py)
    se llevaría la respuesta preparada para el analista. Se apaga salvo en los tests que la prueban
    (@pytest.mark.revision)."""
    if "revision" not in request.keywords:
        from fabula.models import revise
        monkeypatch.setattr(revise, "review", lambda client, narration: [])
    if "objetivo_al_dia" not in request.keywords:  # lo mismo con el objetivo de cada mini-misión al llegar a ella
        from fabula.controllers import chat
        monkeypatch.setattr(chat, "refresh_goal", lambda *args, **kwargs: "")
    if "premisa" not in request.keywords:  # y con la idea central antes del mundo (premise.py): otra llamada más
        from fabula.models import premise
        monkeypatch.setattr(premise, "generate", lambda *args, **kwargs: "")
    if "esqueleto" not in request.keywords:  # y con el esqueleto de la aventura (spine.py), que además va en otro hilo
        from fabula.controllers.adventure import Adventure
        from fabula.models import spine

        def off(*args, **kwargs):
            raise OSError("esqueleto apagado en los tests")
        monkeypatch.setattr(spine, "generate", off)
        monkeypatch.setattr(Adventure, "spine_background", False)


def pytest_configure(config):
    config.addinivalue_line("markers", "revision: deja encendida la revisión rápida del turno")
    config.addinivalue_line("markers", "objetivo_al_dia: deja encendido el repaso del objetivo de cada mini-misión")
    config.addinivalue_line("markers", "premisa: deja encendida la idea central antes de crear el mundo (premise.py)")
    config.addinivalue_line("markers", "esqueleto: deja encendido el esqueleto de la aventura (spine.py)")
