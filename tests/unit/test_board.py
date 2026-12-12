"""Ensure the proposed station assembly, fixtures and service model agree."""

import csv
import io
import tomllib
from typing import Any

import pytest

from board.check import PROFILE, export_csv, validate
from src.models.wire import MAILBOX, RECEIPT, UPLINK
from src.services import station


@pytest.fixture
def profile() -> dict[str, Any]:
    """Load an independent copy so each negative test changes one property."""
    return tomllib.loads(PROFILE.read_text())


def test_board_matches_the_linux_contract(profile: dict[str, Any]) -> None:
    validate(profile)
    assert profile["radio"]["uplink_bytes"] == UPLINK.size
    assert profile["radio"]["receipt_bytes"] == RECEIPT.size
    assert profile["rtu"]["read"][2] * 2 == station.SNAPSHOT.size
    assert profile["rtu"]["write"][2] * 2 == MAILBOX.size
    assert profile["qr"]["record_bytes"] == len(station.EXAMPLE_SCAN)
    assert profile["badge"] == {
        "challenge_ms": station.CHALLENGE_MS,
        "timeout_ms": station.AUTH_TIMEOUT_MS,
        "refresh_ms": station.REFRESH_MS,
        "lease_ms": station.LEASE_MS,
    }


def test_cross_reference_preserves_each_pin(profile: dict[str, Any]) -> None:
    output = io.StringIO()
    export_csv(profile, output)
    rows = list(csv.DictReader(io.StringIO(output.getvalue())))
    assert len(rows) == len({r["gpio"] for r in rows}) == 38
    pads = [int(row["pad"]) for row in rows]
    assert pads == sorted(set(pads))
    assert {row["net"] for row in rows} == set(profile["pins"])


@pytest.mark.parametrize(
    ("net", "index", "wrong"),
    [
        ("PLC_DIR", 0, "PB1"),
        ("NFC_IRQ", 1, 8),
        ("I2C3_SDA", 2, "AF5"),
        ("PFAIL_N", 3, "out"),
        ("USART6_TX", 4, "U4.10"),
        ("FRAM_CS_N", 4, "U9.CS_N"),
        ("SPI1_MISO", 4, "J5.2"),
        ("USART3_TX", 4, "U2.D"),
    ],
)
def test_bad_pin_is_rejected(profile: dict[str, Any], net: str, index: int, wrong: object) -> None:
    profile["pins"][net][index] = wrong
    with pytest.raises(ValueError):
        validate(profile)


@pytest.mark.parametrize(
    ("section", "key", "wrong"),
    [
        ("serial", "USART1", ["RS485_RTU_CLIENT", 19200, "8E1"]),
        ("interfaces", "S1", "PCB_INPUT"),
        ("connectors", "J2", ["D0_NEG", "D1_POS", "GND", "SHIELD"]),
        ("rtu", "write", [16, 101, 20]),
        ("rtu", "min_silence_ns", 100_000),
        ("badge", "lease_ms", 60_000),
        ("qr", "suffix_byte", 10),
        ("spi", "SPI1", [3, 1_000_000, "MSB"]),
        ("storage", "hold_up_target_ms", 20),
        ("radio", "channels", [*range(8)]),
        ("radio", "receipt_port", 10),
    ],
)
def test_contract_changes_are_rejected(
    profile: dict[str, Any], section: str, key: str, wrong: object,
) -> None:
    profile[section][key] = wrong
    with pytest.raises(ValueError):
        validate(profile)
