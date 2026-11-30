"""El motor de imágenes: sd-server (stable-diffusion.cpp) con Z-Image Turbo, instalado en <datos>/imagenes/.

Como Ollama, va aparte del .exe. De momento se instala a mano (ver NOTAS_DEV.md); más adelante, Fábula lo
descargará pidiendo permiso. Gemma y el modelo de imagen no caben a la vez en 12 GB de tarjeta: el motor solo se
arranca para pintar una tanda de retratos y se para al terminar.
"""
import os
import re
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

from fabula import config

ENGINE_DIR = config.DATA_DIR / "imagenes"
SERVER = ENGINE_DIR / "sd" / "sd-server.exe"
MODELS = {"--diffusion-model": "z_image_turbo-Q4_K.gguf", "--llm": "Qwen3-4B-Instruct-2507-Q4_K_M.gguf",
          "--vae": "ae.safetensors"}
PORT = 7861
START_TIMEOUT = 120  # segundos para que el servidor diga que escucha


def available() -> bool:
    return SERVER.exists() and all((ENGINE_DIR / "modelos" / name).exists() for name in MODELS.values())


class ImageEngine:
    """`with ImageEngine() as url:` arranca sd-server y lo para al salir. En equipos con una tarjeta integrada y otra
    dedicada (Vulkan las ve las dos), se queda con la dedicada: con la integrada, cada retrato tardaría minutos."""

    def __init__(self):
        self.process: subprocess.Popen | None = None
        self.lines: list[str] = []

    def __enter__(self) -> str:
        devices = self._start(None)
        integrated_first = devices and "uma: 1" in devices[0][1]
        dedicated = next((index for index, info in devices if "uma: 0" in info), None)
        if integrated_first and dedicated is not None:  # se reinicia viendo solo la dedicada
            self.__exit__()
            self._start(dedicated)
        return f"http://127.0.0.1:{PORT}"

    def __exit__(self, *exc) -> None:
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(10)
            except subprocess.TimeoutExpired:
                self.process.kill()
        self.process = None

    def _start(self, device: str | None) -> list[tuple[str, str]]:
        """Arranca el servidor y espera a que escuche. Devuelve las tarjetas que ve: [(índice, descripción)]."""
        args = [str(SERVER), "--listen-port", str(PORT), "--cfg-scale", "1.0"]
        for flag, name in MODELS.items():
            args += [flag, str(ENGINE_DIR / "modelos" / name)]
        env = dict(os.environ) | ({"GGML_VK_VISIBLE_DEVICES": device} if device is not None else {})
        self.lines = []
        self.process = subprocess.Popen(args, cwd=SERVER.parent, env=env, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, errors="replace",
                                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        ready = threading.Event()
        threading.Thread(target=self._read, args=(ready,), daemon=True).start()  # vaciar la salida: si no, se bloquea
        if not ready.wait(START_TIMEOUT):
            self.__exit__()
            raise OSError("el motor de imágenes no ha arrancado:\n" + "\n".join(self.lines[-5:]))
        self._wait_http()
        return [(m[1], m[2]) for line in self.lines if (m := re.search(r"ggml_vulkan: (\d+) = (.*)", line))]

    def _read(self, ready: threading.Event) -> None:
        for line in self.process.stdout:
            self.lines.append(line.rstrip())
            del self.lines[:-200]
            if "listening on" in line:
                ready.set()
        ready.set()  # se ha cerrado: que no espere en balde

    def _wait_http(self) -> None:
        for _ in range(50):
            if self.process.poll() is not None:
                raise OSError("el motor de imágenes se ha cerrado:\n" + "\n".join(self.lines[-5:]))
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{PORT}/sdapi/v1/sd-models", timeout=2)
                return
            except OSError:
                time.sleep(0.2)
        raise OSError("el motor de imágenes no responde")


def paint(jobs: list[tuple[Path, str, int]]) -> list[Path]:
    """Pinta una tanda de retratos: [(dónde guardarlo, prompt, semilla)]. Devuelve los que ha pintado."""
    from fabula.models.portraits import ImageClient  # aquí: así importar este módulo no carga nada más
    done = []
    with ImageEngine() as url:
        client = ImageClient(url)
        for path, text, seed_value in jobs:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(client.generate(text, seed_value))
            done.append(path)
    return done
