"""Conversations and settings in SQLite. No IP addresses or other visitor identifiers are stored."""
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path

RETENTION_SECONDS = 90 * 86400
UNANSWERED = ("unknown", "unverified")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, started REAL NOT NULL, last REAL NOT NULL, language TEXT NOT NULL,
    closed INTEGER NOT NULL DEFAULT 0, sent INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS exchanges (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session TEXT NOT NULL REFERENCES sessions(id), at REAL NOT NULL,
    question TEXT NOT NULL, answer TEXT NOT NULL, outcome TEXT NOT NULL, rating TEXT
);
CREATE INDEX IF NOT EXISTS exchanges_session ON exchanges(session);
CREATE INDEX IF NOT EXISTS exchanges_at ON exchanges(at);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


@dataclass(frozen=True)
class Exchange:
    at: float
    question: str
    answer: str
    outcome: str
    rating: str | None


@dataclass(frozen=True)
class Session:
    id: str
    started: float
    last: float
    language: str
    exchanges: list[Exchange]


@dataclass(frozen=True)
class Stats:
    sessions: int
    questions: int
    unanswered: int
    up: int
    down: int
    outcomes: dict[str, int]
    languages: dict[str, int]


class ChatLog:
    """Thread-safe: request handlers and the admin threads share one connection."""

    def __init__(self, path: Path | str):
        self._lock = threading.Lock()
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        with self._lock, self._db:
            self._db.executescript(_SCHEMA)

    def record(
        self, session: str, language: str, question: str, answer: str, outcome: str, now: float | None = None
    ) -> int:
        """Store one exchange and return its id. A session that was already sent becomes due again."""
        now = time.time() if now is None else now
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO sessions (id, started, last, language) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO UPDATE SET last = excluded.last, closed = 0, sent = 0",
                (session, now, now, language),
            )
            cursor = self._db.execute(
                "INSERT INTO exchanges (session, at, question, answer, outcome) VALUES (?, ?, ?, ?, ?)",
                (session, now, question, answer, outcome),
            )
            return int(cursor.lastrowid or 0)

    def close(self, session: str) -> None:
        with self._lock, self._db:
            self._db.execute("UPDATE sessions SET closed = 1 WHERE id = ?", (session,))

    def rate(self, session: str, exchange: int, rating: str) -> bool:
        with self._lock, self._db:
            cursor = self._db.execute(
                "UPDATE exchanges SET rating = ? WHERE id = ? AND session = ?", (rating, exchange, session)
            )
            return cursor.rowcount == 1

    def due(self, idle_seconds: float, closed_seconds: float, limit: int = 10, now: float | None = None) -> list[str]:
        """Unsent sessions that ended: the page was closed, or nothing happened for a while."""
        now = time.time() if now is None else now
        with self._lock:
            rows = self._db.execute(
                "SELECT id FROM sessions WHERE sent = 0 AND (last <= ? OR (closed = 1 AND last <= ?)) "
                "ORDER BY last LIMIT ?",
                (now - idle_seconds, now - closed_seconds, limit),
            ).fetchall()
        return [row[0] for row in rows]

    def mark_sent(self, session: str, last: float) -> None:
        """Only if nothing was added since the transcript was read."""
        with self._lock, self._db:
            self._db.execute("UPDATE sessions SET sent = 1 WHERE id = ? AND last = ?", (session, last))

    def session(self, session: str) -> Session | None:
        with self._lock:
            row = self._db.execute(
                "SELECT id, started, last, language FROM sessions WHERE id = ?", (session,)
            ).fetchone()
            if row is None:
                return None
            exchanges = self._db.execute(
                "SELECT at, question, answer, outcome, rating FROM exchanges WHERE session = ? ORDER BY id", (session,)
            ).fetchall()
        return Session(*row, [Exchange(*e) for e in exchanges])

    def latest(self, limit: int = 10) -> list[Session]:
        with self._lock:
            ids = [r[0] for r in self._db.execute("SELECT id FROM sessions ORDER BY last DESC LIMIT ?", (limit,))]
        return [s for s in map(self.session, ids) if s is not None]

    def unanswered(self, limit: int = 100) -> list[Exchange]:
        with self._lock:
            rows = self._db.execute(
                "SELECT at, question, answer, outcome, rating FROM exchanges "
                "WHERE outcome IN (?, ?) ORDER BY id DESC LIMIT ?",
                (*UNANSWERED, limit),
            ).fetchall()
        return [Exchange(*row) for row in rows]

    def stats(self, since: float) -> Stats:
        with self._lock:
            outcomes = dict(
                self._db.execute("SELECT outcome, COUNT(*) FROM exchanges WHERE at >= ? GROUP BY outcome", (since,))
            )
            ratings = dict(
                self._db.execute(
                    "SELECT rating, COUNT(*) FROM exchanges WHERE at >= ? AND rating IS NOT NULL GROUP BY rating",
                    (since,),
                )
            )
            languages = dict(
                self._db.execute(
                    "SELECT language, COUNT(*) FROM sessions WHERE last >= ? GROUP BY language ORDER BY 2 DESC", (since,)
                )
            )
        return Stats(
            sessions=sum(languages.values()),
            questions=sum(outcomes.values()),
            unanswered=sum(outcomes.get(o, 0) for o in UNANSWERED),
            up=ratings.get("up", 0),
            down=ratings.get("down", 0),
            outcomes=outcomes,
            languages=languages,
        )

    def purge(self, now: float | None = None) -> None:
        cutoff = (time.time() if now is None else now) - RETENTION_SECONDS
        with self._lock, self._db:
            self._db.execute(
                "DELETE FROM exchanges WHERE session IN (SELECT id FROM sessions WHERE last < ?)", (cutoff,)
            )
            self._db.execute("DELETE FROM sessions WHERE last < ?", (cutoff,))

    def get(self, key: str, default: str = "") -> str:
        with self._lock:
            row = self._db.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row[0] if row else default

    def set(self, key: str, value: str) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO settings VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, value)
            )
