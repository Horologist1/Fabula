"""Tandas de prueba (bench.py), valoraciones por turno (feedback.py) y perfiles del jugador simulado."""
import json

import pytest

from fabula import bench, config, playtest
from fabula.models.feedback import Feedback
from tests.test_chat import WorldClient, analysis, make


class Judge:
    """Un juez de mentira: devuelve los fallos que se le dan y guarda lo que lee."""
    def __init__(self, faults):
        self.faults, self.read = faults, []

    def chat_json(self, messages, schema, temperature=0, max_tokens=500):
        self.read.append(messages[-1].content)
        return {"fallos": self.faults, "lo_mejor": "los diálogos", "lo_peor": "repite gestos"}


def game(n=3, profile="rompe"):
    rows = [{"n": i, "jugador": f"hago {i}", "arranque": "La puerta se", "palabras": 100, "segundos": 4, "eco": False,
             "paso": 0, "prueba": "Fuerza (media): fallo" if i == 2 else ""} for i in range(1, n + 1)]
    return {"titulo": "Ada · Misterio / Fantasía", "partida": 7, "modelo": "m", "codigo": "abc", "protagonista": "Ada",
            "opciones": {"trama": "Misterio", "ambientacion": "Fantasía", "tono": "oscuro", "narrador": "noir",
                         "libre": True, "perfil": profile},
            "filas": rows, "narraciones": [f"Narración {i}." for i in range(1, n + 1)]}


def test_las_notas_bajan_por_cada_fallo_segun_su_gravedad():
    notes = bench.scores([{"tipo": "nombres", "gravedad": "grave"}, {"tipo": "nombres", "gravedad": "leve"},
                          {"tipo": "ritmo", "gravedad": "leve"}] + [{"tipo": "objetos", "gravedad": "grave"}] * 5)
    assert notes["nombres"] == 6 and notes["ritmo"] == 9 and notes["objetos"] == 0 and notes["plazos"] == 10
    assert notes["global"] == round((6 + 9 + 0 + 10 * (len(bench.FAULTS) - 3)) / len(bench.FAULTS), 1)


def test_el_juez_lee_la_partida_con_el_perfil_y_descarta_fallos_fuera_de_la_lista():
    judge = Judge([{"tipo": "invenciones", "turno": 2, "gravedad": "grave", "detalle": "acepta la espada"},
                   {"tipo": "otro", "turno": 1, "gravedad": "leve", "detalle": "x"}])
    verdict = bench.judge(judge, game())
    assert [f["tipo"] for f in verdict["fallos"]] == ["invenciones"]
    assert "Turno 2" in judge.read[0] and "[prueba: Fuerza (media): fallo]" in judge.read[0]


def test_el_informe_de_la_tanda_compara_con_la_anterior(tmp_path):
    def result(cid, faults):
        return {"config": bench.config_of(bench.CONFIGS[cid - 1]), "titulo": "t", "partida": cid, "modelo": "m",
                "codigo": "abc", "informe": str(tmp_path / f"p{cid}.md"), "metricas": bench.metrics(game()),
                "juicio": {"fallos": faults, "lo_mejor": "a", "lo_peor": "b"}, "notas": bench.scores(faults)}

    old = tmp_path / "tanda-20260101-0000"
    old.mkdir()
    bench.write_batch_report(old, [result(1, [{"tipo": "rumbo", "turno": 3, "gravedad": "grave", "detalle": "x"}])])
    new = tmp_path / "tanda-20260102-0000"
    new.mkdir()
    report = bench.write_batch_report(new, [result(1, []), {"config": bench.config_of(bench.CONFIGS[1]), "error": "se cortó"}])
    text = report.read_text(encoding="utf-8")
    assert "tanda-20260101-0000" in text and "| 1 | m |" in text and "10.0 (+0.3)" in text and "se cortó" in text
    assert json.loads((new / "resumen.json").read_text(encoding="utf-8"))["media"]["global"] == 10.0


def test_cada_configuracion_se_convierte_en_opciones_de_la_partida(tmp_path):
    args = bench.args_for(bench.config_of(bench.CONFIGS[7]), 20, tmp_path)
    assert args.modelo == bench.LOCAL and args.mecanicas and not args.libre and args.perfil == "impulsivo"
    assert args.turnos == 20 and args.carpeta == str(tmp_path)
    assert len({c[0] for c in bench.CONFIGS}) == 12 and {c[9] for c in bench.CONFIGS} == set(playtest.PROFILES)


def test_solo_el_que_intenta_romper_la_historia_puede_inventar():
    class Player:
        prompts = []

        def stream_chat(self, messages):
            self.prompts.append(messages[0].content)
            yield "Saco la espada."

    assert playtest.player_turn(Player(), "x", "y", profile="charla") == "Saco la espada."
    playtest.player_turn(Player(), "x", "y", profile="rompe")
    assert playtest.NO_INVENT in Player.prompts[0] and playtest.NO_INVENT not in Player.prompts[1]


def test_la_partida_de_prueba_juega_con_un_perfil_y_deja_el_json(tmp_path, monkeypatch):
    from fabula.views import web
    client = WorldClient([analysis()] * 6)
    controller, _ = make(tmp_path, client)
    monkeypatch.setattr(web, "client", client)
    monkeypatch.setattr(web, "controller", controller)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(playtest.ollama_setup, "find_ollama", lambda: None)
    monkeypatch.setattr(playtest, "_API", [])
    assert playtest.main(["--turnos", "3", "--perfil", "ignora", "--carpeta", str(tmp_path / "t")]) == 0
    played = json.loads(next((tmp_path / "t").glob("prueba-*.json")).read_text(encoding="utf-8"))
    assert len(played["filas"]) == 3 and played["opciones"]["perfil"] == "ignora"
    assert played["filas"][1]["tipo"] == "ignora"


def test_las_valoraciones_guardan_la_ultima_de_cada_turno(tmp_path):
    fb = Feedback(tmp_path / "v.jsonl")
    fb.rate_turn(3, 1, "+", "bonito")
    fb.rate_turn(3, 2, "-", "repite")
    fb.rate_turn(3, 2, "+")
    fb.rate_turn(3, 1, "")  # quitar el voto
    fb.rate_turn(4, 1, "-")
    fb.rate_game(3, 4, "bien")
    assert fb.of(3) == {"turnos": {2: {"voto": "+", "nota": ""}}, "final": {"estrellas": 4, "comentario": "bien"}}
    with pytest.raises(ValueError):
        fb.rate_game(3, 6)


def test_valorar_un_turno_desde_la_pagina(tmp_path, monkeypatch):
    from fastapi import HTTPException
    from fabula.views import web
    controller, _ = make(tmp_path, WorldClient([analysis()] * 6))
    monkeypatch.setattr(web, "controller", controller)
    monkeypatch.setattr(web, "feedback", Feedback(tmp_path / "v.jsonl"))
    conv = controller.create()
    controller.store.add_message(conv.id, "assistant", "La puerta cruje.")
    web.rate_turn(conv.id, web.TurnRating(turno=1, voto="-", nota="lento"))
    web.rate_game(conv.id, web.GameRating(estrellas=3))
    with pytest.raises(HTTPException):
        web.rate_turn(999, web.TurnRating(turno=1, voto="+"))
    got = web.ratings(conv.id)
    assert got["turnos"] == {1: {"voto": "-", "nota": "lento"}} and got["final"]["estrellas"] == 3
    assert "La puerta cruje." in (tmp_path / "v.jsonl").read_text(encoding="utf-8")

def test_si_la_ia_se_corta_el_turno_se_vuelve_a_pedir(monkeypatch):
    monkeypatch.setattr(playtest.time, "sleep", lambda s: None)

    class Flaky:
        calls = 0

        def send(self, conv_id, text, choice=""):
            self.calls += 1
            return iter([playtest.NO_AI + ": se cerró*"] if self.calls < 3 else ["La puerta cruje."])

    assert playtest.narrate(Flaky(), 1, "Entro") == "La puerta cruje."

    class Player:
        calls, prompts = 0, []

        def stream_chat(self, messages):
            self.calls += 1
            self.prompts.append(messages[0].content)
            if self.calls == 1:
                raise ConnectionError("Remote end closed connection without response")
            yield "Entro en la tienda."

    p = Player()
    assert playtest.player_turn(p, "x", "y", before=["«Vaya día de perros»"]) == "Entro en la tienda."
    assert "«Vaya día de perros»" in p.prompts[-1]


def test_sin_api_solo_juega_en_local_y_nadie_usa_la_api(tmp_path, monkeypatch):
    played = []
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(playtest, "_API", [])
    monkeypatch.setattr(playtest, "play", lambda a: played.append((a.modelo, list(playtest._API))) or None)
    assert bench.main(["--sin-api", "--sin-juez", "--turnos", "1"]) == 0
    assert len(played) == 6 and all(m == bench.LOCAL and api == [None] for m, api in played)


def test_las_capas_se_apagan_para_medir_si_ayudan(monkeypatch):
    from fabula.models import layers
    monkeypatch.setenv("FABULA_SIN", "carta, mientras")
    assert not layers.on("carta") and not layers.on("mientras") and layers.on("elementos")
    assert layers.off() <= set(layers.LAYERS)
    monkeypatch.delenv("FABULA_SIN")
    assert layers.on("carta")
