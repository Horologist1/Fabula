"""Las decisiones del protagonista: lo que elige con un coste (perdonar, traicionar, prometer, elegir bando, mentir,
sacrificar algo) no se queda en ese turno. Vuelve unos turnos después, a favor o en contra según una carta.

- El analista dice si en el turno hubo una decisión así (una frase). Python la guarda con su carta de Visión (del
  derecho, vuelve a favor; invertida, se cobra un precio) y el turno en que volverá: entre ECHO_MIN y ECHO_MAX turnos
  después. La IA no decide ni cuándo ni cómo sale: solo lo narra (PLAN.md, principio 1).
- Como mucho vuelve una por turno, y no en el prólogo ni en los grandes momentos (que ya traen lo suyo).
- Se guardan en estado.json («decisiones») y se ven en el panel. Los grandes momentos, las partes y «Otra aventura»
  las reciben para que la historia las tenga en cuenta.
"""
import random

from fabula.models.tarot import draw_vision, label

ECHO_MIN, ECHO_MAX = 3, 6
KEPT = 20          # las más antiguas se olvidan (ya volvieron)
WORDS = 16


def _clean(text) -> str:
    words = " ".join(str(text).split()).strip(" «»\"'").split()
    if not words:
        return ""
    text = " ".join(words[:WORDS]).rstrip(".,;") + ("…" if len(words) > WORDS else "")
    return text


def add(decisions: list[dict], text, turn: int, decks: dict, rng: random.Random) -> dict | None:
    """Apunta una decisión con su carta y el turno en que volverá. None si no hay texto o ya estaba."""
    text = _clean(text)
    if not text or any(d["texto"].lower() == text.lower() for d in decisions):
        return None
    entry = {"texto": text, "turno": turn, "vuelve": turn + rng.randint(ECHO_MIN, ECHO_MAX), "vuelto": False}
    entry |= draw_vision(decks, rng)
    decisions.append(entry)
    del decisions[:-KEPT]
    return entry


def due(decisions: list[dict], turn: int) -> dict | None:
    """La decisión que vuelve en este turno (la más antigua de las que ya tocan), o None."""
    return next((d for d in decisions if not d["vuelto"] and d["vuelve"] <= turn), None)


def narrator_line(entry: dict, tone: str = "") -> str:
    """`tone`: cómo suele volver en esta trama (su «eco» en plots.py: en la intriga, como un favor que te cobran)."""
    way = ("a favor: algo bueno llega por ello (alguien lo recuerda, una puerta se abre)" if not entry["invertida"]
           else "en contra: se cobra un precio (alguien se venga, algo se tuerce, una mentira se descubre)")
    # solo a favor o en contra: el significado de la carta lo pone la del paso (una sola carta tiñe cada turno)
    how = f" En esta historia suele volver {tone.rstrip('.')}." if tone else ""
    return (f"Este turno vuelve una decisión que tomó el protagonista: «{entry['texto']}»; vuelve {way}. Que se note que viene de aquello, ligado "
            f"al tema de la escena si se puede.{how}")


def reveal_line(entry: dict) -> str:
    """Lo que ve el jugador en el chat cuando vuelve."""
    return f"**Vuelve tu decisión** · {entry['texto']} · {label(entry['carta'], entry['invertida'])}"


def story_line(decisions: list[dict]) -> str:
    """Para los grandes momentos y «Otra aventura»: las decisiones que ha tomado, en una línea."""
    if not decisions:
        return ""
    return "Decisiones del protagonista (que pesen en lo que viene): " + "; ".join(d["texto"] for d in decisions[-6:]) + "."


def panel(decisions: list[dict]) -> list[str]:
    """Para el panel: las más recientes primero; las que ya volvieron, con cómo."""
    rows = []
    for d in reversed(decisions):
        if d["vuelto"]:
            rows.append(f"{d['texto']} (volvió {'en contra' if d['invertida'] else 'a favor'})")
        else:
            rows.append(d["texto"])
    return rows


if __name__ == "__main__":  # comprobación rápida: python -m fabula.models.decisions
    from fabula.models.tarot import new_decks
    rng = random.Random(1)
    decks, ds = new_decks(rng), []
    e = add(ds, "Perdonaste a Brenn aunque te había robado.", 4, decks, rng)
    assert e and ECHO_MIN + 4 <= e["vuelve"] <= ECHO_MAX + 4 and "carta" in e
    assert add(ds, "perdonaste a Brenn aunque te había robado", 5, decks, rng) is None and add(ds, "", 5, decks, rng) is None
    assert due(ds, 4) is None and due(ds, e["vuelve"]) is e
    assert "Perdonaste a Brenn" in narrator_line(e) and "Vuelve tu decisión" in reveal_line(e)
    e["vuelto"] = True
    assert due(ds, 99) is None and panel(ds)[0].endswith("robado (volvió " + ("en contra)" if e["invertida"] else "a favor)"))
    print("ok")
