"""B1 broker, persistence, receipt and OEE boundary failure scenarios."""

import json
from base64 import b64decode
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from queue import Empty
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from src.config.b1 import BENCH, registry
from src.repositories import b1_mqtt
from src.repositories.b1_store import Store, read_observations
from src.services import b1_network
from src.services.b1_demo import trace, uplink
from src.services.b1_network import demo, flush, ingest, receipt

NOW = 1800000000
DEVICE, OTHER = registry(BENCH)[:2]
TOPIC = DEVICE.topic + "/event/up"
EVENTS = trace(DEVICE, NOW)


def test_authentication_boundary(tmp_path: Path) -> None:
    path = tmp_path / "events.sqlite"
    assert read_observations(path) == [] and not path.exists()
    with closing(Store(path, [DEVICE])) as db:
        assert not read_observations(path)
        valid = uplink(DEVICE, EVENTS[0])
        packet = json.loads(valid)
        invalid = [
            b"X" * 65537,
            b"[]",
            b"{}",
            b"x",
            json.dumps(packet | {"fPort": 10.0}).encode(),
            json.dumps(packet | {"data": "!"}).encode(),
            uplink(OTHER, EVENTS[0]),
            uplink(replace(DEVICE, app=OTHER.app[::-1]), EVENTS[0]),
            uplink(DEVICE, replace(EVENTS[0], epoch=2)),
            uplink(DEVICE, replace(EVENTS[0], station=2)),
            uplink(DEVICE, replace(EVENTS[0], utc=NOW + 301)),
        ]
        for payload in invalid:
            with pytest.raises(ValueError):
                ingest(db, TOPIC, payload, NOW)
        with pytest.raises(ValueError):
            ingest(db, OTHER.topic + "/event/up", valid, NOW)
        assert read_observations(path) == [] and not db.receipts(NOW + 4000)
        ingest(db, TOPIC, valid, NOW)
    with pytest.raises(ValueError, match="registry mismatch"):
        Store(path, [replace(DEVICE, epoch=2)])


def test_gap_heartbeat_replay_and_outbox_restart(tmp_path: Path) -> None:
    path = tmp_path / "gap.sqlite"
    with closing(Store(path, [DEVICE])) as db:
        for i in (0, 2, 2, 3, 8, 4, 6, 5, 7):
            assert ingest(db, TOPIC, uplink(DEVICE, EVENTS[i]), NOW) == 1
        rows = read_observations(path)
        assert len(rows) == 2 and all(r["gap"] for r in rows)
        assert rows[1]["current"] and rows[1]["kind"] == 0 and rows[1]["seq"] == 8
        assert not db.receipts(NOW)
        assert db.receipts(NOW + 3600) == [(DEVICE, 1)]
        assert ingest(db, TOPIC, uplink(DEVICE, EVENTS[1]), NOW + 1) == 8
        broker = MagicMock()
        broker.send.side_effect = ConnectionError
        with pytest.raises(ConnectionError):
            flush(db, broker, NOW + 1)
    with closing(Store(path, [DEVICE])) as db:
        assert db.receipts(NOW + 2) == [(DEVICE, 8)]
        broker = MagicMock()
        flush(db, broker, NOW + 2)
        broker.send.assert_called_once_with(*receipt(DEVICE, 8))
        topic, body = broker.send.call_args.args
        assert topic == DEVICE.topic + "/command/down"
        data = json.loads(body)
        assert data["devEui"] == DEVICE.eui
        assert data["fPort"] == 11 and data["confirmed"] is False
        assert b64decode(data["data"]).hex() == "02010000000100000008"
        assert not db.receipts(NOW + 9000)
        db.save(DEVICE, EVENTS[2], NOW + 5)
        assert not db.receipts(NOW + 61)
        assert db.receipts(NOW + 62) == [(DEVICE, 8)]
        with pytest.raises(ValueError, match="stale"):
            db.published(DEVICE, 1, NOW + 62)
    rows = read_observations(path)
    assert len(rows) == 9 and all(not r["gap"] for r in rows)
    assert rows[-1]["kind"] == 0 and rows[-1]["received"] == NOW
    assert rows[-2]["kind"] == 4 and rows[-2]["run_s"] == 2400


def test_conflict_persists_and_blocks_receipts(tmp_path: Path) -> None:
    path = tmp_path / "conflict.sqlite"
    with closing(Store(path, [DEVICE])) as db:
        db.save(DEVICE, EVENTS[0], NOW)
        with pytest.raises(ValueError, match="conflicting"):
            db.save(DEVICE, replace(EVENTS[0], operator=202), NOW + 1)
    with closing(Store(path, [DEVICE])) as db:
        assert not db.receipts(NOW + 3600)
        with pytest.raises(ValueError, match="quarantined"):
            db.save(DEVICE, EVENTS[1], NOW + 2)
    rows = read_observations(path)
    assert len(rows) == 2
    assert all(r["frozen"] and r["operator"] == 101 for r in rows)


def test_receipt_triggers_and_latest(tmp_path: Path) -> None:
    path = tmp_path / "fleet.sqlite"
    with closing(Store(path, [DEVICE, OTHER])) as db:
        for i in range(1, 9):
            db.save(DEVICE, replace(EVENTS[4], seq=i), NOW)
            if i < 8:
                assert not db.receipts(NOW + 3599)
        assert db.receipts(NOW) == [(DEVICE, 8)]
        db.save(OTHER, replace(EVENTS[7], station=2, seq=1), NOW)
        assert db.receipts(NOW) == [(DEVICE, 8), (OTHER, 1)]
        db.save(DEVICE, replace(EVENTS[8], utc=NOW + 1), NOW + 1)
        db.save(DEVICE, EVENTS[8], NOW + 40)
        db.save(DEVICE, replace(EVENTS[8], utc=NOW + 1), NOW + 41)
        rows = read_observations(path)
        latest = [r for r in rows if r["station"] == 1 and r["current"]]
        assert len(latest) == 1 and latest[0]["received"] == NOW + 1


def test_synthetic_mqtt_demo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Exercise the real callbacks with an in-memory MQTT transport."""
    clients = [MagicMock(), MagicMock()]
    for client in clients:
        client.loop_start.side_effect = lambda c=client: c.on_connect(
            c, None, None, SimpleNamespace(is_failure=False), None
        )
        client.subscribe.side_effect = lambda topic, options, c=client: c.on_subscribe(
            c, None, 1, [SimpleNamespace(is_failure=False)], None
        )

        def publish(topic, body, qos, retain, sender=client):
            dest = clients[1] if sender is clients[0] else clients[0]
            msg = SimpleNamespace(
                topic=topic, payload=body, retain=retain, qos=qos, mid=1
            )
            dest.on_message(dest, None, msg)
            sender.on_publish(sender, None, 1, SimpleNamespace(value=0), None)
            return SimpleNamespace(mid=1, rc=0)

        client.publish.side_effect = publish
    monkeypatch.setattr(b1_mqtt, "Client", MagicMock(side_effect=clients))
    for prefix in ("MQTT_", "MQTT_SIM_"):
        for suffix in ("USERNAME", "PASSWORD"):
            monkeypatch.setenv(prefix + suffix, "synthetic")
    monkeypatch.setenv("MQTT_HOST", "127.0.0.1")
    monkeypatch.setenv("MQTT_PORT", "11883")
    path = tmp_path / "demo.sqlite"
    demo(path)
    rows = read_observations(path)
    assert len(rows) == 225 and all(r["synthetic"] for r in rows)
    assert sum(r["current"] for r in rows) == 25
    for client in clients:
        options = client.subscribe.call_args.kwargs["options"]
        assert options.QoS == 1 and options.retainAsPublished is True
        retained = SimpleNamespace(retain=True, qos=1, mid=77)
        client.on_message(client, None, retained)
        client.ack.assert_called_with(77, 1)
    assert clients[0].ack.call_count == 251 and clients[1].ack.call_count == 26
    with pytest.raises(FileExistsError):
        demo(path)


def test_listener_rejects_invalid_and_persists_valid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "listen.sqlite"
    broker = MagicMock()
    msg = SimpleNamespace(topic=TOPIC, payload=uplink(DEVICE, EVENTS[0]))
    broker.receive.side_effect = [
        Empty,
        SimpleNamespace(topic=TOPIC, payload=b"invalid"),
        msg,
        ConnectionError,
    ]
    monkeypatch.setattr(b1_network, "Connection", lambda app: broker)
    monkeypatch.setattr(b1_network, "time", lambda: NOW)
    with pytest.raises(ConnectionError):
        b1_network.listen(path, BENCH)
    assert broker.complete.call_count == 2 and not broker.send.called
    assert len(read_observations(path)) == 2


def test_latest_session_projection_preserves_archive(tmp_path: Path) -> None:
    path = tmp_path / "archive.sqlite"
    with closing(Store(path, [DEVICE])) as db:
        for event in EVENTS[:-1]:
            db.save(DEVICE, event, NOW)
        db.save(DEVICE, replace(EVENTS[8], seq=9, kind=7), NOW)
        assert len(read_observations(path)) == 10
        db.save(DEVICE, replace(EVENTS[0], seq=10), NOW)
        latest = read_observations(path)
        assert [r["seq"] for r in latest] == [10, 10]
        assert len(read_observations(path, all_sessions=True)) == 11


def test_single_writer_and_phased_rollout(tmp_path: Path) -> None:
    path = tmp_path / "phased.sqlite"
    with closing(Store(path, [DEVICE])) as db:
        db.save(DEVICE, EVENTS[0], NOW)
        with pytest.raises(BlockingIOError):
            Store(path, [DEVICE])
        assert len(read_observations(path)) == 2
    with closing(Store(path, [DEVICE, OTHER])) as db:
        db.save(OTHER, replace(EVENTS[0], station=2), NOW + 1)
        assert len(read_observations(path)) == 4
    with pytest.raises(ValueError, match="registry mismatch"):
        Store(path, [DEVICE])
