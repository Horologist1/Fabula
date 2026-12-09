"""Preferencias del usuario guardadas en un JSON (por ahora, solo el modelo elegido)."""
import json
from pathlib import Path
from fabula.models import files


class Settings:
    def __init__(self, path: Path):
        self.path = path
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # no existe todavía o está dañado: empezar de cero
            self.data = {}

    def get(self, key: str, default=None):
        return self.data.get(key, default)

    def set(self, key: str, value) -> None:
        self.data[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(self.path, json.dumps(self.data, indent=2, ensure_ascii=False))
