"""Tiny sqlite wrapper that remembers which items were already printed."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS seen (
    uid TEXT PRIMARY KEY,
    feed TEXT NOT NULL,
    title TEXT NOT NULL,
    seen_at TEXT NOT NULL
);
"""


class SeenStore:
    """Append-only record of digest entries, keyed by item uid."""

    def __init__(self, path: Path | str):
        self.path = Path(path)
        parent = str(self.path.parent)
        if parent not in ("", "."):
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.path)
        self.connection.executescript(SCHEMA)

    def seen(self, uid: str) -> bool:
        row = self.connection.execute("SELECT 1 FROM seen WHERE uid = ?", (uid,)).fetchone()
        return row is not None

    def mark(self, uid: str, feed: str, title: str, when: datetime) -> None:
        self.connection.execute(
            "INSERT OR IGNORE INTO seen (uid, feed, title, seen_at) VALUES (?, ?, ?, ?)",
            (uid, feed, title, when.isoformat(timespec="seconds")),
        )

    def mark_many(self, items, when: datetime) -> int:
        for item in items:
            self.mark(item.uid, item.feed, item.title, when)
        self.connection.commit()
        return len(items)

    def count(self) -> int:
        return self.connection.execute("SELECT COUNT(*) FROM seen").fetchone()[0]

    def close(self) -> None:
        self.connection.close()

    def __enter__(self) -> "SeenStore":
        return self

    def __exit__(self, *exc_info) -> bool:
        self.close()
        return False
