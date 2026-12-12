"""B1 wire, registry and enrollment checks without network access."""

from dataclasses import replace
from pathlib import Path

import pytest

from src.config.b1 import BENCH, DEMO_APP, collector_acl, registry
from src.models.b1 import Observation
from src.repositories.b1_mqtt import Connection

EXAMPLE = Observation(2, 23, 1, 1, 2, 1800000000, 101, 901, 0, 0, 0)
GOLDEN = "0202170100000001000000026b49d2000000006500000385000000000000000000000000"


def test_wire_matches_firmware_and_decoder() -> None:
    assert EXAMPLE.encode().hex() == GOLDEN
    assert Observation.parse(bytes.fromhex(GOLDEN)) == EXAMPLE
    wide = replace(EXAMPLE, station=25, epoch=2**32 - 1, operator=2**32 - 1)
    assert Observation.parse(wide.encode()) == wide
    heartbeat = replace(EXAMPLE, kind=0, seq=0, flags=32, utc=0)
    assert Observation.parse(heartbeat.encode()) == heartbeat


@pytest.mark.parametrize(
    "bad",
    [
        b"",
        b"\x01" + EXAMPLE.encode()[1:],
        EXAMPLE.encode() + b"\x00",
        replace(EXAMPLE, kind=6).encode(),
        replace(EXAMPLE, flags=65).encode(),
        replace(EXAMPLE, epoch=0).encode(),
        replace(EXAMPLE, seq=0).encode(),
        replace(EXAMPLE, station=26).encode(),
        replace(EXAMPLE, station=0).encode(),
        replace(EXAMPLE, utc=0).encode(),
        replace(EXAMPLE, operator=0).encode(),
        replace(EXAMPLE, order=0).encode(),
        replace(EXAMPLE, flags=22).encode(),
        replace(EXAMPLE, kind=3).encode(),
    ],
)
def test_invalid_frames(bad: bytes) -> None:
    with pytest.raises(ValueError):
        Observation.parse(bad)


def test_registry(tmp_path: Path) -> None:
    devices = registry(BENCH)
    assert len(devices) == 25 and {d.app for d in devices} == {DEMO_APP}
    path = tmp_path / "inventory.toml"
    text = BENCH.read_text()
    for before, after in (
        ("station = 2\n", "station = 1\n"),
        ("station = 1\n", "station = true\n"),
        ("epoch = 1", "epoch = 0"),
        (devices[0].eui, devices[1].eui),
        (devices[0].eui, "short"),
        ("[[device]]", "[[device]]\nlabel='a'"),
        ("application_id", "app"),
    ):
        path.write_text(text.replace(before, after))
        with pytest.raises(ValueError):
            registry(path)


def test_block_insecure_broker(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MQTT_HOST", "example.invalid")
    monkeypatch.delenv("MQTT_CA", raising=False)
    with pytest.raises(ValueError, match="simulation"):
        Connection(DEMO_APP)
    with pytest.raises(ValueError, match="simulation"):
        Connection("live", simulator=True)
    with pytest.raises(ValueError, match="MQTT_CA"):
        Connection("live")


def test_pilot_acl(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="site application"):
        collector_acl(BENCH)
    path = tmp_path / "site.toml"
    path.write_text(
        BENCH.read_text().replace(DEMO_APP, "00000000-0000-4000-8000-0000000000b2")
    )
    acl = collector_acl(path)
    assert "+" not in acl and "#" not in acl and DEMO_APP not in acl
    assert acl.count("topic ") == 50
    for item in registry(path):
        assert f"topic read {item.topic}/event/up\n" in acl
        assert f"topic write {item.topic}/command/down\n" in acl
