"""La memoria de la partida, por prioridades, y el Diario donde el jugador la ve y la corrige.

Tres niveles:
- **Siempre presente:** lo que el jugador fija en el Diario (o escribe él). Llega al narrador en cada turno.
- **Cuando venga al caso:** hilos abiertos, momentos clave de la crónica, resúmenes antiguos y recuerdos de los
  personajes. Solo llegan si la escena los toca: sale esa persona, ese lugar o ese tema (`relevant`).
- **Archivo:** lo que el jugador archiva y lo ya resuelto. No se envía; se ve en el Diario y se puede recuperar.

Lo fijado y lo archivado se guardan en diario.md, que también se puede editar a mano:

    # Diario

    ## Siempre presente
    - Nela es mi hermana, aunque ella no lo sabe.

    ## Archivo
    - (Turno 4) Compraste pan en el mercado.
"""
import re
from pathlib import Path
from fabula.models import files

ALWAYS, ARCHIVE = "Siempre presente", "Archivo"
ALWAYS_MAX = 8        # lo fijado que recibe el narrador
WORDS = 30            # largo máximo de lo que se fija o se corrige
MIN_SCORE = 2         # parecido mínimo con la escena para que algo «venga al caso»
# palabras de cuatro letras o más que no dicen nada del tema de una escena
STOP = {"para", "pero", "como", "desde", "hasta", "sobre", "entre", "porque", "cuando", "donde", "este", "esta",
        "esto", "estos", "estas", "aquel", "aquella", "otro", "otra", "otros", "otras", "todo", "toda", "todos",
        "todas", "algo", "alguien", "nada", "nadie", "mismo", "misma", "muy", "más", "menos", "tiene", "tienes",
        "tengo", "hace", "haces", "hacer", "puede", "puedes", "quiere", "quieres", "sigue", "sigues", "ahora",
        "antes", "después", "luego", "también", "tras", "sin", "contigo", "conmigo", "turno", "eres", "están",
        "estás", "estaba", "había", "habías", "será", "sido", "ella", "ellos", "ellas", "suyo", "suya", "tuyo", "tuya"}


def load(path: Path) -> dict[str, list[str]]:
    diary, current = {ALWAYS: [], ARCHIVE: []}, ALWAYS
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return diary
    for line in text.splitlines():
        if line.startswith("## "):
            current = ARCHIVE if line[3:].strip().lower().startswith("archiv") else ALWAYS
        elif line.startswith("- ") and line[2:].strip():
            diary[current].append(line[2:].strip())
    return diary


def save(path: Path, diary: dict[str, list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Diario", "", f"## {ALWAYS}"] + [f"- {t}" for t in diary[ALWAYS]]
    lines += ["", f"## {ARCHIVE}"] + [f"- {t}" for t in diary[ARCHIVE]]
    files.write_text(path, "\n".join(lines) + "\n")


def clean(text) -> str:
    """Una línea, sin saltos ni guiones al principio (rompería el .md), y no muy larga."""
    words = " ".join(str(text).split()).lstrip("-#* ").split()
    return " ".join(words[:WORDS]) + ("…" if len(words) > WORDS else "")


def without_turn(text: str) -> str:
    """«(Turno 4) Compraste pan» → «Compraste pan»."""
    return text.partition(") ")[2] if text.startswith("(Turno ") else text


def turn_of(text: str) -> int | None:
    number = text[7:].partition(")")[0] if text.startswith("(Turno ") else ""
    return int(number) if number.isdigit() else None


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"\w{4,}", text.lower()) if w not in STOP}


def score(item: str, scene: str, names: list[str] = ()) -> int:
    """Cuánto toca `item` a la escena: cada nombre de los presentes que sale, 3; cada palabra en común, 1."""
    low = item.lower()
    return 3 * sum(1 for n in names if n and n.lower() in low) + len(_words(item) & _words(scene))


def relevant(items: list[str], scene: str, names: list[str] = (), n: int = 2) -> list[str]:
    """Los `n` que más tocan a la escena (como mínimo MIN_SCORE), en su orden original."""
    ranked = sorted(((score(it, scene, names), i) for i, it in enumerate(items)), reverse=True)
    picked = sorted(i for s, i in ranked[:n] if s >= MIN_SCORE)
    return [items[i] for i in picked]


def always_line(diary: dict[str, list[str]]) -> str:
    fixed = diary[ALWAYS][:ALWAYS_MAX]
    if not fixed:
        return ""
    return "Siempre presente (el jugador lo ha fijado: tenlo en cuenta en todo momento): " + " ".join(
        t if t[-1:] in ".!?…" else t + "." for t in map(without_turn, fixed))


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.memory
    import tempfile
    assert relevant(["(Turno 2) Mira te regaló un anillo.", "(Turno 3) Compraste pan."], "Hablo con Mira del anillo",
                    ["Mira"]) == ["(Turno 2) Mira te regaló un anillo."]
    assert relevant(["Compraste pan."], "Voy al puerto") == []
    assert clean("- uno\n dos") == "uno dos" and without_turn("(Turno 4) Pan") == "Pan" and turn_of("(Turno 12) x") == 12
    d = {ALWAYS: ["Nela es mi hermana"], ARCHIVE: ["(Turno 4) Pan."]}
    assert always_line(d).endswith("Nela es mi hermana.")
    with tempfile.TemporaryDirectory() as tmp:
        save(Path(tmp) / "diario.md", d)
        assert load(Path(tmp) / "diario.md") == d
    print("ok")
