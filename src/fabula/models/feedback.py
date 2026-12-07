"""Valoraciones del jugador: un pulgar (arriba o abajo) con nota en cada turno y una valoración breve al final de la
partida. Se guardan en un archivo JSONL (una línea por valoración, la última de cada turno es la que vale) para
compararlas entre versiones junto a los informes de las tandas de prueba (bench.py)."""
import json
import threading
from datetime import datetime
from pathlib import Path

VOTES = ("+", "-", "")  # «» quita el voto


class Feedback:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._lock = threading.Lock()

    def _append(self, entry: dict) -> dict:
        entry = {"fecha": datetime.now().isoformat(timespec="seconds")} | entry
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return entry

    def entries(self) -> list[dict]:
        if not self.path.exists():
            return []
        out = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:  # una línea a medio escribir no estropea las demás
                continue
        return out

    def rate_turn(self, conversation_id: int, turn: int, vote: str, note: str = "", **extra) -> dict:
        if vote not in VOTES or turn < 1:
            raise ValueError("voto o turno no válido")
        return self._append({"partida": conversation_id, "turno": turn, "voto": vote, "nota": note.strip()[:500]}
                            | extra)

    def rate_game(self, conversation_id: int, stars: int, comment: str = "", **extra) -> dict:
        if not 1 <= stars <= 5:
            raise ValueError("de 1 a 5 estrellas")
        return self._append({"partida": conversation_id, "final": True, "estrellas": stars,
                             "comentario": comment.strip()[:1000]} | extra)

    def of(self, conversation_id: int) -> dict:
        """Lo vigente de una partida: {"turnos": {n: {voto, nota}}, "final": {estrellas, comentario} | None}."""
        turns, final = {}, None
        for e in self.entries():
            if e.get("partida") != conversation_id:
                continue
            if e.get("final"):
                final = {"estrellas": e.get("estrellas"), "comentario": e.get("comentario", "")}
            elif e.get("turno"):
                turns[e["turno"]] = {"voto": e.get("voto", ""), "nota": e.get("nota", "")}
        return {"turnos": {n: t for n, t in turns.items() if t["voto"] or t["nota"]}, "final": final}
