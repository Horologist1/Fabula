"""Configuraciones guardadas (Miguel, 7 dic): «Guardar como…» y «Cargar» del formulario y de «Tu personaje»."""
import pytest

from fabula.models.presets import Presets


def test_guardar_cargar_listar_y_borrar(tmp_path):
    presets = Presets(tmp_path)
    assert presets.names("mundo") == []
    presets.save("mundo", "Noir en Madrid", {"campos": {"tone": "lluvia"}, "opciones": {"narrator": ["noir"]}})
    presets.save("mundo", "acogedor", {"campos": {}})
    presets.save("personaje", "Celeste", {"nombre": "Celeste", "puntos": [1, 1, 1, 1]})
    assert presets.names("mundo") == ["acogedor", "Noir en Madrid"]
    assert presets.names("personaje") == ["Celeste"]
    assert presets.load("mundo", "Noir en Madrid")["opciones"] == {"narrator": ["noir"]}
    assert presets.load("mundo", "no existe") is None
    presets.save("mundo", "acogedor", {"campos": {"tone": "té"}})  # mismo nombre: se cambia
    assert presets.load("mundo", "acogedor") == {"campos": {"tone": "té"}}
    assert presets.delete("mundo", "acogedor") and not presets.delete("mundo", "acogedor")
    assert presets.names("mundo") == ["Noir en Madrid"]


def test_nombres_raros_no_salen_de_la_carpeta(tmp_path):
    presets = Presets(tmp_path / "configuraciones")
    presets.save("mundo", "../../fuera: sí?", {"a": 1})
    assert presets.names("mundo") == ["../../fuera: sí?"]  # el nombre se conserva para mostrarlo
    assert list((tmp_path / "configuraciones" / "mundo").glob("*.json"))
    assert not list(tmp_path.glob("*.json"))
    with pytest.raises(ValueError):
        presets.save("mundo", "///", {})
    with pytest.raises(ValueError):
        presets.save("otro", "x", {})


def test_las_rutas_de_la_pagina(tmp_path, monkeypatch):
    pytest.importorskip("httpx")  # TestClient lo necesita; no es dependencia de Fábula
    from fastapi.testclient import TestClient
    from fabula.views import web
    monkeypatch.setattr(web, "presets", Presets(tmp_path))
    http = TestClient(web.app, base_url="http://localhost")
    assert http.get("/configuraciones/mundo").json() == {"nombres": []}
    assert http.put("/configuraciones/personaje/Celeste", json={"nombre": "Celeste"}).status_code == 200
    assert http.get("/configuraciones/personaje").json() == {"nombres": ["Celeste"]}
    assert http.get("/configuraciones/personaje/Celeste").json() == {"nombre": "Celeste"}
    assert http.get("/configuraciones/personaje/Nadie").status_code == 404
    assert http.get("/configuraciones/otro").status_code == 422
    assert http.delete("/configuraciones/personaje/Celeste").status_code == 200
    assert http.get("/configuraciones/personaje").json() == {"nombres": []}


def test_exportar_deja_un_fichero_que_se_puede_importar(tmp_path):
    import json
    from fabula.models.presets import export
    first = export("mundo", "Mi noir", {"campos": {"tone": "lluvia"}}, tmp_path)
    second = export("mundo", "Mi noir", {"campos": {}}, tmp_path)  # no pisa el anterior
    assert first.name == "Fabula mundo - Mi noir.json" and second.name == "Fabula mundo - Mi noir (2).json"
    saved = json.loads(first.read_text(encoding="utf-8"))
    assert saved == {"fabula": "mundo", "nombre": "Mi noir", "datos": {"campos": {"tone": "lluvia"}}}
    assert export("personaje", "", {}, tmp_path).name == "Fabula personaje - personaje.json"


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
