"""Exercise a complete offline station and replay its delayed data to a test sink."""

from contextlib import ExitStack, closing
from pathlib import Path
from struct import pack

from src.config.bench import Binding, fleet
from src.models.wire import MAILBOX, Event, Kind
from src.repositories.broker import Broker
from src.repositories.events import EventStore
from src.repositories.journal import Journal
from src.services.ingestion import (
    account,
    decode_downlink,
    downlink,
    envelope,
    ingest,
    status,
)
from src.services.rtu import frame, handle
from src.services.station import SNAPSHOT, bench_station


def _require(condition: bool, step: str) -> None:
    if not condition:
        raise RuntimeError(f"bench verification failed at {step}")


def capture(b: Binding, journal: Journal) -> None:
    """Simulate two measured segments with a pause and removal during RUN."""
    node = bench_station(b.station)
    grant = node.grant_id
    node.storage_ok = journal.pressure() < 90
    # Seconds since insertion, code, state, physical feedback, lifetime seconds.
    script = [
        (0, Kind.SESSION_OPEN, 2, 6, 3600),
        (1, Kind.RUN_ON, 3, 7, 3600),
        (901, Kind.RUN_OFF, 4, 6, 4500),
        (961, Kind.RUN_ON, 3, 7, 4500),
        (2760, Kind.BADGE_LOSS, 3, 1, 6299),
        (2761, Kind.RUN_OFF, 0, 0, 6300),
        (2762, Kind.SESSION_END, 0, 0, 6300),
        (2763, Kind.CHECKPOINT, 0, 0, 6300),
    ]
    unit = b.station
    now = 0

    def snapshot() -> bytes:
        return node.snapshot(now, **journal.snapshot())

    for seq, (second, kind, state, bits, run) in enumerate(script, 1):
        while now < second * 1000:
            now += 250
            if now < 2760000:
                _require(node.challenge(101, now), "presence")
        if kind == Kind.BADGE_LOSS:
            node.remove(now)
        if kind == Kind.RUN_ON or kind == Kind.RUN_OFF:
            node.observe_run(grant, kind == Kind.RUN_ON, now)
        context = (grant, 101, 901, 7) if kind != Kind.CHECKPOINT else (0, 0, 0, 0)
        body = MAILBOX.pack(
            1, seq, 1799999999 + second, *context, kind, state << 8 | bits, 0, run
        )
        request = frame(pack(">BBHHB", unit, 16, 100, 20, 40) + body)
        reply = handle(request, unit, snapshot, journal.submit)
        _require(reply == frame(request[:6]), "mailbox")
        read = frame(pack(">BBHH", unit, 3, 0, 20))
        response = handle(read, unit, snapshot, journal.submit)
        fields = SNAPSHOT.unpack(response[3:-2])
        _require(fields[9:12] == (seq, 1, 1), "durable handoff")
        _require((fields[6] > 0) == (now < 2760000), "withdrawal")


def run(directory: Path, *, mqtt: bool = False, count: int = 25) -> list[dict]:
    """Create a new private evidence directory, never overwrite previous observations."""
    devices = fleet()
    if not 1 <= count <= len(devices):
        raise ValueError("invalid station count")
    directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    records = []
    with ExitStack() as stack:
        store = stack.enter_context(closing(EventStore(directory / "events.sqlite")))
        rx = tx = None
        if mqtt:
            rx = stack.enter_context(Broker(devices[0].app, simulator=False))
            tx = stack.enter_context(Broker(devices[0].app, simulator=True))
        for b in devices[:count]:
            path = directory / f"M{b.station:02}.sqlite"
            with closing(Journal(path, b)) as board:
                capture(b, board)
            with closing(Journal(path, b)) as board:
                pending = board.pending()
                _require(len(pending) == 8, "offline recovery")
                # Transmit in order. The collector delays event 2 and sees 3 twice.
                delayed = None
                for index in (0, 1, 2, 2, 3, 4, 5, 6, 7):
                    raw = pending[index]
                    packet = envelope(b, raw)
                    if tx and rx:
                        tx.send(*packet)
                        packet = rx.receive()
                    board.sent(raw)
                    if index == 1:
                        delayed = packet
                        continue
                    if index == 3 and delayed is not None:
                        _require(
                            ingest(store, b, *delayed, now=1800003000) == 3,
                            "gap recovery",
                        )
                    cursor = ingest(store, b, *packet, now=1800003000)
                    if index == 2:
                        _require(cursor == 1, "noncontiguous receipt")
                receipt = store.receipt(b, 1800003001)
                if receipt is None:
                    raise RuntimeError("receipt missing")
                packet = downlink(b, receipt)
                if rx and tx:
                    rx.send(*packet)
                    packet = tx.receive()
                store.published(b, receipt)
                board.retire(11, decode_downlink(b, *packet))
                pulse = Event(
                    Kind.HEARTBEAT, 0, b.epoch, cursor, 1800003002, 0, 0, 0, 0, 6300
                )
                packet = envelope(b, pulse.encode())
                if tx and rx:
                    tx.send(*packet)
                    packet = rx.receive()
                ingest(store, b, *packet, now=pulse.utc)
                link, feedback = status(store, b, pulse.utc)
                _require((link, feedback) == ("ONLINE", "STOP"), "heartbeat")
                totals = account(store.history(b))
                _require(
                    not board.pending()
                    and not totals.uncertain
                    and totals.seconds == 2700,
                    "totals",
                )
                records.append(
                    {
                        "station": f"M{b.station:02}",
                        "events": cursor,
                        "run_seconds": totals.seconds,
                        "pending": len(board.pending()),
                        "connectivity": link,
                        "observed_feedback": feedback,
                        "badge_removed": True,
                    }
                )
    return records
