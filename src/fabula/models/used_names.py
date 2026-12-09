"""Nombres ya usados en otras partidas (mundos, rostros, lugares y personajes), para no repetirlos.

Gemma tiende a repetir los mismos nombres de una partida a otra («Vultum», «Varkas»...). Al crear un mundo
se le pasan los más recientes como prohibidos. Se guarda en un JSON junto a las partidas.
"""
import json
import re
from pathlib import Path
from fabula.models import files

KEEP = 300   # nombres guardados
SENT = 80    # los más recientes que se le pasan al crear un mundo (~150 tokens)


def _clean(name: str) -> str:
    """El nombre tal cual se apunta, o "" si no es un nombre (Miguel, 9 dic: se colaban «hombre corpulento», «Guardia 1»,
    «El dueño del taller» o «Isabella Santos (Latinoamericana)»): sin lo de entre paréntesis, y fuera lo que empieza en
    minúscula, un artículo seguido de minúscula o una palabra con un número (gente numerada por el narrador)."""
    name = " ".join(re.sub(r"\s*\([^)]*\)", "", name).split()).strip(" .,;:")
    if not name or not name[0].isupper() or re.fullmatch(r"[^\W\d_]+ \d+", name):
        return ""
    if re.match(r"(El|La|Los|Las|Un|Una) [a-záéíóúñü]", name):
        return ""
    return name


class UsedNames:
    def __init__(self, path: Path):
        self.path = path

    def all(self) -> list[str]:
        try:
            names = json.loads(self.path.read_text(encoding="utf-8"))
            return [c for c in (_clean(n) for n in names if isinstance(n, str)) if c]  # también los viejos
        except (OSError, ValueError):
            return []

    def recent(self, n: int = SENT) -> list[str]:
        return self.all()[-n:]

    def add(self, *names: str) -> None:
        """Apunta nombres nuevos (sin repetir, sin distinguir mayúsculas); los vuelve a poner al final si ya estaban."""
        new = [n for n in (_clean(n) for n in names if n) if n]
        if not new:
            return
        unique = {}
        for name in new:  # sin distinguir mayúsculas: se queda la primera forma escrita
            unique.setdefault(name.lower(), name)
        kept = [n for n in self.all() if n.lower() not in unique] + list(unique.values())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        files.write_text(self.path, json.dumps(kept[-KEEP:], ensure_ascii=False, indent=0))
