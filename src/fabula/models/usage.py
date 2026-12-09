"""Lo que cuesta cada llamada a la IA, para medir con el modelo de verdad: segundos y tokens (lo que lee y lo que
escribe), por tipo de llamada. Se guardan las últimas KEPT de cada tipo en consumo.json, en la carpeta de la partida,
y la pestaña «Narrador» enseña la media."""
import json
import threading
from pathlib import Path
from fabula.models import files

KEPT = 20
_LOCK = threading.Lock()  # la revisión y el analista apuntan a la vez: que no se pisen
NAMES = {"narrador": "Narrador", "arbitro": "Árbitro", "juez": "Juez de hechos", "analista": "Analista", "revision": "Revisión del texto", "nota": "Nota al narrador",
         "resumen": "Resumen", "repaso": "Repaso entre partes", "parte": "Preparar lo que viene", "pista": "Pista"}


def load(path: Path) -> dict[str, list[dict]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def record(path: Path, kind: str, seconds: float, usage: dict | None) -> None:
    """Apunta una llamada. `usage`: {"contexto", "respuesta"} en tokens, si el cliente lo sabe."""
    with _LOCK:
        _record(path, kind, seconds, usage)


def _record(path: Path, kind: str, seconds: float, usage: dict | None) -> None:
    data = load(path)
    entry = {"segundos": round(seconds, 1)} | {k: v for k, v in (usage or {}).items()
                                                 if isinstance(v, (int, float)) and not isinstance(v, bool)}
    data[kind] = (data.get(kind, []) + [entry])[-KEPT:]
    files.write_text(path, json.dumps(data, ensure_ascii=False))


def view(path: Path) -> list[dict]:
    """La media de cada tipo, en el orden de NAMES: nombre, veces, segundos, contexto y respuesta (o None)."""
    rows = []
    for kind, entries in sorted(load(path).items(), key=lambda kv: list(NAMES).index(kv[0]) if kv[0] in NAMES else 99):
        def mean(key):
            values = [e[key] for e in entries if isinstance(e.get(key), (int, float))]
            return round(sum(values) / len(values), 1 if key == "segundos" else None) if values else None
        rows.append({"nombre": NAMES.get(kind, kind), "veces": len(entries), "segundos": mean("segundos"),
                     "contexto": mean("contexto"), "respuesta": mean("respuesta")})
    return rows
