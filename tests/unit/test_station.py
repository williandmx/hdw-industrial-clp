"""Synthetic station tests use only fabricated credential and work-order data."""

from dataclasses import replace
from hashlib import sha256
from struct import unpack

import pytest

from src.models.wire import MAX_U32
from src.services.station import (
    EXAMPLE_SCAN,
    IDLE_MS,
    SESSION_MS,
    SNAPSHOT,
    Station,
    bench_station,
)


def test_exact_snapshot_and_non_reusable_grant() -> None:
    station = bench_station(grant_seed=0x12345678, board_boot=0x11223344)
    image = station.snapshot(
        0, accepted_seq=0x56789123, accepted_epoch=0x23456789, result=1
    )
    assert unpack(">20H", image) == (
        1,
        63,
        0x1234,
        0x5679,
        0,
        101,
        0,
        901,
        7,
        1500,
        0,
        0x1122,
        0x3344,
        0x5678,
        0x9123,
        0x2345,
        0x6789,
        1,
        0,
        1,
    )
    first = station.grant_id
    station.close(first)
    assert not station.challenge(101, 10)
    station.remove(11)
    assert station.insert(101, 12)
    assert station.scan(EXAMPLE_SCAN, 13)
    station.close(first)
    assert station.grant_id == first + 1


def test_renewal_needs_fresh_evidence_and_generation() -> None:
    station = bench_station()

    def lease_and_generation(now_ms: int) -> tuple[int, int]:
        image = SNAPSHOT.unpack(station.snapshot(now_ms))
        return image[6], image[12]

    assert lease_and_generation(250) == (1250, 1)
    stale = SNAPSHOT.unpack(station.snapshot(251))
    assert not stale[1] & 1 and stale[6] == 0
    assert station.challenge(101, 260)
    assert lease_and_generation(499) == (1001, 1)
    assert lease_and_generation(500) == (1500, 2)
    assert lease_and_generation(510) == (1490, 2)
    assert not station.challenge(101, 1260)
    assert SNAPSHOT.unpack(station.snapshot(1260))[2:7] == (0, 0, 0, 0, 0)


def test_physical_loss_requires_both_fresh_badge_and_new_scan() -> None:
    station = bench_station()
    station.remove(1)
    assert SNAPSHOT.unpack(station.snapshot(1))[1:7] == (60, 0, 0, 0, 0, 0)
    assert not station.scan(EXAMPLE_SCAN, 2)
    assert station.insert(101, 3)
    assert SNAPSHOT.unpack(station.snapshot(3))[1:7] == (61, 0, 101, 0, 0, 0)
    assert not station.scan(EXAMPLE_SCAN, 5, elapsed_ms=3)
    assert station.scan(EXAMPLE_SCAN, 6)
    assert station.grant_id == 2


@pytest.mark.parametrize("other", [None, 102])
def test_ambiguous_or_swapped_credential_cannot_take_over(other: int | None) -> None:
    station = bench_station()
    assert not station.challenge(other, 20)
    assert not station.insert(101, 21)
    assert not station.scan(EXAMPLE_SCAN, 22)
    assert station.grant_id == 0


@pytest.mark.parametrize(
    "flag, bit", [("clock_ok", 3), ("storage_ok", 4), ("reader_ok", 5)]
)
def test_health_fault_invalidates_association(flag: str, bit: int) -> None:
    station = bench_station()
    setattr(station, flag, False)
    words = SNAPSHOT.unpack(station.snapshot(1))
    assert words[6] == 0 and not words[1] & (1 << bit)
    setattr(station, flag, True)
    assert not station.challenge(101, 2)


def test_clock_rollback_and_revocation() -> None:
    station = bench_station()
    station.snapshot(100)
    assert not station.challenge(101, 99)
    assert not SNAPSHOT.unpack(station.snapshot(101))[1] & 8
    station = bench_station()
    revoked = replace(station.catalog.badges[0], revoked=True)
    station.catalog = replace(station.catalog, badges=(revoked,))
    assert SNAPSHOT.unpack(station.snapshot(10))[6] == 0
    station.remove(11)
    assert not station.insert(101, 12)


@pytest.mark.parametrize(
    "invalid",
    [
        EXAMPLE_SCAN[:-1],
        EXAMPLE_SCAN.lower(),
        EXAMPLE_SCAN + b"\n",
        EXAMPLE_SCAN[:5] + b"\0" + EXAMPLE_SCAN[6:],
        b"https://example.org\r",
        b"WO1-" + b"F" * 32 + b"\r",
        b" " + EXAMPLE_SCAN,
    ],
)
def test_bad_scanner_record(invalid: bytes) -> None:
    station = Station(1, bench_station().catalog)
    assert station.insert(101, 0)
    assert not station.scan(invalid, 1)
    assert not station.grant_id


def test_overflow_drain_timeout_and_duplicate_order() -> None:
    station = Station(1, bench_station().catalog)
    assert station.insert(101, 0)
    assert not station.scan(b"x" * 38, 1)
    assert not station.scan(EXAMPLE_SCAN, 2)  # Drain through CR.
    assert station.challenge(101, 500)
    assert not station.scan(EXAMPLE_SCAN, 501, elapsed_ms=501)
    assert station.scan(EXAMPLE_SCAN, 502, elapsed_ms=500)
    assert station.scan(EXAMPLE_SCAN, 503)
    assert station.grant_id == 1
    second = b"WO1-" + b"F" * 32 + b"\r"
    alt = replace(
        station.catalog.orders[0],
        digest=sha256(second[:-1]).digest(),
        work_order_id=902,
    )
    station.catalog = replace(station.catalog, orders=(*station.catalog.orders, alt))
    assert not station.scan(second, 504)
    assert SNAPSHOT.unpack(station.snapshot(504))[4] == 901


def test_catalog_and_order_constraints() -> None:
    catalog = bench_station().catalog
    for bad in (
        replace(catalog, station_id=2),
        replace(catalog, valid_from_ms=1),
        replace(catalog, expires_ms=0),
        replace(catalog, verified=False),
        replace(catalog, badges=()),
        replace(catalog, badges=catalog.badges * 2),
    ):
        assert not Station(1, bad).insert(101, 0)
    original = catalog.orders[0]
    for bad_order in (
        replace(original, station_id=2),
        replace(original, valid_from_ms=2),
        replace(original, revoked=True),
        replace(original, expires_ms=1),
        replace(original, offline_allowed=False),
        replace(original, work_order_id=0),
        replace(original, step=8),
    ):
        station = Station(1, replace(catalog, orders=(bad_order,)))
        assert station.insert(101, 0)
        assert not station.scan(EXAMPLE_SCAN, 1)
        assert not station.grant_id


def test_lease_is_bounded_by_order_expiry() -> None:
    catalog = bench_station().catalog
    shortened = replace(catalog.orders[0], expires_ms=100)
    station = Station(1, replace(catalog, orders=(shortened,)))
    assert station.insert(101, 0)
    assert station.scan(EXAMPLE_SCAN, 5)
    assert SNAPSHOT.unpack(station.snapshot(99))[6] == 1
    assert SNAPSHOT.unpack(station.snapshot(100))[6] == 0
    assert not station.grant_id


def test_continuous_authentication_cannot_override_idle_or_shift_limit() -> None:
    station = bench_station()
    station.observe_run(1, True, 0)
    station.observe_run(1, False, 100)
    for tick in range(250, IDLE_MS + 1, 250):
        assert station.challenge(101, tick)
    station.observe_run(1, False, IDLE_MS)
    assert not station.challenge(101, IDLE_MS + 100)
    station = bench_station()
    station.observe_run(1, True, 0)
    for tick in range(500, SESSION_MS, 500):
        assert station.challenge(101, tick)
    assert not station.challenge(101, SESSION_MS)


def test_invalid_parameters_and_counter_exhaustion() -> None:
    with pytest.raises(ValueError):
        bench_station(board_boot=0)
    with pytest.raises(ValueError):
        bench_station(grant_seed=MAX_U32)
    with pytest.raises(ValueError):
        bench_station().snapshot(0, result=6)


def test_storage_failure_or_refresh_exhaustion_never_issues_lease() -> None:
    station = bench_station()
    failed = SNAPSHOT.unpack(station.snapshot(10, result=5))
    assert failed[11] == 5
    assert failed[6] == 0 and not failed[1] & 16
    station = bench_station()
    station._refresh = MAX_U32  # Fault injection at the generation boundary.
    assert not station.challenge(101, 500)
    assert not station.grant_id
