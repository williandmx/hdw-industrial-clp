"""Validated binary station contract. All words are in network byte order."""

from dataclasses import dataclass
from enum import IntEnum
from struct import Struct

UPLINK = Struct(">BBH5IHHI")
MAILBOX = Struct(">6I4HQ")
RECEIPT = Struct(">BBII")
MAX_U32 = 0xFFFFFFFF


class Kind(IntEnum):
    """Event type in the PLC mailbox and application uplink."""

    HEARTBEAT = 0
    SESSION_OPEN = 1
    RUN_ON = 2
    RUN_OFF = 3
    SESSION_END = 4
    FAULT = 5
    POWER_FAIL = 6
    BOOT = 7
    TIME_UNCERTAIN = 8
    UNAUTHORIZED_RUN = 9
    CHECKPOINT = 10
    STORAGE_ALARM = 11
    BADGE_LOSS = 12


@dataclass(frozen=True)
class Event:
    """Immutable observation with the low 32 bits of the lifetime counter."""

    kind: Kind
    quality: int
    epoch: int
    seq: int
    utc: int
    operator: int
    order: int
    step: int
    feedback: int
    run_s: int

    @property
    def context(self) -> tuple[int, int, int]:
        """Return the immutable session identity carried by this record."""
        return self.operator, self.order, self.step

    def encode(self) -> bytes:
        """Pack the 32-byte uplink."""
        return UPLINK.pack(
            1,
            self.kind,
            self.quality,
            self.epoch,
            self.seq,
            self.utc,
            *self.context,
            self.feedback,
            self.run_s,
        )

    @classmethod
    def parse(cls, body: bytes) -> "Event":
        """Reject malformed or contradictory observations before persistence."""
        if len(body) != UPLINK.size:
            raise ValueError("invalid uplink length")
        version, code, *fields = UPLINK.unpack(body)
        e = cls(Kind(code), *fields)
        if version != 1 or not e.epoch or (e.kind and not e.seq):
            raise ValueError("invalid version or stream")
        if e.quality & ~15 or (e.quality & 3) == 3 or e.feedback & ~0x71F:
            raise ValueError("reserved flags")
        if not e.utc and (e.quality & 3) != 2:
            raise ValueError("missing time quality")
        if (e.kind in (1, 2, 3, 4) and not all(e.context)) or (
            bool(e.order) != bool(e.step) or (e.order and not e.operator)
        ):
            raise ValueError("incomplete attribution")
        if e.kind in (2, 3) and bool(e.feedback & 1) != (e.kind == Kind.RUN_ON):
            raise ValueError("contradictory RUN feedback")
        return e


def from_plc(body: bytes, epoch: int) -> tuple[int, int, Event]:
    """Translate a complete mailbox and retain both independent cursor domains."""
    if len(body) != MAILBOX.size:
        raise ValueError("invalid mailbox length")
    source, index, utc, grant, operator, order, step, code, feedback, quality, run = (
        MAILBOX.unpack(body)
    )
    kind = Kind(code)
    if not source or (kind and not index) or (kind in (1, 2, 3, 4) and not grant):
        raise ValueError("invalid PLC identity or grant")
    event = Event(
        kind, quality, epoch, index, utc, operator, order, step, feedback, run & MAX_U32
    )
    return source, index, Event.parse(event.encode())


def read_receipt(port: int, data: bytes, station: int, epoch: int) -> int:
    """Accept only the configured application receipt for this installation."""
    if port != 11 or len(data) != RECEIPT.size:
        raise ValueError("not a receipt")
    version, device, stream, seq = RECEIPT.unpack(data)
    if (version, device, stream) != (1, station, epoch) or not seq:
        raise ValueError("wrong receipt binding")
    return seq
