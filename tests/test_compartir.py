"""Compartir (Miguel, 7 dic): un turno, una escena o toda la partida, como texto o como página con retratos."""
import pytest

from fabula.models import share

MESSAGES = [{"rol": "user", "texto": "Le arrebato el sello <b>ya</b>"},
            {"rol": "assistant", "texto": "Haruki abre los dedos.\n\n—**Hábil** —dice, y no suena a *elogio*."},
            {"rol": "tarot", "texto": "Prueba de Vigor · Éxito total"}]


def test_la_pagina_lleva_lo_elegido_escapado_y_los_retratos_de_quien_sale(tmp_path):
    for name in ("haruki", "akemi", "sanae"):
        (tmp_path / f"{name}.png").write_bytes(b"\x89PNG fake " + name.encode())
    portraits = [("Sanae", tmp_path / "sanae.png"), ("Haruki", tmp_path / "haruki.png"),
                 ("Akemi", tmp_path / "akemi.png"), ("Isao", tmp_path / "isao.png")]  # Isao no tiene retrato
    page = share.page("Partida de Sanae", "Sanae · Aikumo", MESSAGES, portraits, "Sanae")
    assert page.startswith("<!DOCTYPE html>") and "<title>Partida de Sanae</title>" in page
    assert "&lt;b&gt;ya&lt;/b&gt;" in page and "<b>ya</b>" not in page  # lo del jugador, escapado
    assert "<b>Hábil</b>" in page and "<i>elogio</i>" in page and "<p>Haruki abre los dedos.</p>" in page
    assert '<div class="user"><b>Sanae</b>' in page and "Éxito total" in page
    assert page.count("<figure>") == 2 and "Akemi</figure>" not in page  # tú y Haruki; Akemi no sale
    assert page.index("Sanae</figure>") < page.index("Haruki</figure>")


def test_el_texto_para_pegar():
    text = share.plain(MESSAGES, "Sanae")
    assert text.startswith("▶ Sanae: Le arrebato el sello") and "\n\nHaruki abre los dedos." in text
    assert share.plain([{"rol": "user", "texto": "Hola"}]) == "▶ Tú: Hola"


def test_no_pisa_otro_fichero_y_limpia_el_nombre(tmp_path):
    first = share.free_name(tmp_path, 'Fábula - ¿Sí?: "uno"', ".html")
    assert first.name == "Fábula - ¿Sí uno.html"
    first.write_text("x")
    assert share.free_name(tmp_path, 'Fábula - ¿Sí?: "uno"', ".html").name == "Fábula - ¿Sí uno (2).html"


def test_la_ruta_guarda_la_pagina_o_solo_da_el_texto(tmp_path, monkeypatch):
    pytest.importorskip("httpx")
    from types import SimpleNamespace
    from fastapi.testclient import TestClient
    from fabula.views import web

    class Fake:
        def get(self, cid):
            return SimpleNamespace(title="Partida 62") if cid == 62 else None

        def share_info(self, cid):
            return "Sanae", "Aikumo", []
    monkeypatch.setattr(web, "controller", Fake())
    monkeypatch.setattr(web, "export_folder", lambda: tmp_path)
    http = TestClient(web.app, base_url="http://localhost")
    r = http.post("/conversations/62/compartir", json={"mensajes": MESSAGES, "guardar": False}).json()
    assert r == {"texto": share.plain(MESSAGES, "Sanae")} and not list(tmp_path.iterdir())
    r = http.post("/conversations/62/compartir", json={"mensajes": MESSAGES}).json()
    saved = tmp_path / "Fábula - Partida 62.html"
    assert r["ruta"] == str(saved) and "Sanae · Aikumo" in saved.read_text(encoding="utf-8")
    assert http.post("/conversations/9/compartir", json={"mensajes": MESSAGES}).status_code == 404
    assert http.post("/conversations/62/compartir", json={"mensajes": []}).status_code == 422
