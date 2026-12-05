import sqlite3
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    start REAL NOT NULL,
    end REAL NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS segments_by_session ON segments(session_id, id);
CREATE TABLE IF NOT EXISTS summaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    created_at REAL NOT NULL,
    body TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Segment:
    id: int
    session_id: str
    start: float
    end: float
    text: str


class Store:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA foreign_keys=ON")
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._db.close()

    def create_session(self, title: str) -> str:
        session_id = uuid.uuid4().hex[:12]
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO sessions (id, title, created_at) VALUES (?, ?, ?)",
                (session_id, title, time.time()),
            )
        return session_id

    def sessions(self) -> list[tuple[str, str, float]]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, title, created_at FROM sessions ORDER BY created_at DESC"
            ).fetchall()
        return [(row[0], row[1], row[2]) for row in rows]

    def delete_session(self, session_id: str) -> None:
        with self._lock, self._db:
            self._db.execute("DELETE FROM sessions WHERE id = ?", (session_id,))

    def add_segment(self, session_id: str, start: float, end: float, text: str) -> Segment:
        with self._lock, self._db:
            cursor = self._db.execute(
                "INSERT INTO segments (session_id, start, end, text) VALUES (?, ?, ?, ?)",
                (session_id, start, end, text),
            )
        return Segment(cursor.lastrowid or 0, session_id, start, end, text)

    def segments(self, session_id: str) -> list[Segment]:
        with self._lock:
            rows = self._db.execute(
                "SELECT id, session_id, start, end, text FROM segments "
                "WHERE session_id = ? ORDER BY id",
                (session_id,),
            ).fetchall()
        return [Segment(*row) for row in rows]

    def save_summary(self, session_id: str, summary_json: str) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO summaries (session_id, created_at, body) VALUES (?, ?, ?)",
                (session_id, time.time(), summary_json),
            )

    def latest_summary(self, session_id: str) -> str | None:
        with self._lock:
            row = self._db.execute(
                "SELECT body FROM summaries WHERE session_id = ? ORDER BY id DESC LIMIT 1",
                (session_id,),
            ).fetchone()
        return row[0] if row else None
