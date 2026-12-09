"""Nombres ya usados en otras partidas (mundos, rostros, lugares y personajes), para no repetirlos.

Gemma tiende a repetir los mismos nombres de una partida a otra («Vultum», «Varkas»...). Al crear un mundo
se le pasan los más recientes como prohibidos. Se guarda en un JSON junto a las partidas.
"""
import json
from pathlib import Path
from fabula.models import files

KEEP = 300   # nombres guardados
SENT = 80    # los más recientes que se le pasan al crear un mundo (~150 tokens)


class UsedNames:
    def __init__(self, path: Path):
        self.path = path

    def all(self) -> list[str]:
        try:
            names = json.loads(self.path.read_text(encoding="utf-8"))
            return [n for n in names if isinstance(n, str)]
        except (OSError, ValueError):
            return []

    def recent(self, n: int = SENT) -> list[str]:
        return self.all()[-n:]

    def add(self, *names: str) -> None:
        """Apunta nombres nuevos (sin repetir, sin distinguir mayúsculas); los vuelve a poner al final si ya estaban."""
        new = [" ".join(n.split()) for n in names if n and n.strip()]
        if not new:
            return
        unique = {}
        for name in new:  # sin distinguir mayúsculas: se queda la primera forma escrita
            unique.setdefault(name.lower(), name)
        kept = [n for n in self.all() if n.lower() not in unique] + list(unique.values())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(self.path, json.dumps(kept[-KEEP:], ensure_ascii=False, indent=0))
