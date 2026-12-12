"""Non-secret enrollment inventory. MQTT credentials come from the environment."""

import re
import tomllib
from pathlib import Path
from uuid import UUID

from src.models.b1 import Device

BENCH = Path(__file__).resolve().parents[2] / "radio" / "bench.toml"
DEMO_APP = "00000000-0000-4000-8000-0000000000b1"


def registry(path: Path) -> list[Device]:
    """Require exactly one application and an unambiguous list of authorized radios."""
    with path.open("rb") as stream:
        config = tomllib.load(stream)
    if (
        set(config) != {"application_id", "device"}
        or not isinstance(config["device"], list)
        or not isinstance(config["application_id"], str)
    ):
        raise ValueError("expected application_id and device list")
    app = str(UUID(config["application_id"]))
    if not 1 <= len(config["device"]) <= 25:
        raise ValueError("invalid registry size")
    devices: list[Device] = []
    for row in config["device"]:
        if not isinstance(row, dict) or set(row) != {"eui", "station", "epoch"}:
            raise ValueError("invalid device entry")
        item = Device(app, **row)
        if (
            not isinstance(item.eui, str)
            or not re.fullmatch(r"[0-9a-f]{16}", item.eui)
            or item.eui == "0000000000000000"
            or type(item.station) is not int
            or not 1 <= item.station <= 25
            or type(item.epoch) is not int
            or not 1 <= item.epoch <= 0xFFFFFFFF
            or any(item.eui == d.eui or item.station == d.station for d in devices)
        ):
            raise ValueError("invalid or duplicate device binding")
        devices.append(item)
    return devices


def collector_acl(path: Path) -> str:
    """Grant the pilot collector exact uplinks and receipts for site devices only."""
    devices = registry(path)
    if devices[0].app == DEMO_APP:
        raise ValueError("pilot requires a site application")
    grants = ["", "user ingest"]
    for d in devices:
        grants.extend(
            [f"topic read {d.topic}/event/up", f"topic write {d.topic}/command/down"]
        )
    return "\n".join(grants) + "\n"
