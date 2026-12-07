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


def pytest_configure(config):
    config.addinivalue_line("markers", "revision: deja encendida la revisión rápida del turno")
    config.addinivalue_line("markers", "objetivo_al_dia: deja encendido el repaso del objetivo de cada mini-misión")
