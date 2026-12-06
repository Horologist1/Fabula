"""«Poner imagen»: el jugador usa su propio retrato para un personaje, sin IA de imágenes."""
from fabula.models.characters import Character
from tests.test_chat import ARIA, make

JPG = b"\xff\xd8\xff\xe0" + b"0" * 100


def game(tmp_path):
    controller, _ = make(tmp_path)
    conv = controller.create()
    story = controller.story(conv.id)
    story.save_setup(ARIA)
    story.characters.save(Character("Nela", "contrabandista", {}))
    return controller, conv.id, story


def test_pone_la_imagen_del_jugador_como_retrato(tmp_path):
    controller, cid, story = game(tmp_path)
    r = controller.set_portrait(cid, "nela", JPG)  # el nombre se encuentra sin mayúsculas
    assert r["retrato"].startswith(f"/conversations/{cid}/retratos/nela.png")
    assert (story.folder / "imagenes" / "nela.png").read_bytes() == JPG
    assert controller.set_portrait(cid, "Nela", b"\x89PNG" + b"1" * 10)["retrato"]  # sustituye a la anterior


def test_rechaza_lo_que_no_es_una_imagen_y_los_personajes_que_no_existen(tmp_path):
    controller, cid, story = game(tmp_path)
    assert "error" in controller.set_portrait(cid, "Nela", b"<script>")
    assert "error" in controller.set_portrait(cid, "Nela", b"\xff\xd8\xff" + b"0" * (9 * 1024 * 1024))
    assert controller.set_portrait(cid, "Nadie", JPG) is None
    assert not (story.folder / "imagenes" / "nela.png").exists()


def test_la_protagonista_tambien_tiene_retrato_propio(tmp_path):
    controller, cid, story = game(tmp_path)
    r = controller.set_portrait(cid, "Aria", JPG)  # la protagonista no tiene ficha: va en su propio archivo
    assert "/retratos/protagonista.png" in r["retrato"]
    assert (story.folder / "imagenes" / "protagonista.png").read_bytes() == JPG
    assert "/retratos/protagonista.png" in controller.sheets(cid)["protagonista"]["retrato"]
    assert controller.sheets(cid)["protagonista"]["pintor"] is False


def test_la_ia_pinta_a_la_protagonista_con_su_aspecto(tmp_path):
    jobs = []

    def painter(batch):
        jobs.extend(batch)
        for path, _, _ in batch:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(JPG)

    controller, cid, story = game(tmp_path)
    controller.painter = painter
    r = controller.repaint_portrait(cid, "Aria")
    assert "/retratos/protagonista.png" in r["retrato"]
    path, prompt, _ = jobs[0]
    assert path.name == "protagonista.png" and "pelo rapado" in prompt and "The character is a woman" in prompt
