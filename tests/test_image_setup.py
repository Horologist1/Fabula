import io
import zipfile

from fabula import image_setup


class FakeResponse(io.BytesIO):
    def __init__(self, data: bytes, status: int):
        super().__init__(data)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def test_descarga_reanuda_descomprime_y_borra(tmp_path, monkeypatch):
    engine = tmp_path / "imagenes"
    zipped = io.BytesIO()
    with zipfile.ZipFile(zipped, "w") as z:
        z.writestr("sd-server.exe", b"exe")
    files = {"https://x/sd.zip": zipped.getvalue(), **{f"https://x/{name}": name.encode() * 50
                                                        for name in image_setup.MODELS.values()}}
    downloads = [("sd/sd.zip", "https://x/sd.zip", len(files["https://x/sd.zip"]))] + [
        (f"modelos/{name}", f"https://x/{name}", len(files[f"https://x/{name}"])) for name in image_setup.MODELS.values()]
    asked = []

    def urlopen(request, timeout):
        start = int(request.get_header("Range", "bytes=0-")[6:-1])
        asked.append((request.full_url, start))
        return FakeResponse(files[request.full_url][start:], 206 if start else 200)

    monkeypatch.setattr(image_setup.urllib.request, "urlopen", urlopen)
    vae = image_setup.MODELS["--vae"]
    (engine / "modelos").mkdir(parents=True)
    (engine / "modelos" / f"{vae}.part").write_bytes(files[f"https://x/{vae}"][:10])  # una descarga cortada

    events = list(image_setup.install(engine, downloads))
    assert events[-1] == {"done": True} and events[-2]["percent"] == 100
    assert image_setup.available(engine) and not (engine / "sd" / "sd.zip").exists()  # el .zip, descomprimido y fuera
    assert (f"https://x/{vae}", 10) in asked  # siguió donde se quedó
    assert (engine / "modelos" / vae).read_bytes() == files[f"https://x/{vae}"]

    asked.clear()
    assert list(image_setup.install(engine, downloads)) == [{"done": True}] and asked == []  # ya estaba: nada que bajar

    image_setup.remove(engine)
    assert not image_setup.available(engine)


def test_descarga_incompleta_avisa_y_no_deja_el_archivo(tmp_path, monkeypatch):
    monkeypatch.setattr(image_setup.urllib.request, "urlopen", lambda request, timeout: FakeResponse(b"poco", 200))
    events = list(image_setup.install(tmp_path, [("modelos/m.gguf", "https://x/m", 100)]))
    assert "llegado incompleto" in events[-1]["error"] and not (tmp_path / "modelos" / "m.gguf").exists()


def test_todo_el_codigo_compila():  # web.py no lo importa ningún test: así un error de sintaxis no llega al .exe
    import compileall
    from pathlib import Path
    assert compileall.compile_dir(Path(image_setup.__file__).parent, quiet=1, force=True)
