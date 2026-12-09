"""Las rutas de jugar, por la web (como las llama la página). La lógica ya se prueba en el controlador; aquí se
comprueba que cada ruta llega a él, que devuelve lo que la página espera y que una partida que no existe da un
error claro (404/409), nunca un fallo del servidor (500)."""
import pytest

from tests.fakes import ARIA, StoryClient, analysis, make

pytest.importorskip("httpx")  # TestClient lo necesita (va en las dependencias de desarrollo)


@pytest.fixture
def web_game(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from fabula.models.feedback import Feedback
    from fabula.views import web
    client = StoryClient([analysis()] * 20)
    controller, store = make(tmp_path, client)
    monkeypatch.setattr(web, "controller", controller)
    monkeypatch.setattr(web, "feedback", Feedback(tmp_path / "valoraciones.jsonl"))
    conv = controller.create()
    assert controller.start_story(conv.id, ARIA)
    return TestClient(web.app, base_url="http://localhost"), conv.id, store


def test_un_turno_por_la_web(web_game):
    http, cid, store = web_game
    reply = http.post(f"/conversations/{cid}/chat", json={"text": "Empieza la historia"})
    assert reply.status_code == 200 and reply.text == "hola"
    assert http.post(f"/conversations/{cid}/analyze").status_code == 200
    sheets = http.get(f"/conversations/{cid}/sheets")
    assert sheets.status_code == 200 and {"ajustes", "consumo"} <= sheets.json().keys()
    assert http.post(f"/conversations/{cid}/valoracion", json={"turno": 1, "voto": "+"}).json() == {"ok": True}
    assert http.post(f"/conversations/{cid}/valoracion-final", json={"estrellas": 4}).json() == {"ok": True}
    assert http.get(f"/conversations/{cid}/valoraciones").status_code == 200
    assert http.post(f"/conversations/{cid}/nota", json={"texto": "Nela es mi hermana"}).status_code == 200
    assert [m.role for m in store.get(cid).messages] == ["user", "assistant"]
    # aún no ha terminado la aventura: ni «Terminar aquí» ni «Otra aventura»
    assert http.post(f"/conversations/{cid}/ending").status_code == 409
    assert http.post(f"/conversations/{cid}/next").status_code == 409
    # sin prueba pendiente no se puede jugar carta ni elegir precio
    assert http.post(f"/conversations/{cid}/trial/play", json={"carta": "As de Copas"}).status_code == 409
    assert http.post(f"/conversations/{cid}/trial/choice", json={"eleccion": "precio"}).status_code == 409
    assert http.delete(f"/conversations/{cid}/messages").json()["ok"] is True
    assert store.get(cid).messages == []
    assert http.delete(f"/conversations/{cid}").json() == {"ok": True}
    assert http.delete(f"/conversations/{cid}").status_code == 404


@pytest.mark.parametrize("method, path, body", [
    ("post", "/chat", {"text": "hola"}),
    ("post", "/judge", {"text": "salto el muro"}),
    ("post", "/trial", {"palo": "Bastos", "dificultad": "media"}),
    ("post", "/analyze", None),
    ("post", "/tejer", None),
    ("post", "/pista", None),
    ("post", "/nota", {"texto": "algo"}),
    ("post", "/ending", None),
    ("post", "/cerrar", None),
    ("post", "/next", None),
    ("post", "/retratos", None),
    ("post", "/retratos/repintar", {"nombre": "Nela"}),
    ("get", "/retratos/nela.png", None),
    ("get", "/estructura", None),
    ("get", "/sheets", None),
    ("post", "/valoracion", {"turno": 1, "voto": "+"}),
    ("delete", "/messages", None),
    ("delete", "", None),
])
def test_una_partida_que_no_existe_da_un_error_claro(web_game, method, path, body):
    http, _, _ = web_game
    kwargs = {"json": body} if body is not None else {}
    response = getattr(http, method)(f"/conversations/999{path}", **kwargs)
    assert response.status_code in (404, 409), (response.status_code, response.text[:200])
