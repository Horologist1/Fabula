"""Encuentra, arranca o instala Ollama en Windows.

ponytail: instala con winget (incluido en Windows 10/11), que descarga el instalador oficial
y comprueba su firma; empaquetar OllamaSetup.exe dentro de Fábula solo si hace falta instalar sin internet.
"""
import os
import shutil
import subprocess
from pathlib import Path

WINGET_ID = "Ollama.Ollama"


def find_ollama() -> str | None:
    """Ruta a ollama.exe, o None si no está instalado. Recién instalado aún no está en el PATH, por eso se mira la ruta por defecto."""
    default = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    return shutil.which("ollama") or (str(default) if default.is_file() else None)


# llamadas a la vez que atiende Ollama (auditoría de velocidad, 9 dic): con dos, la revisión y el analista se hacen
# juntas tras cada turno. Gasta algo más de memoria de la tarjeta; quien ya lo tenga puesto en Windows manda
PARALLEL = "2"


def start(exe: str) -> None:
    """Arranca el servidor de Ollama en segundo plano, sin ventana. Sigue vivo aunque se cierre Fábula."""
    flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
    env = os.environ | {"OLLAMA_NUM_PARALLEL": os.environ.get("OLLAMA_NUM_PARALLEL") or PARALLEL}
    subprocess.Popen([exe, "serve"], creationflags=flags, env=env,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def ram_gb() -> float | None:
    """La memoria RAM total del ordenador en GB, o None si no se puede saber (solo Windows)."""
    if os.name != "nt":
        return None
    import ctypes

    class Status(ctypes.Structure):  # MEMORYSTATUSEX
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                    ("avail", ctypes.c_ulonglong), ("page_total", ctypes.c_ulonglong),
                    ("page_avail", ctypes.c_ulonglong), ("virtual_total", ctypes.c_ulonglong),
                    ("virtual_avail", ctypes.c_ulonglong), ("extended", ctypes.c_ulonglong)]

    status = Status(length=ctypes.sizeof(Status))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        return None
    return status.total / 1024 ** 3


def gpu_memory_gb() -> float | None:
    """Memoria de la tarjeta gráfica NVIDIA en GB, o None si no hay o no se puede saber."""
    # ponytail: solo NVIDIA (nvidia-smi); con AMD/Intel se recomienda el modelo ligero
    if not shutil.which("nvidia-smi"):
        return None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=5,
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        return max(int(line) for line in out.stdout.split()) / 1024
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def install() -> bool:
    """Instala Ollama con winget. Devuelve False si winget no existe o la instalación falla."""
    if not shutil.which("winget"):
        return False
    result = subprocess.run(["winget", "install", "--id", WINGET_ID, "-e",
                             "--accept-source-agreements", "--accept-package-agreements"])
    return result.returncode == 0
