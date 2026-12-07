"""Guarda las conversaciones en un archivo SQLite (sqlite3 viene con Python)."""
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from fabula.models.conversation import Conversation, Message

DEFAULT_TITLE = "Nueva partida"

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id         INTEGER PRIMARY KEY,
    title      TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS messages (
    id              INTEGER PRIMARY KEY,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id),
    role            TEXT NOT NULL,
    content         TEXT NOT NULL
);
"""


class ConversationStore:
    def __init__(self, path: Path, system_prompt: str):
        self.path = path
        self.system_prompt = system_prompt
        path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def _db(self) -> Iterator[sqlite3.Connection]:
        # una conexión por operación: el servidor atiende peticiones en varios hilos
        conn = sqlite3.connect(self.path)
        try:
            with conn:  # confirma los cambios al salir, o los deshace si hubo error
                yield conn
        finally:
            conn.close()

    def create(self) -> Conversation:
        with self._db() as db:
            cur = db.execute("INSERT INTO conversations (title) VALUES (?)", (DEFAULT_TITLE,))
        return Conversation(self.system_prompt, cur.lastrowid, DEFAULT_TITLE)

    def get(self, conversation_id: int) -> Conversation | None:
        with self._db() as db:
            row = db.execute("SELECT title FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
            if row is None:
                return None
            rows = db.execute("SELECT role, content FROM messages WHERE conversation_id = ? ORDER BY id",
                              (conversation_id,)).fetchall()
        return Conversation(self.system_prompt, conversation_id, row[0], [Message(*r) for r in rows])

    def list(self) -> list[dict]:
        with self._db() as db:
            rows = db.execute("SELECT id, title, updated_at FROM conversations ORDER BY updated_at DESC, id DESC")
            return [{"id": i, "title": t, "updated_at": u} for i, t, u in rows]

    def add_message(self, conversation_id: int, role: str, content: str) -> None:
        with self._db() as db:
            db.execute("INSERT INTO messages (conversation_id, role, content) VALUES (?, ?, ?)",
                       (conversation_id, role, content))
            db.execute("UPDATE conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = ?", (conversation_id,))
            if role == "user":  # el primer mensaje da título a la partida
                title = " ".join(content.split())[:60]
                db.execute("UPDATE conversations SET title = ? WHERE id = ? AND title = ?",
                           (title, conversation_id, DEFAULT_TITLE))

    def replace_last(self, conversation_id: int, role: str, content: str) -> bool:
        """Cambia el texto del último mensaje de ese papel (la revisión del turno, revise.py)."""
        with self._db() as db:
            row = db.execute("SELECT id FROM messages WHERE conversation_id = ? AND role = ? ORDER BY id DESC LIMIT 1",
                             (conversation_id, role)).fetchone()
            if row is None:
                return False
            db.execute("UPDATE messages SET content = ? WHERE id = ?", (content, row[0]))
            return True

    def rename(self, conversation_id: int, title: str) -> bool:
        with self._db() as db:
            return db.execute("UPDATE conversations SET title = ? WHERE id = ?",
                              (title[:60], conversation_id)).rowcount > 0

    def clear_messages(self, conversation_id: int, keep_title: bool = False) -> bool:
        """Vacía la conversación (el narrador lo olvida todo) pero la conserva en la lista.
        keep_title: el título se queda (reiniciar una partida que ya tiene protagonista y mundo)."""
        with self._db() as db:
            if keep_title:
                found = db.execute("UPDATE conversations SET updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                                   (conversation_id,)).rowcount > 0
            else:
                found = db.execute("UPDATE conversations SET title = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                                   (DEFAULT_TITLE, conversation_id)).rowcount > 0
            db.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        return found

    def delete_all(self) -> None:
        with self._db() as db:
            db.execute("DELETE FROM messages")
            db.execute("DELETE FROM conversations")

    def delete(self, conversation_id: int) -> bool:
        with self._db() as db:
            db.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
            return db.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,)).rowcount > 0
