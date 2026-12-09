"""Los hilos de la historia: lo que ha quedado pendiente (una promesa, una pregunta sin respuesta, una pista, una
deuda, un objeto que importa) para que el narrador lo retome y no se pierda entre turnos.

Python lleva la cuenta; la IA solo los nombra: el analista dice qué hilos nuevos se abren en un turno y cuáles se
cierran (por su número), y el narrador recibe unos pocos de los abiertos. Se guardan en hilos.md, que se puede leer y
editar a mano:

    # Hilos de la historia

    ## Abiertos
    - (Turno 3) Prometiste a Nela volver antes del alba.

    ## Cerrados
    - (Turno 9) Devolviste el anillo a Brenn.
"""
from pathlib import Path
from fabula.models import files

OPEN, CLOSED = "Abiertos", "Cerrados"
MAX_OPEN = 12        # si se abren más, el más antiguo se da por cerrado (se ha quedado atrás)
MAX_CLOSED = 30      # los cerrados solo se guardan para el panel
SENT = 4             # hilos abiertos que recibe el narrador en cada turno
NEW_PER_TURN = 2     # hilos nuevos que se aceptan de un turno (los modelos pequeños abren demasiados)
WORDS = 18


def load(path: Path) -> dict[str, list[str]]:
    """{"Abiertos": [...], "Cerrados": [...]}, cada hilo con su «(Turno N)» delante."""
    threads, current = {OPEN: [], CLOSED: []}, OPEN
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return threads
    for line in text.splitlines():
        if line.startswith("## "):
            current = CLOSED if line[3:].strip().lower().startswith("cerrad") else OPEN
        elif line.startswith("- ") and line[2:].strip():
            threads[current].append(line[2:].strip())
    return threads


def save(path: Path, threads: dict[str, list[str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Hilos de la historia", "", f"## {OPEN}"] + [f"- {t}" for t in threads[OPEN]]
    lines += ["", f"## {CLOSED}"] + [f"- {t}" for t in threads[CLOSED][-MAX_CLOSED:]]
    files.write_text(path, "\n".join(lines) + "\n")


def text_of(thread: str) -> str:
    """El hilo sin su «(Turno N)»."""
    return thread.partition(") ")[2] if thread.startswith("(Turno ") else thread


def _clean(text) -> str:
    words = " ".join(str(text).split()).strip(" «»\"'").split()
    if not words:
        return ""
    if len(words) > WORDS:
        return " ".join(words[:WORDS]).rstrip(".,;") + "…"
    text = " ".join(words).rstrip(",;")
    return text if text[-1] in ".!?…" else text + "."


def update(threads: dict[str, list[str]], new: list, closed: list, turn: int) -> list[str]:
    """Cierra los hilos con esos números (1 = el primero de los abiertos, como los vio el analista) y abre los
    nuevos que no estén ya. Devuelve los que se han cerrado."""
    numbers = {n for n in closed if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(threads[OPEN])}
    done = [t for i, t in enumerate(threads[OPEN], 1) if i in numbers]
    threads[OPEN] = [t for i, t in enumerate(threads[OPEN], 1) if i not in numbers]
    threads[CLOSED] += [f"(Turno {turn}) {text_of(t)}" for t in done]
    known = {text_of(t).lower().rstrip(".…") for t in threads[OPEN]}
    for text in [t for t in map(_clean, new or []) if t][:NEW_PER_TURN]:
        if text.lower().rstrip(".…") not in known:
            threads[OPEN].append(f"(Turno {turn}) {text}")
            known.add(text.lower().rstrip(".…"))
    while len(threads[OPEN]) > MAX_OPEN:  # el más antiguo se ha quedado atrás
        threads[CLOSED].append(threads[OPEN].pop(0))
    return [text_of(t) for t in done]


def for_analyst(threads: dict[str, list[str]]) -> str:
    """Los abiertos, numerados, para que el analista diga cuáles se cierran."""
    return "\n".join(f"{i}. {text_of(t)}" for i, t in enumerate(threads[OPEN], 1))


def narrator_line(threads: dict[str, list[str]], names: list[str] = (), scene: str = "") -> str:
    """Unos pocos hilos abiertos: los que más tocan a la escena (quien está, el tema, el lugar) y, a igualdad, los
    más antiguos."""
    from fabula.models.memory import score
    ranked = sorted(enumerate(threads[OPEN]), key=lambda it: (-score(it[1], scene, names), it[0]))
    picked = [t for _, t in ranked[:SENT]]
    if not picked:
        return ""
    return ("Hilos abiertos de la historia (no los olvides; retoma uno cuando encaje con lo que pasa, sin forzarlo): "
            + " ".join(text_of(t) for t in picked))


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.threads
    import tempfile
    t = {OPEN: [], CLOSED: []}
    assert update(t, ["Prometiste a Nela volver antes del alba", "¿Quién robó el mapa?", "Un tercero"], [], 3) == []
    assert len(t[OPEN]) == 2 and t[OPEN][0] == "(Turno 3) Prometiste a Nela volver antes del alba."
    update(t, ["¿Quién robó el mapa?"], [], 4)
    assert len(t[OPEN]) == 2  # repetido: no se abre otra vez
    assert update(t, [], [1, 7, True], 5) == ["Prometiste a Nela volver antes del alba."]
    assert t[CLOSED] == ["(Turno 5) Prometiste a Nela volver antes del alba."]
    assert narrator_line({OPEN: ["(Turno 1) Algo.", "(Turno 2) Deuda con Brenn."], CLOSED: []}, ["Brenn"]).endswith(
        "Deuda con Brenn. Algo.")
    with tempfile.TemporaryDirectory() as d:
        save(Path(d) / "hilos.md", t)
        assert load(Path(d) / "hilos.md") == t
    print("ok")
