"""Configuraciones guardadas: todo lo elegido para crear una partida, con un nombre, para empezar otra igual.
Antes (7 dic) había dos clases, «mundo» (el formulario) y «personaje» (Tu personaje), cada una en su paso; con el
creador nuevo (Tu historia → Tu personaje → Tu mundo, 10 dic) es una sola: {"historia", "personaje", "tirada"?},
que se guarda y se carga desde cualquier paso. Un fichero JSON por configuración, en DATA_DIR/configuraciones/.
Se guarda tal cual lo manda la página: la página sabe rellenarse con ello. Las de antes (en las carpetas «mundo» y
«personaje») ya no se ven (Miguel no guarda nada entre versiones)."""
import json
import re
from pathlib import Path
from fabula.models import files

KIND = "configuracion"  # lo que dice un fichero exportado: así se reconoce al importarlo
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

    def _path(self, name: str) -> Path:
        return self.folder / _file_name(name)

    def names(self) -> list[str]:
        """Las guardadas, por orden alfabético."""
        if not self.folder.is_dir():
            return []
        found = []
        for path in self.folder.glob("*.json"):
            try:
                found.append(json.loads(path.read_text(encoding="utf-8")).get("nombre") or path.stem)
            except (OSError, ValueError, AttributeError):
                continue  # un fichero roto o editado a mano no tumba la lista
        return sorted(found, key=str.casefold)

    def save(self, name: str, data: dict) -> None:
        path = self._path(name)
        text = json.dumps({"nombre": name.strip(), "datos": data}, ensure_ascii=False, indent=2)
        if len(text.encode()) > MAX_BYTES:
            raise ValueError("configuración demasiado grande")
        path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(path, text)

    def load(self, name: str) -> dict | None:
        try:
            return json.loads(self._path(name).read_text(encoding="utf-8")).get("datos")
        except (OSError, ValueError, AttributeError):
            return None

    def delete(self, name: str) -> bool:
        path = self._path(name)
        if not path.exists():
            return False
        path.unlink()
        return True


def export_folder() -> Path:
    """Dónde se dejan las configuraciones exportadas: Descargas, si existe (para pasarlas a otro ordenador o a
    un amigo); si no, la carpeta de inicio."""
    downloads = Path.home() / "Downloads"
    return downloads if downloads.is_dir() else Path.home()


def export(name: str, data: dict, folder: Path) -> Path:
    """Un fichero que se puede importar en otra Fábula: dice qué es, su nombre y lo guardado. Si ya hay uno con
    ese nombre, no lo pisa: añade (2), (3)…"""
    base = "Fabula - " + _file_name(name or "configuracion")[:-5]
    text = json.dumps({"fabula": KIND, "nombre": name.strip() or "Configuración", "datos": data}, ensure_ascii=False, indent=2)
    if len(text.encode()) > MAX_BYTES:
        raise ValueError("configuración demasiado grande")
    path, n = folder / (base + ".json"), 2
    while path.exists():
        path, n = folder / (base + " (" + str(n) + ").json"), n + 1
    folder.mkdir(parents=True, exist_ok=True)
    files.write_text(path, text)
    return path
