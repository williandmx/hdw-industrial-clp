"""Receive standalone B1 telemetry from ChirpStack or verify the local MQTT path."""

import argparse
import json
import logging
import os
from base64 import b64decode, b64encode
from contextlib import closing
from pathlib import Path
from queue import Empty
from time import time

from src.config.b1 import BENCH, DEMO_APP, registry
from src.models.b1 import RECEIPT, Device, Observation
from src.repositories.b1_mqtt import Connection
from src.repositories.b1_store import Store
from src.services.b1_demo import trace, uplink


def ingest(store: Store, topic: str, payload: bytes, now: int) -> int:
    """Bind raw data and metadata to an enrolled application and station."""
    if len(payload) > 65536:
        raise ValueError("oversized uplink")
    message = json.loads(payload)
    if (
        not isinstance(message, dict)
        or not isinstance(message.get("deviceInfo"), dict)
        or type(message.get("fPort")) is not int
        or message["fPort"] != 10
        or not isinstance(message.get("data"), str)
    ):
        raise ValueError("invalid uplink envelope")
    event = Observation.parse(b64decode(message["data"], validate=True))
    device = store.devices.get(event.station)
    meta = message["deviceInfo"]
    if (
        device is None
        or topic != device.topic + "/event/up"
        or meta.get("devEui") != device.eui
        or meta.get("applicationId") != device.app
    ):
        raise ValueError("radio binding mismatch")
    if event.utc > now + 300 and not event.flags & 32:
        raise ValueError("invalid future timestamp")
    return store.save(device, event, now)


def receipt(device: Device, head: int) -> tuple[str, bytes]:
    """Serialize a cumulative persistence receipt. No operational commands exist."""
    data = RECEIPT.pack(2, device.station, device.epoch, head)
    return device.topic + "/command/down", json.dumps(
        {
            "devEui": device.eui,
            "confirmed": False,
            "fPort": 11,
            "data": b64encode(data).decode("ascii"),
        }
    ).encode()


def flush(store: Store, broker: Connection, now: int) -> None:
    """Retry outstanding committed cursors, never clearing a failed publication."""
    for device, head in store.receipts(now):
        broker.send(*receipt(device, head))
        store.published(device, head, now)


def listen(database: Path, inventory: Path) -> None:
    """Run a single writer against one application with a durable local outbox."""
    devices = registry(inventory)
    with (
        closing(Store(database, devices)) as store,
        closing(Connection(devices[0].app)) as broker,
    ):
        while True:
            try:
                msg = broker.receive(timeout=1)
            except Empty:
                pass
            else:
                try:
                    ingest(store, msg.topic, msg.payload, int(time()))
                except (ValueError, RecursionError):
                    logging.getLogger(__name__).warning(
                        "Rejected B1 uplink. Inspect binding, time, schema and quarantine."
                    )
                broker.complete(msg)
            flush(store, broker, int(time()))


def demo(database: Path) -> None:
    """Verify every synthetic station on the local broker, leaving an OEE database."""
    devices = registry(BENCH)
    if devices[0].app != DEMO_APP or len(devices) != 25:
        raise ValueError("expected the B1 demo registry")
    database.parent.mkdir(parents=True, exist_ok=True)
    database.touch(mode=0o600, exist_ok=False)
    now = int(time())
    with (
        closing(Store(database, devices)) as store,
        closing(Connection(DEMO_APP)) as collector,
        closing(Connection(DEMO_APP, simulator=True)) as simulator,
    ):
        for d in devices:
            events = trace(d, now)
            for index, expected in zip(
                (0, 2, 2, 1, 3, 4, 5, 6, 7, 8),
                (1, 1, 1, 3, 4, 5, 6, 7, 8, 8),
                strict=True,
            ):
                simulator.send(d.topic + "/event/up", uplink(d, events[index]))
                msg = collector.receive()
                if ingest(store, msg.topic, msg.payload, now) != expected:
                    raise RuntimeError("unexpected contiguous cursor")
                collector.complete(msg)
                flush(store, collector, now)
            ack = simulator.receive()
            if (ack.topic, ack.payload) != receipt(d, 8):
                raise RuntimeError("unexpected receipt")
            simulator.complete(ack)
    logging.getLogger(__name__).info(
        "Verified 25 simulated stations, 200 events, 25 heartbeats and 25 MQTT receipts at %s",
        database,
    )


def main() -> None:
    """Start either a synthetic MQTT check or continuous B1 ingestion."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    sample = sub.add_parser(
        "demo", help="exercise the isolated B1 lab with synthetic devices"
    )
    sample.add_argument("--database", type=Path, default=Path("build/b1-demo.sqlite"))
    live = sub.add_parser(
        "listen", help="collect telemetry for one deployment registry"
    )
    live.add_argument("--database", type=Path, default=Path("build/b1.sqlite"))
    live.add_argument("--registry", type=Path, required=True)
    args = parser.parse_args()
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    if args.operation == "demo":
        demo(args.database)
    else:
        listen(args.database, args.registry)


if __name__ == "__main__":
    main()
