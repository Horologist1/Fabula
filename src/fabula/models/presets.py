"""Configuraciones guardadas (Miguel, 7 dic): lo elegido en el formulario («mundo») o en «Tu personaje»
(«personaje»), con un nombre, para cargarlo en otra partida. Un fichero JSON por configuración, en
DATA_DIR/configuraciones/<tipo>/. Se guarda tal cual lo manda la página: la página sabe rellenarse con ello."""
import json
import re
from pathlib import Path

KINDS = ("mundo", "personaje")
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
        path.write_text(text, encoding="utf-8")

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
