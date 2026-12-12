"""Crash, replay, gap, corruption and end-to-end synthetic bench cases."""

from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from src.config.bench import fleet
from src.models.wire import MAILBOX, RECEIPT, Event, Kind
from src.repositories.events import EventStore
from src.repositories.journal import Journal
from src.services.ingestion import envelope, ingest, status
from src.services.scenario import run

BINDING = fleet()[0]


def mailbox(seq: int, source: int = 3) -> bytes:
    return MAILBOX.pack(source, seq, 1800000000, 8, 101, 901, 7, 10, 0x406, 0, 3600)


def event(seq: int) -> Event:
    return Event(Kind.CHECKPOINT, 0, 1, seq, 1800000000, 101, 901, 7, 0x406, 3600)


def test_offline_journal_and_reopen(tmp_path: Path) -> None:
    path = tmp_path / "board"
    b = replace(BINDING, capacity=2)
    with closing(Journal(path, b)) as board:
        board.submit(mailbox(2))
        assert board.result == 3 and not board.pending()
        board.submit(mailbox(1))
        board.submit(mailbox(1))
        assert len(board.pending()) == 1
        board.submit(mailbox(2))
        with pytest.raises(OSError):
            board.submit(mailbox(3))
        assert board.result == 5 and board.pressure() == 100
    with closing(Journal(path, b)) as board:
        assert board.snapshot()["accepted_seq"] == 2
        board.submit(mailbox(2))
        assert board.result == 1
        first, second = board.pending()
        with pytest.raises(ValueError):
            board.sent(second)
        board.sent(first)
        for port, raw in [
            (10, RECEIPT.pack(1, 1, 1, 1)),
            (11, RECEIPT.pack(1, 1, 1, 2)),
            (11, RECEIPT.pack(1, 2, 1, 1)),
            (11, RECEIPT.pack(1, 1, 2, 1)),
            (11, b""),
        ]:
            with pytest.raises(ValueError):
                board.retire(port, raw)
        assert len(board.pending()) == 2
        receipt = RECEIPT.pack(1, 1, 1, 1)
        assert board.retire(11, receipt)
        assert not board.retire(11, receipt)
        assert board.pending() == [second]
        board.submit(mailbox(3))
        assert board.result == 1
    with pytest.raises(ValueError):
        Journal(path, replace(b, epoch=2))


def test_conflicting_plc_replay_survives_restart(tmp_path: Path) -> None:
    with closing(Journal(tmp_path / "board", BINDING)) as board:
        board.submit(mailbox(1))
        board.submit(mailbox(1)[:-1] + b"\x00")
        assert board.result == 4
    with closing(Journal(tmp_path / "board", BINDING)) as board:
        board.submit(mailbox(2))
        assert board.result == 4 and board.pending() == [event(1).encode()]


def test_outbox_commit_and_replay(tmp_path: Path) -> None:
    b = BINDING
    path = tmp_path / "final"
    with closing(EventStore(path)) as store:
        assert [store.save(b, event(n), 100) for n in (1, 3, 3, 2)] == [1, 1, 1, 3]
        assert store.save(b, replace(event(50), kind=Kind.HEARTBEAT), 200) == 3
        assert not store.receipt(b, 3699)
    with closing(EventStore(path)) as store:
        ack = RECEIPT.pack(1, 1, 1, 3)
        assert store.receipt(b, 3700) == ack
        store.published(b, ack)
        assert store.receipt(b, 8000) is None
        store.save(b, event(2), 8001)
        assert store.receipt(b, 8002) == ack
        assert len(store.history(b)) == 3
        with pytest.raises(ValueError, match="conflict"):
            store.save(b, replace(event(2), operator=999), 9000)
    with closing(EventStore(path)) as store:
        assert not store.receipt(b, 15000)
        with pytest.raises(ValueError, match="quarantined"):
            store.save(b, event(4), 15000)


def test_routing_isolation(tmp_path: Path) -> None:
    b = BINDING
    topic, body = envelope(b, event(1).encode())
    with closing(EventStore(tmp_path / "sink")) as store:
        for key, data in [
            (topic.replace(b.eui, fleet()[1].eui), body),
            (topic, body.replace(b.eui.encode(), fleet()[1].eui.encode())),
            (topic, b'{"fPort":10,"data":"????"}'),
            (topic, body.replace(b'": 10', b'": 11')),
            envelope(b, replace(event(1), epoch=9).encode()),
        ]:
            with pytest.raises(ValueError):
                ingest(store, b, key, data, 0)
        assert not store.history(b)
        assert ingest(store, b, topic, body, 0) == 1
        assert not store.history(fleet()[1])


def test_entire_fleet(tmp_path: Path) -> None:
    rows = run(tmp_path / "fleet")
    assert len({r["station"] for r in rows}) == 25
    assert sum(r["events"] for r in rows) == 200
    assert all(
        r["run_seconds"] == 2700 and r["badge_removed"] and r["pending"] == 0
        for r in rows
    )
    with pytest.raises(FileExistsError):
        run(tmp_path / "fleet")
    assert all(
        r["connectivity"] == "ONLINE" and r["observed_feedback"] == "STOP" for r in rows
    )


def test_radio_silence_never_fabricates_stop(tmp_path: Path) -> None:
    b = BINDING
    pulse = replace(event(0), kind=Kind.HEARTBEAT, feedback=0x307)
    t = pulse.utc
    with closing(EventStore(tmp_path / "sink")) as store:
        assert status(store, b, t) == ("UNKNOWN", "UNKNOWN")
        assert store.save(b, pulse, t) == 0
        assert not store.history(b) and not store.receipt(b, t + 4000)
        assert status(store, b, t) == ("ONLINE", "RUN")
        store.save(b, replace(pulse, feedback=0, utc=t - 10), t + 50)
        assert status(store, b, t + 50) == ("ONLINE", "RUN")
        assert status(store, b, t + 2100) == ("STALE", "UNKNOWN")
        store.save(b, event(1), t + 3900)
        assert status(store, b, t + 3900) == ("OFFLINE", "UNKNOWN")
        assert status(store, fleet()[1], t) == ("UNKNOWN", "UNKNOWN")


def test_broker_failure_cannot_authorize_retirement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import MagicMock

    broker = MagicMock()
    broker.return_value.__enter__.return_value.send.side_effect = TimeoutError(
        "not published"
    )
    monkeypatch.setattr("src.services.scenario.Broker", broker)
    output = tmp_path / "aborted"
    with pytest.raises(TimeoutError, match="not published"):
        run(output, mqtt=True, count=1)
    with closing(Journal(output / "M01.sqlite", BINDING)) as board:
        for seq in (1, 8):
            with pytest.raises(ValueError, match="future receipt"):
                board.retire(11, RECEIPT.pack(1, 1, 1, seq))
        assert len(board.pending()) == 8
