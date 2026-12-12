"""Bounded synthetic inventory. No hardware credentials are accepted."""

import tomllib
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID


@dataclass(frozen=True)
class Binding:
    """One device mapped to one machine and installation in a single test tenant."""

    app: str
    station: int
    epoch: int
    capacity: int

    @property
    def eui(self) -> str:
        """Derive a stable, locally administered, synthetic EUI for test traffic."""
        return f"02ff0000000000{self.station:02x}"

    @property
    def prefix(self) -> str:
        """Return the scoped MQTT topic prefix."""
        return f"application/{self.app}/device/{self.eui}"


def fleet() -> list[Binding]:
    """Read the versioned bench profile and validate the radio contract."""
    path = Path(__file__).resolve().parents[2] / "profiles" / "bench.toml"
    with path.open("rb") as handle:
        cfg = tomllib.load(handle)
    if (
        not 1 <= cfg["stations"] <= 25
        or not 1 <= cfg["epoch"] <= 0xFFFFFFFF
        or cfg["journal_limit"] < 8
        or (cfg["uplink_port"], cfg["receipt_port"]) != (10, 11)
        or cfg["region"] != "au915_1"
        or cfg["channels"] != [*range(8, 16), 65]
    ):
        raise ValueError("invalid bench configuration")
    app = str(UUID(cfg["application_id"]))
    return [
        Binding(app, n, cfg["epoch"], cfg["journal_limit"])
        for n in range(1, cfg["stations"] + 1)
    ]
