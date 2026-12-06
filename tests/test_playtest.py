"""La partida de prueba automática (python -m fabula.playtest) y su informe, con una IA de mentira."""
from fabula import config, playtest
from tests.test_chat import WorldClient, analysis, make


def test_juega_sola_y_escribe_el_informe(tmp_path, monkeypatch):
    from fabula.views import web
    client = WorldClient([analysis()] * 6)
    controller, _ = make(tmp_path, client)
    monkeypatch.setattr(web, "client", client)
    monkeypatch.setattr(web, "controller", controller)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(playtest.ollama_setup, "find_ollama", lambda: None)
    assert playtest.main(["--turnos", "3", "--narrador", "bardo"]) == 0
    report = next((tmp_path / "pruebas").glob("prueba-*.md")).read_text(encoding="utf-8")
    assert "Narrador bardo" in report and "| 3 |" in report and "## La partida entera" in report


def test_mira_el_pasado_fuera_de_los_dialogos():
    assert playtest.past_ratio("Entras. «Ayer llegó tarde», dice Mira.") == 0
    assert playtest.past_ratio("Entraste y la miraste. Ella sonrió.") > 0.3
