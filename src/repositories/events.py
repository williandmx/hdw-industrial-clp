"""Synthetic final persistence authority. SQLite transactions exercise replay semantics."""

import sqlite3
from pathlib import Path

from src.config.bench import Binding
from src.models.wire import RECEIPT, Event


class EventStore:
    """One writer serializes ingestion and receipt delivery in the bench process."""

    def __init__(self, path: Path):
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS events(
                stream TEXT, seq INTEGER, raw BLOB, received INTEGER,
                PRIMARY KEY(stream,seq));
            CREATE TABLE IF NOT EXISTS cursors(
                stream TEXT PRIMARY KEY, head INTEGER DEFAULT 0, frozen INTEGER DEFAULT 0,
                published INTEGER DEFAULT 0, since INTEGER, due INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS conflicts(stream TEXT, seq INTEGER, raw BLOB);
        """)

    def close(self) -> None:
        """Release the final store."""
        self.db.close()

    @staticmethod
    def _key(b: Binding) -> str:
        return f"{b.prefix}/{b.epoch}"

    def save(self, b: Binding, event: Event, now: int) -> int:
        """Commit before returning a contiguous cursor. Persist conflicts on error."""
        if event.epoch != b.epoch:
            raise ValueError("wrong installation")
        key, seq, raw = self._key(b), event.seq, event.encode()
        conflict = False
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.db.execute("INSERT OR IGNORE INTO cursors(stream) VALUES (?)", (key,))
            head, frozen, published, since, due = self.db.execute(
                "SELECT head,frozen,published,since,due FROM cursors WHERE stream=?",
                (key,),
            ).fetchone()
            if frozen:
                raise ValueError("quarantined stream")
            if not event.kind:
                return head
            previous = self.db.execute(
                "SELECT raw FROM events WHERE stream=? AND seq=?", (key, seq)
            ).fetchone()
            if previous and previous != (raw,):
                self.db.execute("INSERT INTO conflicts VALUES (?,?,?)", (key, seq, raw))
                self.db.execute("UPDATE cursors SET frozen=1 WHERE stream=?", (key,))
                conflict = True
            else:
                self.db.execute(
                    "INSERT OR IGNORE INTO events VALUES (?,?,?,?)",
                    (key, seq, raw, now),
                )
                if seq == head + 1:
                    while self.db.execute(
                        "SELECT 1 FROM events WHERE stream=? AND seq=?", (key, head + 1)
                    ).fetchone():
                        head += 1
                    if since is None:
                        since = now
                # A duplicate of an already receipted event requests redelivery.
                if head - published >= 8 or (previous and seq <= published):
                    due = 1
                self.db.execute(
                    "UPDATE cursors SET head=?,since=?,due=? WHERE stream=?",
                    (head, since, due, key),
                )
        if conflict:
            raise ValueError("conflicting duplicate quarantined")
        return head

    def receipt(self, b: Binding, now: int) -> bytes | None:
        """Find a pending receipt, including after a crash or one-hour timeout."""
        row = self.db.execute(
            """
            SELECT head FROM cursors WHERE stream=? AND frozen=0 AND head>0
            AND (due=1 OR since<=?)""",
            (self._key(b), now - 3600),
        ).fetchone()
        return RECEIPT.pack(1, b.station, b.epoch, row[0]) if row else None

    def published(self, b: Binding, data: bytes) -> None:
        """Mark the exact outbox item published only after broker confirmation."""
        with self.db:
            if not data or data != self.receipt(b, 2**62):
                raise ValueError("unexpected receipt")
            self.db.execute(
                "UPDATE cursors SET published=head,since=NULL,due=0 WHERE stream=?",
                (self._key(b),),
            )

    def history(self, b: Binding) -> list[Event]:
        """Project only contiguous and non-quarantined history."""
        rows = self.db.execute(
            """SELECT raw FROM events JOIN cursors USING(stream)
            WHERE stream=? AND frozen=0 AND seq<=head ORDER BY seq""",
            (self._key(b),),
        )
        return [Event.parse(r[0]) for r in rows]
