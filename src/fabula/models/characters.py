"""Fichas de personajes: un .md por personaje, legible y editable a mano.

    # Mira
    Posadera de El Cuervo. Sabe todos los rumores.

    ## Pensamientos          (el más reciente arriba)
    - (+) «Ha vuelto. No pensaba que volvería.»

    ## Recuerdos             (en orden: el más antiguo arriba)
    - (Turno 12) Le regalaste un anillo de plata — «Nadie me había dado nada así.»

    ## Quiere
    Vender la posada y marcharse al sur.

Cualquier otra sección (## Lo que sea) se conserva tal cual: así se pueden añadir notas a mano.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from fabula.models import files

THOUGHTS_KEEP = 20   # pensamientos guardados por personaje
THOUGHTS_SENT = 1    # los que se le recuerdan al narrador
MEMORIES_KEEP = 8    # recuerdos guardados por personaje
MEMORIES_SENT = 2    # los que se le recuerdan al narrador
THOUGHTS, MEMORIES, WANTS = "Pensamientos", "Recuerdos", "Quiere"
ROLE, HIDES, CLASH = "Papel", "Oculta", "Choca contigo"  # rostros e interés romántico, creados con el mundo
PRONOUNS = "Pronombres"  # si se eligieron (el interés romántico): el narrador concuerda el género con ellos
LOOKS = "Aspecto"    # lo físico (cuerpo, ropa, un rasgo); la descripción de arriba es quién es y su carácter
SEEMS = "Aparenta"   # la fachada: lo que muestra a los demás (lo que siente y oculta va en Contigo y Oculta)
# cómo habla (Miguel, 7 dic): el narrador lo ve solo mientras está en escena (card). «Frase» (una suya de ejemplo) ya
# no se pide ni se enseña: daba frases con aire de refrán; se queda el nombre por las fichas que ya la tienen
VOICE, SAMPLE = "Habla", "Frase"
PROFILE = "Perfil"   # secundarios: su figura del tarot («Reina de Espadas»), ver cast.py
COMPASS = "Brújula"  # lo que aprueba y lo que no soporta: juzga tus actos con ella (rostros; ver facts.py)
FEELINGS = "Contigo"  # sentimientos hacia el protagonista, del 0 al 10 (ver feelings.py)
# quién es, en corto, para el globo de su nombre en el relato (Miguel: contexto, no manías): su oficio y qué es para ti.
# Solo para la página: el narrador no lo recibe (ya tiene la descripción y el papel)
JOB, FOR_YOU = "Oficio", "Para ti"


def slug(name: str) -> str:
    """«Lady Mírá» → «lady-mira»: nombre de archivo y forma de comparar nombres."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name).strip("-")


def same_person(a: str, b: str) -> bool:
    """«Mira» y «Lady Mira» son la misma persona: un nombre contiene al otro como palabras completas."""
    sa, sb = f"-{slug(a)}-", f"-{slug(b)}-"
    return len(sa) > 2 and len(sb) > 2 and (sa in sb or sb in sa)


def mentioned(name: str, text: str) -> bool:
    return f"-{slug(name)}-" in f"-{slug(text)}-"


def _words(text: str) -> set[str]:
    return set(re.findall(r"\w{4,}", text.lower()))


@dataclass
class Character:
    name: str
    description: str = ""
    sections: dict[str, str] = field(default_factory=lambda: {THOUGHTS: "", MEMORIES: "", WANTS: ""})
    path: Path | None = field(default=None, compare=False)  # su archivo, aunque se cambie el nombre a mano

    @classmethod
    def parse(cls, text: str, path: Path | None = None) -> "Character":
        name, description, sections, current = "", [], {}, None
        for line in text.splitlines():
            if line.startswith("# ") and not name and current is None:
                name = line[2:].strip()
            elif line.startswith("## "):
                current = line[3:].strip()
                sections[current] = []
            else:
                (sections[current] if current else description).append(line)
        name = name or (path.stem if path else "")
        return cls(name, "\n".join(description).strip(),
                   {title: "\n".join(lines).strip() for title, lines in sections.items()}, path)

    def render(self) -> str:
        parts = [f"# {self.name}"] + ([self.description] if self.description else [])
        parts += [f"## {title}\n{body}".rstrip() for title, body in self.sections.items()]
        return "\n\n".join(parts) + "\n"

    # --- listas con guiones dentro de una sección ---

    def _items(self, section: str) -> list[str]:
        return [line[2:].strip() for line in self.sections.get(section, "").splitlines() if line.startswith("- ")]

    def _set_items(self, section: str, items: list[str]) -> None:
        self.sections[section] = "\n".join(f"- {item}" for item in items)

    @property
    def thoughts(self) -> list[str]:
        return self._items(THOUGHTS)

    @property
    def memories(self) -> list[str]:
        return self._items(MEMORIES)

    @property
    def feelings(self) -> dict[str, float]:
        """«- afinidad: 4.5» → {"afinidad": 4.5}. Lo que no sea un número se ignora (por si se edita a mano mal)."""
        out = {}
        for item in self._items(FEELINGS):
            name, _, value = item.partition(":")
            try:
                out[name.strip().lower()] = float(value.strip().replace(",", "."))
            except ValueError:
                continue
        return out

    def set_feelings(self, feelings: dict[str, float]) -> None:
        self._set_items(FEELINGS, [f"{name}: {value:g}" for name, value in feelings.items()])

    def add_thought(self, tone: str, text: str) -> None:
        self._set_items(THOUGHTS, [f"({tone}) «{text}»"] + self.thoughts[:THOUGHTS_KEEP - 1])

    def add_memory(self, text: str) -> bool:
        """Guarda un recuerdo, salvo que diga casi lo mismo que otro (gastaría tokens sin aportar).
        Devuelve False si no se guardó."""
        new = _words(text)
        if any(len(new & old) >= 0.7 * min(len(new), len(old)) for old in map(_words, self.memories) if old and new):
            return False
        # ponytail: se olvida el más antiguo; LW olvidaba el que menos sale en escena, si se echa de menos
        self._set_items(MEMORIES, (self.memories + [text])[-MEMORIES_KEEP:])
        return True

    def relevant_memories(self, scene: str, n: int = MEMORIES_SENT) -> list[str]:
        """Los recuerdos que más palabras comparten con la escena (por antiguos que sean); a igualdad, los recientes."""
        words = _words(scene)
        ranked = sorted(enumerate(self.memories), key=lambda im: (len(words & _words(im[1])), im[0]), reverse=True)
        return [memory for _, memory in sorted(ranked[:n])]  # en orden cronológico

    # --- lo que ve el narrador ---

    def card(self, scene: str, feelings_text: str = "") -> str:
        """Ficha resumida para un personaje en escena. `feelings_text`: lo que siente, ya en palabras."""
        lines = [f"### {self.name}"] + ([self.description] if self.description else [])
        # los pronombres no van aquí: el narrador los recibe todos juntos en «Género fijo» (TurnPrompt._scene_message)
        for section, label in ((ROLE, "Papel"), (LOOKS, "Aspecto"), (SEEMS, "Aparenta"), (WANTS, "Quiere"), (HIDES, "Oculta"),
                               (CLASH, "Choca contigo"), (COMPASS, "Brújula")):
            if self.sections.get(section):
                lines.append(f"{label}: {self.sections[section]}")
        if self.sections.get(PROFILE):  # la figura, en palabras (cast.py): el narrador no ve la carta
            from fabula.models.cast import profile
            if text := profile(self.sections[PROFILE]):
                lines.append(f"Perfil: {text}")
        if voice := self.voice():
            lines.append(f"Habla: {voice}")
        if feelings_text:
            lines.append(feelings_text)
        lines += [f"Ha pensado: {t}" for t in self.thoughts[:THOUGHTS_SENT]]
        lines += [f"Recuerda: {m}" for m in self.relevant_memories(scene)]
        return "\n".join(lines)

    def voice(self) -> str:
        """Cómo habla: lo de su ficha o, si no tiene (secundarios de partidas viejas), lo de su figura del tarot."""
        if self.sections.get(VOICE):
            return self.sections[VOICE]
        from fabula.models.cast import voice
        return voice(self.sections.get(PROFILE, ""))

    def line(self) -> str:
        """Una línea para un personaje fuera de escena."""
        first = self.description.splitlines()[0] if self.description else ""
        tags = [self.sections[ROLE]] if self.sections.get(ROLE) else []  # el género va aparte, en «Género fijo»
        role = f" ({'; '.join(tags)})" if tags else ""
        return f"- {self.name}{role}" + (f": {first}" if first else "")


class CharacterBook:
    """La carpeta personajes/ de una partida."""

    def __init__(self, folder: Path):
        self.folder = folder

    def all(self) -> list[Character]:
        if not self.folder.is_dir():
            return []
        return [Character.parse(p.read_text(encoding="utf-8"), p) for p in sorted(self.folder.glob("*.md"))]

    @staticmethod
    def find(name: str, characters: list[Character]) -> Character | None:
        exact = next((c for c in characters if slug(c.name) == slug(name)), None)
        return exact or next((c for c in characters if same_person(c.name, name)), None)

    def clear(self) -> None:
        """Borra todas las fichas (al crear otro mundo antes de empezar la historia)."""
        for path in self.folder.glob("*.md") if self.folder.is_dir() else []:
            path.unlink()

    def save(self, character: Character) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        character.path = character.path or self.folder / f"{slug(character.name) or 'personaje'}.md"
        files.write_text(character.path, character.render())
