"""Single-writer B1 event log, cumulative receipt outbox and read-only OEE feed."""

import fcntl
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from src.config.b1 import DEMO_APP
from src.models.b1 import Device, Observation


class Store:
    """Keep each binding immutable and allow new stations during staged deployment."""

    def __init__(self, path: Path, devices: list[Device]):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._writer = path.open("ab")
        try:
            fcntl.flock(self._writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.db = sqlite3.connect(path)
        except Exception:
            self._writer.close()
            raise
        self.db.row_factory = sqlite3.Row
        self.devices = {item.station: item for item in devices}
        try:
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.executescript("""
              CREATE TABLE IF NOT EXISTS b1_stream (
                station INTEGER PRIMARY KEY, app TEXT, eui TEXT, epoch INTEGER,
                head INTEGER DEFAULT 0, highest INTEGER DEFAULT 0, frozen INTEGER DEFAULT 0,
                published INTEGER DEFAULT 0, published_at INTEGER, pending_since INTEGER,
                due INTEGER DEFAULT 0, current BLOB, received INTEGER
              );
              CREATE TABLE IF NOT EXISTS b1_event (
                station INTEGER, seq INTEGER, raw BLOB, received INTEGER,
                PRIMARY KEY(station,seq)
              );
              CREATE INDEX IF NOT EXISTS b1_session_start
                ON b1_event(station,seq) WHERE substr(raw,2,1)=x'01';
              CREATE TABLE IF NOT EXISTS b1_conflict (
                station INTEGER, seq INTEGER, raw BLOB, received INTEGER
              );
            """)
            with self.db:
                self.db.execute("BEGIN IMMEDIATE")
                inventory = {
                    tuple(r)
                    for r in self.db.execute(
                        "SELECT station,app,eui,epoch FROM b1_stream"
                    )
                }
                desired = {(d.station, d.app, d.eui, d.epoch) for d in devices}
                if not inventory.issubset(desired):
                    raise ValueError(
                        "registry mismatch, use the original registry or a fresh database"
                    )
                self.db.executemany(
                    "INSERT INTO b1_stream(station,app,eui,epoch) VALUES (?,?,?,?)",
                    desired - inventory,
                )
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        """Release database resources."""
        self.db.close()
        self._writer.close()

    def save(self, d: Device, item: Observation, now: int) -> int:
        """Commit bytes and advance through consecutive sequence numbers only."""
        if self.devices.get(item.station) != d or item.epoch != d.epoch:
            raise ValueError("wrong installation")
        raw, station, seq = item.encode(), d.station, item.seq
        conflict = False
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute(
                "SELECT * FROM b1_stream WHERE station=?", (station,)
            ).fetchone()
            if row["frozen"]:
                raise ValueError("quarantined stream")
            head, due, since = row["head"], row["due"], row["pending_since"]
            current = Observation.parse(row["current"]) if row["current"] else None
            previous = None
            if item.kind:
                previous = self.db.execute(
                    "SELECT raw FROM b1_event WHERE station=? AND seq=?", (station, seq)
                ).fetchone()
                if previous and previous["raw"] != raw:
                    self.db.execute(
                        "INSERT INTO b1_conflict VALUES (?,?,?,?)",
                        (station, seq, raw, now),
                    )
                    self.db.execute(
                        "UPDATE b1_stream SET frozen=1 WHERE station=?", (station,)
                    )
                    conflict = True
                elif previous:
                    if seq <= row["published"]:
                        due = 1
                else:
                    self.db.execute(
                        "INSERT INTO b1_event VALUES (?,?,?,?)",
                        (station, seq, raw, now),
                    )
                    if seq == head + 1:
                        if since is None:
                            since = now
                        for event in self.db.execute(
                            "SELECT seq,raw FROM b1_event WHERE station=? AND seq>? ORDER BY seq",
                            (station, head),
                        ):
                            if event["seq"] != head + 1:
                                break
                            head += 1
                            if event["raw"][1] == 4 or head - row["published"] >= 8:
                                due = 1
            if not conflict:
                self.db.execute(
                    """UPDATE b1_stream SET head=?, highest=max(highest,?),
                    due=?,pending_since=? WHERE station=?""",
                    (head, seq, due, since, station),
                )
                # Late event delivery cannot replace a more recent heartbeat.
                if not previous and (
                    current is None
                    or seq > current.seq
                    or (seq == current.seq and not item.kind and item.utc > current.utc)
                ):
                    self.db.execute(
                        "UPDATE b1_stream SET current=?,received=? WHERE station=?",
                        (raw, now, station),
                    )
        if conflict:
            raise ValueError("conflicting duplicate quarantined")
        return head

    def receipts(self, now: int) -> list[tuple[Device, int]]:
        """Recover due items after a crash and bound publishing to once per minute."""
        rows = self.db.execute(
            """
            SELECT station,head FROM b1_stream
            WHERE frozen=0 AND head>0 AND (due=1 OR pending_since<=?)
            AND (published_at IS NULL OR published_at<=?)
            ORDER BY station""",
            (now - 3600, now - 60),
        )
        return [(self.devices[row["station"]], row["head"]) for row in rows]

    def published(self, d: Device, head: int, now: int) -> None:
        """Clear the committed outbox item after the broker confirms publication."""
        if (d, head) not in self.receipts(now):
            raise ValueError("stale receipt")
        with self.db:
            self.db.execute(
                """UPDATE b1_stream SET published=head, published_at=?,
                pending_since=NULL,due=0 WHERE station=? AND head=? AND frozen=0""",
                (now, d.station, head),
            )


def read_observations(
    path: Path, *, all_sessions: bool = False
) -> list[dict[str, int | bool]]:
    """Read each current signal and latest contiguous session or all contiguous history."""
    if not path.exists():
        return []
    result = []
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        for row in db.execute(
            "SELECT * FROM b1_stream WHERE current IS NOT NULL ORDER BY station"
        ):
            health = {
                "gap": row["highest"] > row["head"],
                "frozen": bool(row["frozen"]),
                "synthetic": row["app"] == DEMO_APP,
            }
            start = 1
            if not all_sessions:
                # Bound polling cost as old sessions accumulate on disk.
                start = db.execute(
                    """SELECT MAX(seq) FROM b1_event
                    WHERE station=? AND seq<=? AND substr(raw,2,1)=x'01'""",
                    (row["station"], row["head"]),
                ).fetchone()[0]
            for event in db.execute(
                """SELECT raw,received FROM b1_event
                WHERE station=? AND seq BETWEEN ? AND ? ORDER BY seq""",
                (row["station"], start, row["head"]),
            ):
                result.append(
                    {
                        **asdict(Observation.parse(event["raw"])),
                        **health,
                        "received": event["received"],
                        "current": False,
                    }
                )
            result.append(
                {
                    **asdict(Observation.parse(row["current"])),
                    **health,
                    "received": row["received"],
                    "current": True,
                }
            )
    return result
