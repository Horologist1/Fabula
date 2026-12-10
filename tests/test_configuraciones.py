"""Configuraciones guardadas: una sola, con tu historia, tu personaje y, si quieres, la tirada (Miguel, 10 dic)."""
import pytest

from fabula.models.presets import Presets


def test_guardar_cargar_listar_y_borrar(tmp_path):
    presets = Presets(tmp_path)
    assert presets.names() == []
    presets.save("Noir en Madrid", {"historia": {"campos": {"tone": "lluvia"}}, "personaje": {"nombre": "Celeste"}})
    presets.save("acogedor", {"historia": {"campos": {}}})
    assert presets.names() == ["acogedor", "Noir en Madrid"]
    assert presets.load("Noir en Madrid")["personaje"] == {"nombre": "Celeste"}
    assert presets.load("no existe") is None
    presets.save("acogedor", {"historia": {"campos": {"tone": "té"}}})  # mismo nombre: se cambia
    assert presets.load("acogedor") == {"historia": {"campos": {"tone": "té"}}}
    assert presets.delete("acogedor") and not presets.delete("acogedor")
    assert presets.names() == ["Noir en Madrid"]


def test_las_de_antes_no_se_mezclan(tmp_path):
    """Las de las carpetas «mundo» y «personaje» (antes del 10 dic) no salen en la lista ni se cargan."""
    (tmp_path / "personaje").mkdir()
    (tmp_path / "personaje" / "Pueblo cozy.json").write_text('{"nombre": "Pueblo cozy", "datos": {}}', encoding="utf-8")
    assert Presets(tmp_path).names() == []


def test_nombres_raros_no_salen_de_la_carpeta(tmp_path):
    presets = Presets(tmp_path / "configuraciones")
    presets.save("../../fuera: sí?", {"a": 1})
    assert presets.names() == ["../../fuera: sí?"]  # el nombre se conserva para mostrarlo
    assert list((tmp_path / "configuraciones").glob("*.json"))
    assert not list(tmp_path.glob("*.json"))
    with pytest.raises(ValueError):
        presets.save("///", {})


def test_las_rutas_de_la_pagina(tmp_path, monkeypatch):
    pytest.importorskip("httpx")  # TestClient lo necesita; no es dependencia de Fábula
    from fastapi.testclient import TestClient
    from fabula.views import web
    monkeypatch.setattr(web, "presets", Presets(tmp_path))
    http = TestClient(web.app, base_url="http://localhost")
    assert http.get("/configuraciones").json() == {"nombres": []}
    data = {"historia": {"campos": {"tone": "lluvia"}}, "personaje": {"nombre": "Celeste"}, "tirada": {"carta_1": "La Luna"}}
    assert http.put("/configuraciones/Celeste", json=data).status_code == 200
    assert http.get("/configuraciones").json() == {"nombres": ["Celeste"]}
    assert http.get("/configuraciones/Celeste").json() == data
    assert http.get("/configuraciones/Nadie").status_code == 404
    assert http.delete("/configuraciones/Celeste").status_code == 200
    assert http.get("/configuraciones").json() == {"nombres": []}


def test_exportar_deja_un_fichero_que_se_puede_importar(tmp_path):
    import json
    from fabula.models.presets import export
    first = export("Mi noir", {"historia": {"campos": {"tone": "lluvia"}}}, tmp_path)
    second = export("Mi noir", {"historia": {}}, tmp_path)  # no pisa el anterior
    assert first.name == "Fabula - Mi noir.json" and second.name == "Fabula - Mi noir (2).json"
    saved = json.loads(first.read_text(encoding="utf-8"))
    assert saved == {"fabula": "configuracion", "nombre": "Mi noir", "datos": {"historia": {"campos": {"tone": "lluvia"}}}}
    assert export("", {}, tmp_path).name == "Fabula - configuracion.json"


def test_la_pagina_tiene_una_sola_configuracion():
    """Miguel (10 dic): con el creador nuevo, una sola configuración (historia, personaje y tirada) en cualquier paso."""
    from pathlib import Path
    static = Path(__file__).parents[1] / "src" / "fabula" / "views" / "static"
    js, html = (static / "fabula.js").read_text(encoding="utf-8"), (static / "index.html").read_text(encoding="utf-8")
    for gone in ("storyPresets", "playerPresets", "presetOnScreen", "/configuraciones/mundo", "presetGame"):
        assert gone not in js and gone not in html
    for needed in ("presetPick", "presetSave", "presetLoad", "presetSpread", "presetStatus"):
        assert 'id="' + needed + '"' in html
    assert "fillPlayerSheet();  // lo de una configuración cargada" in js  # tu personaje espera a su ficha


def test_configuracion_de_una_partida_empezada(tmp_path, monkeypatch):
    """Miguel (8 dic): exportar la configuración de una historia ya empezada para recrearla."""
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient
    from fabula.views import web

    class FakeStory:
        def load_setup(self):
            return {"generos": ["Misterio", "un exilio"], "narrador": "noir", "carta_1": "La Luna", "carta_2": "",
                    "nombre": "Celeste", "pronombres": "ella", "personalidad": "El Loco", "eres": "pescadora",
                    "pesa": "una deuda", "aspecto": "pelo rapado", "papeles": {"x": "y"}, "aptitudes": "",
                    "mundo": {"secreto": "no debe salir",
                              "aptitudes": ["Espadas: Ingenio (2) — mapas", "Bastos: Vigor (1)", "Copas: Empatía (1)", "Oros: Saber (0)"]}}

    monkeypatch.setattr(web.controller, "story", lambda conversation_id: FakeStory())
    monkeypatch.setattr(web.controller, "get", lambda conversation_id: type("C", (), {"title": "La niebla"})())
    data = TestClient(web.app, base_url="http://localhost").get("/conversations/1/configuracion").json()
    assert data["titulo"] == "La niebla"
    assert data["historia"]["narrador"] == "noir" and data["historia"]["carta_1"] == "La Luna"
    assert "mundo" not in data["historia"] and "nombre" not in data["historia"]  # ni el mundo ni sus secretos
    assert "no debe salir" not in str(data)
    pc = data["personaje"]
    assert pc["nombre"] == "Celeste" and pc["pesa"] == "una deuda" and pc["eres"] == "pescadora"
    assert pc["puntos"] == [2, 1, 1, 0] and pc["descripciones"][0] == "mapas"
