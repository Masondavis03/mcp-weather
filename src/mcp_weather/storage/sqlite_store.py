"""SQLite-backed key/value store with TTL — used for OAuth state."""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS storage (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    expires_at REAL
);
CREATE INDEX IF NOT EXISTS storage_expires_idx ON storage(expires_at);
"""


class SQLiteStorage:
    def __init__(self, path: Path) -> None:
        self.path = path
        with sqlite3.connect(self.path) as conn:
            conn.executescript(_SCHEMA)

    def get(self, key: str) -> Any | None:
        with sqlite3.connect(self.path) as conn:
            row = conn.execute(
                "SELECT value, expires_at FROM storage WHERE key = ?", (key,)
            ).fetchone()
        if row is None:
            return None
        value, expires_at = row
        if expires_at is not None and expires_at < time.time():
            return None
        return json.loads(value)

    def set(
        self, key: str, value: Any, ttl_seconds: float | None = None
    ) -> None:
        expires_at = time.time() + ttl_seconds if ttl_seconds else None
        with sqlite3.connect(self.path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO storage (key, value, expires_at) VALUES (?, ?, ?)",
                (key, json.dumps(value), expires_at),
            )

    def delete(self, key: str) -> None:
        with sqlite3.connect(self.path) as conn:
            conn.execute("DELETE FROM storage WHERE key = ?", (key,))

    def cleanup_expired(self) -> int:
        with sqlite3.connect(self.path) as conn:
            cur = conn.execute(
                "DELETE FROM storage WHERE expires_at IS NOT NULL AND expires_at < ?",
                (time.time(),),
            )
            return cur.rowcount
