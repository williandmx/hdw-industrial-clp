"""Crash-reopenable, single-writer Linux surrogate for one board's nonvolatile log."""

import sqlite3
from contextlib import closing
from pathlib import Path

from src.config.bench import Binding
from src.models.wire import Event, from_plc, read_receipt


class Journal:
    """Preserve the original PLC handoff and retire only contiguous sent data."""

    def __init__(self, path: Path, binding: Binding):
        self.binding = binding
        self.db = sqlite3.connect(path)
        self.db.execute("PRAGMA synchronous=FULL")
        with self.db:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS state (
                    id INTEGER PRIMARY KEY CHECK(id=1), device TEXT, epoch INTEGER,
                    source INTEGER DEFAULT 0, last_seq INTEGER DEFAULT 0, body BLOB,
                    sent INTEGER DEFAULT 0, retired INTEGER DEFAULT 0,
                    conflict INTEGER DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS pending (seq INTEGER PRIMARY KEY, data BLOB, original BLOB);
            """)
            self.db.execute(
                "INSERT OR IGNORE INTO state(id,device,epoch) VALUES (1,?,?)",
                (binding.prefix, binding.epoch),
            )
        if self.db.execute("SELECT device,epoch FROM state").fetchone() != (
            binding.prefix,
            binding.epoch,
        ):
            self.close()
            raise ValueError("journal belongs to another installation")
        self.result = 4 if self._conflict() else 0

    def close(self) -> None:
        """Release the local database."""
        self.db.close()

    def _conflict(self) -> bool:
        return bool(self.db.execute("SELECT conflict FROM state").fetchone()[0])

    def pressure(self) -> int:
        """Return pending occupancy as a percentage for service indication."""
        count = self.db.execute("SELECT last_seq-retired FROM state").fetchone()[0]
        return count * 100 // self.binding.capacity

    def snapshot(self) -> dict[str, int]:
        """Supply the committed FC03 cursor even after a restart."""
        seq, source = self.db.execute("SELECT last_seq,source FROM state").fetchone()
        return {"accepted_seq": seq, "accepted_epoch": source, "result": self.result}

    def submit(self, body: bytes) -> None:
        """Accept a sequential mailbox, or return the existing source receipt."""
        self.result = 2
        try:
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                source, last, previous, retired, conflict = self.db.execute(
                    "SELECT source,last_seq,body,retired,conflict FROM state"
                ).fetchone()
                # One commissioned PLC stream from sequence 1 per lab installation.
                plc, seq, event = from_plc(body, self.binding.epoch)
                if not event.kind:
                    self.result = 4 if conflict else 0
                    return
                if (
                    conflict
                    or (source and plc != source)
                    or (seq == last and previous != body)
                ):
                    self.db.execute("UPDATE state SET conflict=1")
                    self.result = 4
                    return
                if seq == last:
                    self.result = 1
                    return
                if seq != last + 1:
                    self.result = 3
                    return
                if last - retired >= self.binding.capacity:
                    self.result = 5
                    raise OSError("journal full")
                self.db.execute(
                    "INSERT INTO pending VALUES (?,?,?)", (seq, event.encode(), body)
                )
                self.db.execute(
                    "UPDATE state SET source=?,last_seq=?,body=?", (plc, seq, body)
                )
            self.result = 1
        except sqlite3.Error as exc:
            self.result = 5
            raise OSError("journal unavailable") from exc

    def pending(self) -> list[bytes]:
        """Return immutable pending packets in send order."""
        with closing(self.db.execute("SELECT data FROM pending ORDER BY seq")) as rows:
            return [row[0] for row in rows]

    def sent(self, body: bytes) -> None:
        """Advance the local send limit after transmitting contiguous bytes."""
        seq = Event.parse(body).seq
        with self.db:
            last = self.db.execute("SELECT sent FROM state").fetchone()[0]
            saved = self.db.execute(
                "SELECT data FROM pending WHERE seq=?", (seq,)
            ).fetchone()
            if saved != (body,) or seq > last + 1:
                raise ValueError("unknown or skipped transmission")
            self.db.execute("UPDATE state SET sent=max(sent,?)", (seq,))

    def retire(self, port: int, data: bytes) -> bool:
        """Apply a validated receipt transactionally, with no effect on the PLC."""
        through = read_receipt(port, data, self.binding.station, self.binding.epoch)
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            sent, retired = self.db.execute("SELECT sent,retired FROM state").fetchone()
            if through > sent:
                raise ValueError("future receipt")
            if through <= retired:
                return False
            self.db.execute("UPDATE state SET retired=?", (through,))
            self.db.execute("DELETE FROM pending WHERE seq<=?", (through,))
        return True
