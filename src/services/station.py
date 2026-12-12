"""Synthetic badge, work-order and lease model for the isolated Linux bench.

All times use a simulated millisecond clock. An operator ID represents an
already authenticated reader result, never a card UID. Catalog verification,
key storage and physical holder sensing are outside this simulator.
"""

import re
from dataclasses import dataclass
from hashlib import sha256
from struct import Struct

from src.models.wire import MAX_U32

SNAPSHOT = Struct(">HHIIIHHHIIIHI")
EXAMPLE_SCAN = b"WO1-0123456789ABCDEF0123456789ABCDEF\r"
SESSION_MS = 8 * 60 * 60 * 1000
IDLE_MS = 15 * 60 * 1000
CHALLENGE_MS = 250
AUTH_TIMEOUT_MS = 1000
REFRESH_MS = 500
LEASE_MS = 1500


@dataclass(frozen=True)
class Badge:
    """Locally provisioned operator, skill scope and revocation state."""

    operator_id: int
    steps: frozenset[int]
    expires_ms: int
    revoked: bool = False


@dataclass(frozen=True)
class Order:
    """Catalog entry keyed by the digest of a canonical token without CR."""

    digest: bytes
    work_order_id: int
    step: int
    station_id: int
    expires_ms: int
    valid_from_ms: int = 0
    revoked: bool = False
    offline_allowed: bool = False


@dataclass(frozen=True)
class Catalog:
    """Fixture representing the verified policy for one station."""

    station_id: int
    badges: tuple[Badge, ...]
    orders: tuple[Order, ...]
    expires_ms: int
    valid_from_ms: int = 0
    verified: bool = False


class Station:
    """Expose short-lived identity evidence. No machine outputs exist here."""

    def __init__(
        self,
        station_id: int,
        catalog: Catalog,
        *,
        grant_seed: int = 0,
        board_boot: int = 1,
    ) -> None:
        """Seed the counter from the last issued grant on a simulated restart."""
        if not (
            1 <= station_id <= 255
            and 1 <= board_boot <= MAX_U32
            and 0 <= grant_seed <= MAX_U32
        ):
            raise ValueError("Invalid station or counter")
        self.station_id = station_id
        self.catalog = catalog
        self.board_boot = board_boot
        self.clock_ok = self.reader_ok = self.storage_ok = True
        self.offline = True
        self._last_grant = grant_seed
        self._occupied = False
        self._badge: Badge | None = None
        self._order: Order | None = None
        self._now = self._started = self._authenticated = self._renewed = 0
        self._idle_since: int | None = None
        self._refresh = 0
        self._discard = False

    @property
    def grant_id(self) -> int:
        """Return the current association, or zero when no order is bound."""
        return self._last_grant if self._order else 0

    def _withdraw(self) -> None:
        self._badge = None
        self._order = None
        self._idle_since = None

    def _policy_ok(self) -> bool:
        return (
            self.catalog.verified
            and self.catalog.station_id == self.station_id
            and self.catalog.valid_from_ms <= self._now < self.catalog.expires_ms
        )

    def _badge_ok(self, badge: Badge) -> bool:
        return (
            0 < badge.operator_id <= MAX_U32
            and badge in self.catalog.badges
            and self._now < badge.expires_ms
            and not badge.revoked
        )

    def _order_ok(self, order: Order) -> bool:
        return (
            self._badge is not None
            and order in self.catalog.orders
            and 0 < order.work_order_id <= MAX_U32
            and 0 < order.step <= 0xFFFF
            and order.step in self._badge.steps
            and order.station_id == self.station_id
            and order.valid_from_ms <= self._now < order.expires_ms
            and not order.revoked
            and (not self.offline or order.offline_allowed)
        )

    def _deadline(self) -> int:
        limit = min(self.catalog.expires_ms, self._started + SESSION_MS)
        if self._idle_since is not None:
            limit = min(limit, self._idle_since + IDLE_MS)
        if self._badge:
            limit = min(limit, self._badge.expires_ms)
        if self._order:
            limit = min(limit, self._order.expires_ms)
        return limit

    def _advance(self, now_ms: int) -> bool:
        if now_ms < self._now:
            self.clock_ok = False
        self._now = now_ms
        healthy = (
            self.clock_ok and self.reader_ok and self.storage_ok and self._policy_ok()
        )
        if not healthy or (
            self._badge is not None
            and (
                not self._badge_ok(self._badge)
                or (self._order is not None and not self._order_ok(self._order))
                or now_ms - self._authenticated >= AUTH_TIMEOUT_MS
                or now_ms >= self._deadline()
            )
        ):
            self._withdraw()
        return healthy

    def insert(self, operator_id: int, now_ms: int) -> bool:
        """Observe fresh insertion and the first successful reader challenge."""
        healthy = self._advance(now_ms)
        if self._occupied:
            self._withdraw()
            return False
        self._occupied = True
        matches = [b for b in self.catalog.badges if b.operator_id == operator_id]
        if not healthy or len(matches) != 1 or not self._badge_ok(matches[0]):
            return False
        self._badge = matches[0]
        self._started = self._idle_since = self._authenticated = now_ms
        return True

    def challenge(self, operator_id: int | None, now_ms: int) -> bool:
        """Observe a fresh authentication, or None for failed or ambiguous reads."""
        self._advance(now_ms)
        if not self._badge or operator_id != self._badge.operator_id:
            self._withdraw()
            return False
        self._authenticated = now_ms
        if self._order and now_ms - self._renewed >= REFRESH_MS:
            self._renew()
        return self._badge is not None

    def remove(self, now_ms: int) -> None:
        """Invalidate the session and allow a subsequent physical insertion."""
        self._advance(now_ms)
        self._withdraw()
        self._occupied = False

    def close(self, grant_id: int) -> None:
        """Honor a local end for the matching association only."""
        if grant_id and grant_id == self.grant_id:
            self._withdraw()

    def observe_run(self, grant_id: int, running: bool, now_ms: int) -> None:
        """Feed current PLC feedback edges for idle accounting, never replayed data."""
        self._advance(now_ms)
        if grant_id and grant_id == self.grant_id:
            if running:
                self._idle_since = None
            elif self._idle_since is None:
                self._idle_since = now_ms

    def _renew(self) -> None:
        if self._refresh == MAX_U32:
            self._withdraw()
            return
        self._refresh += 1
        self._renewed = self._now

    def scan(self, record: bytes, now_ms: int, *, elapsed_ms: int = 0) -> bool:
        """Check one scanner record at completion, discarding overflow through CR."""
        self._advance(now_ms)
        if self._discard or len(record) > 37 or not 0 <= elapsed_ms <= 500:
            self._discard = b"\r" not in record
            return False
        if (
            not self._badge
            or now_ms - elapsed_ms < self._started
            or now_ms - self._authenticated > CHALLENGE_MS
            or not re.fullmatch(rb"WO1-[0-9A-F]{32}\r", record)
        ):
            return False
        digest = sha256(record[:-1]).digest()
        matches = [o for o in self.catalog.orders if o.digest == digest]
        if len(matches) != 1 or not self._order_ok(matches[0]):
            return False
        if self._order:
            return self._order == matches[0]
        if self._last_grant == MAX_U32:
            return False
        self._order = matches[0]
        self._last_grant += 1
        self._renew()
        return self._order is not None

    def snapshot(
        self,
        now_ms: int,
        *,
        accepted_seq: int = 0,
        accepted_epoch: int = 0,
        result: int = 0,
    ) -> bytes:
        """Freeze the complete 20-word FC03 image, including the local receipt."""
        if result in (4, 5):
            self.storage_ok = False
        self._advance(now_ms)
        if not (
            0 <= accepted_seq <= MAX_U32
            and 0 <= accepted_epoch <= MAX_U32
            and 0 <= result <= 5
        ):
            raise ValueError("Invalid receipt")
        fresh = self._badge is not None and now_ms - self._authenticated <= CHALLENGE_MS
        if fresh and self._order and now_ms - self._renewed >= REFRESH_MS:
            self._renew()
            fresh = self._badge is not None
        lease = 0
        if fresh and self._order:
            lease = min(self._renewed + LEASE_MS, self._deadline()) - now_ms
        flags = (
            fresh,
            self._order is not None,
            self._policy_ok(),
            self.clock_ok,
            self.storage_ok,
            self.reader_ok,
        )
        return SNAPSHOT.pack(
            1,
            sum(1 << bit for bit, ok in enumerate(flags) if ok),
            self.grant_id,
            self._badge.operator_id if self._badge else 0,
            self._order.work_order_id if self._order else 0,
            self._order.step if self._order else 0,
            lease,
            0,
            self.board_boot,
            accepted_seq,
            accepted_epoch,
            result,
            self._refresh,
        )


def bench_station(
    station_id: int = 1,
    *,
    grant_seed: int = 0,
    board_boot: int = 1,
) -> Station:
    """Build the documented synthetic, already scanned context at t=0."""
    expiration = 24 * 60 * 60 * 1000
    badge = Badge(101, frozenset({7}), expiration)
    order = Order(
        sha256(EXAMPLE_SCAN[:-1]).digest(),
        901,
        7,
        station_id,
        expiration,
        offline_allowed=True,
    )
    catalog = Catalog(station_id, (badge,), (order,), expiration, verified=True)
    station = Station(station_id, catalog, grant_seed=grant_seed, board_boot=board_boot)
    if not station.insert(101, 0) or not station.scan(EXAMPLE_SCAN, 0):
        raise ValueError("Unable to initialize synthetic grant")
    return station
