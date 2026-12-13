import sqlite3
import time
from hashlib import sha256
from pathlib import Path
from typing import Any


class HttpCache:
    """
    Persistent JSON response cache with per-entry TTL, stored in SQLite.

    `omit` skips reads but still writes.
    """

    def __init__(self, path: Path | str, omit: bool = False) -> None:
        self.path = Path(path).with_suffix(".sqlite")
        self.omit = omit
        self._conn: sqlite3.Connection | None = None

    def _db(self) -> sqlite3.Connection:
        if self._conn is None:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self.path)
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS http_cache ("
                "key TEXT PRIMARY KEY, "
                "body TEXT NOT NULL, "
                "expires_at REAL NOT NULL)"
            )
            self._conn.commit()
        return self._conn

    @staticmethod
    def make_key(url: str, params: dict[str, Any] | None) -> str:
        query = "&".join(f"{k}={v}" for k, v in sorted((params or {}).items()))
        return sha256(f"{url}?{query}".encode()).hexdigest()

    def load(self, key: str) -> str | None:
        if self.omit:
            return None
        row = (
            self._db()
            .execute("SELECT body, expires_at FROM http_cache WHERE key = ?", (key,))
            .fetchone()
        )
        if row is None:
            return None
        body, expires_at = row
        if expires_at <= time.time():
            self._db().execute("DELETE FROM http_cache WHERE key = ?", (key,))
            self._db().commit()
            return None
        return body

    def save(self, key: str, body: str, ttl: int) -> None:
        self._db().execute(
            "INSERT OR REPLACE INTO http_cache (key, body, expires_at) VALUES (?, ?, ?)",
            (key, body, time.time() + ttl),
        )
        self._db().commit()

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None
