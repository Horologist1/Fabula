"""Auditoría de rendimiento (9 dic): guardar sin dejar archivos a medias, Gemma de vuelta tras los retratos y el motor
de imágenes que no arranca dos veces."""
import random
import threading
import time

from fabula import image_setup
from fabula.controllers.painting import Painting
from fabula.models import files, portraits
from fabula.models.characters import Character
from fabula.models.story import Story


def test_guardar_no_deja_el_archivo_a_medias(tmp_path, monkeypatch):
    path = tmp_path / "estado.json"
    files.write_text(path, '{"turno": 1}')
    assert path.read_text(encoding="utf-8") == '{"turno": 1}'

    def broken(*args):  # se corta justo al cambiar el archivo
        raise KeyboardInterrupt

    monkeypatch.setattr(files.os, "replace", broken)
    try:
        files.write_text(path, '{"turno": 2, "mucho": "más"}')
    except KeyboardInterrupt:
        pass
    assert path.read_text(encoding="utf-8") == '{"turno": 1}'  # el de antes, entero


def test_el_estado_se_guarda_y_no_quedan_temporales(tmp_path):
    story = Story(tmp_path / "1")
    story.save_state({"turno": 3, "nombre": "Ñandú"})
    story.save_state({"turno": 4})
    assert story.load_state() == {"turno": 4}
    assert [p.name for p in story.folder.iterdir()] == [story.state_path.name]


class _Client:
    model = "gemma"

    def __init__(self):
        self.calls, self.loaded = [], threading.Event()

    def unload(self):
        self.calls.append("unload")

    def load(self):
        self.calls.append("load")
        self.loaded.set()


class _Controller(Painting):
    def __init__(self, client, painter):
        self.client, self.painter, self.rng = client, painter, random.Random(1)
        self._gpu_lock = threading.Lock()

    def _text_wants_gpu(self):
        return False


def _paint(controller, tmp_path):
    ilo = Character("Ilo", "herrero", {})
    return controller._paint(Story(tmp_path / "1"), {}, [ilo], [tmp_path / "ilo.png"])


def test_tras_pintar_en_local_gemma_vuelve_a_cargarse(tmp_path):
    client = _Client()
    assert _paint(_Controller(client, lambda jobs: None), tmp_path) == ""
    assert client.loaded.wait(2)
    assert client.calls == ["unload", "load"]


def test_si_pintar_falla_gemma_tambien_vuelve(tmp_path):
    client = _Client()

    def broken(jobs):
        raise OSError("el motor no arranca")

    assert "no arranca" in _paint(_Controller(client, broken), tmp_path)
    assert client.loaded.wait(2) and client.calls == ["unload", "load"]


def test_con_retratos_en_internet_gemma_no_sale_de_la_tarjeta(tmp_path, monkeypatch):
    client = _Client()
    painter = portraits.CloudPainter("https://api.infomaniak.com/2/ai/42/openai/v1", "k", None)
    monkeypatch.setattr(portraits.CloudPainter, "__call__", lambda self, jobs, stop=None: None)
    monkeypatch.setattr(portraits.CloudPainter, "prompt", lambda self, c, setup, n=0: "p")
    assert _paint(_Controller(client, painter), tmp_path) == ""
    time.sleep(0.05)
    assert client.calls == []


def test_el_motor_recuerda_la_tarjeta_dedicada(monkeypatch):
    starts = []

    def start(self, device):
        starts.append(device)
        return [("0", "Intel(R) UHD | uma: 1"), ("1", "NVIDIA GeForce | uma: 0")]

    monkeypatch.setattr(image_setup.ImageEngine, "_start", start)
    monkeypatch.setattr(image_setup.ImageEngine, "__exit__", lambda self, *exc: None)
    monkeypatch.setattr(image_setup.ImageEngine, "device", None)
    image_setup.ImageEngine().__enter__()
    assert starts == [None, "1"]  # la primera vez mira las tarjetas y se queda con la dedicada
    image_setup.ImageEngine().__enter__()
    assert starts == [None, "1", "1"]  # después, directamente la dedicada
