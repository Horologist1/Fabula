"""La carpeta de una partida:

    partidas/<id>/
        historia.md       género y protagonista, elegidos al empezar (se pueden editar)
        personajes/*.md   una ficha por personaje (ver characters.py)
        cronica.md        lo importante que ha pasado, una línea por momento
        estado.json       lo que Python necesita recordar entre turnos (no hace falta tocarlo)
"""
import json
import shutil
from pathlib import Path

from fabula.models.characters import CharacterBook

# clave interna → cómo se escribe en historia.md
SETUP_LABELS = {"genero": "Género", "nombre": "Nombre", "pronombres": "Pronombres", "quien": "Quién es"}


class Story:
    def __init__(self, folder: Path):
        self.folder = folder
        self.characters = CharacterBook(folder / "personajes")
        self.state_path = folder / "estado.json"
        self.chronicle_path = folder / "cronica.md"
        self.setup_path = folder / "historia.md"

    def save_setup(self, setup: dict) -> None:
        """Guarda el género y el protagonista en historia.md, en líneas «Etiqueta: valor»."""
        self.folder.mkdir(parents=True, exist_ok=True)
        line = lambda key: f"{SETUP_LABELS[key]}: {' '.join(str(setup.get(key, '')).split())}"
        self.setup_path.write_text(
            f"# Historia\n\n{line('genero')}\n\n## Protagonista (el jugador)\n\n"
            + "\n".join(line(k) for k in ("nombre", "pronombres", "quien")) + "\n", encoding="utf-8")

    def load_setup(self) -> dict | None:
        """El género y el protagonista, o None en partidas sin historia.md (o si se borró)."""
        try:
            text = self.setup_path.read_text(encoding="utf-8")
        except OSError:
            return None
        by_label = {label.lower(): key for key, label in SETUP_LABELS.items()}
        setup = {key: "" for key in SETUP_LABELS}
        for line in text.splitlines():
            label, _, value = line.partition(":")
            if label.strip().lower() in by_label:
                setup[by_label[label.strip().lower()]] = value.strip()
        return setup

    def load_state(self) -> dict:
        try:
            return json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):  # partida nueva o archivo dañado: empezar de cero
            return {}

    def save_state(self, state: dict) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")

    def add_chronicle(self, line: str) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        new = not self.chronicle_path.exists()
        with self.chronicle_path.open("a", encoding="utf-8") as f:
            f.write(("# Crónica\n\n" if new else "") + f"- {line}\n")

    def delete(self) -> None:
        shutil.rmtree(self.folder, ignore_errors=True)
