"""Configuraciones guardadas (Miguel, 7 dic): lo elegido en el formulario («mundo») o en «Tu personaje»
(«personaje»), con un nombre, para cargarlo en otra partida. Un fichero JSON por configuración, en
DATA_DIR/configuraciones/<tipo>/. Se guarda tal cual lo manda la página: la página sabe rellenarse con ello."""
import json
import re
from pathlib import Path
from fabula.models import files

KINDS = ("mundo", "personaje")
EXPORT_KINDS = KINDS + ("partida",)  # «partida»: mundo y personaje de una partida empezada, en un solo fichero
MAX_BYTES = 50_000  # una configuración son unas decenas de campos: más es un error


def _file_name(name: str) -> str:
    """El nombre que escribe el jugador, convertido en un nombre de fichero válido en Windows."""
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", name).strip().strip(".")
    if not clean:
        raise ValueError("nombre vacío")
    return clean[:60] + ".json"


class Presets:
    def __init__(self, folder: Path):
        self.folder = folder

    def _path(self, kind: str, name: str) -> Path:
        if kind not in KINDS:
            raise ValueError("tipo desconocido")
        return self.folder / kind / _file_name(name)

    def names(self, kind: str) -> list[str]:
        """Las guardadas de ese tipo, por orden alfabético."""
        if kind not in KINDS:
            raise ValueError("tipo desconocido")
        folder = self.folder / kind
        if not folder.is_dir():
            return []
        found = []
        for path in folder.glob("*.json"):
            try:
                found.append(json.loads(path.read_text(encoding="utf-8")).get("nombre") or path.stem)
            except (OSError, ValueError, AttributeError):
                continue  # un fichero roto o editado a mano no tumba la lista
        return sorted(found, key=str.casefold)

    def save(self, kind: str, name: str, data: dict) -> None:
        path = self._path(kind, name)
        text = json.dumps({"nombre": name.strip(), "datos": data}, ensure_ascii=False, indent=2)
        if len(text.encode()) > MAX_BYTES:
            raise ValueError("configuración demasiado grande")
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(path, text)

    def load(self, kind: str, name: str) -> dict | None:
        path = self._path(kind, name)
        try:
            return json.loads(path.read_text(encoding="utf-8")).get("datos")
        except (OSError, ValueError, AttributeError):
            return None

    def delete(self, kind: str, name: str) -> bool:
        path = self._path(kind, name)
        if not path.exists():
            return False
        path.unlink()
        return True


def export_folder() -> Path:
    """Dónde se dejan las configuraciones exportadas: Descargas, si existe (para pasarlas a otro ordenador o a
    un amigo); si no, la carpeta de inicio."""
    downloads = Path.home() / "Downloads"
    return downloads if downloads.is_dir() else Path.home()


def export(kind: str, name: str, data: dict, folder: Path) -> Path:
    """Un fichero que se puede importar en otra Fábula: dice de qué tipo es, su nombre y lo guardado. Si ya hay
    uno con ese nombre, no lo pisa: añade (2), (3)…"""
    if kind not in EXPORT_KINDS:
        raise ValueError("tipo desconocido")
    base = "Fabula " + kind + " - " + _file_name(name or kind)[:-5]
    text = json.dumps({"fabula": kind, "nombre": name.strip() or kind, "datos": data}, ensure_ascii=False, indent=2)
    if len(text.encode()) > MAX_BYTES:
        raise ValueError("configuración demasiado grande")
    path, n = folder / (base + ".json"), 2
    while path.exists():
        path, n = folder / (base + " (" + str(n) + ").json"), n + 1
    folder.mkdir(parents=True, exist_ok=True)
    files.write_text(path, text)
    return path
