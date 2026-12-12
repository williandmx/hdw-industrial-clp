"""Wire contract for the standalone B1 board. All integers are unsigned, big-endian."""

from dataclasses import astuple, dataclass
from struct import Struct

PACKET = Struct(">BBBB8I")
RECEIPT = Struct(">BBII")
KINDS = frozenset({0, 1, 2, 3, 4, 5, 7, 10, 12})


@dataclass(frozen=True)
class Observation:
    """A station snapshot with counters scoped to a single work session."""

    kind: int
    flags: int
    station: int
    epoch: int
    seq: int
    utc: int
    operator: int
    order: int
    run_s: int
    total: int
    rejects: int

    def encode(self) -> bytes:
        """Pack a 36-byte version 2 payload."""
        return PACKET.pack(2, *astuple(self))

    @classmethod
    def parse(cls, raw: bytes) -> "Observation":
        """Check the frame shape. Preserve abnormal physical evidence for OEE review."""
        if len(raw) != PACKET.size:
            raise ValueError("invalid B1 frame length")
        version, *fields = PACKET.unpack(raw)
        item = cls(*fields)
        if version != 2 or item.kind not in KINDS or item.flags & 64:
            raise ValueError("unsupported B1 version, event or flags")
        if (
            not 1 <= item.station <= 25
            or not item.epoch
            or (item.kind and not item.seq)
        ):
            raise ValueError("invalid B1 stream")
        if not item.utc and not (item.flags & 32):
            raise ValueError("absent UTC requires the uncertainty flag")
        if item.kind in (1, 2, 3, 4) and not (item.operator and item.order):
            raise ValueError("missing session context")
        if item.kind in (2, 3) and bool(item.flags & 1) != (item.kind == 2):
            raise ValueError("contradictory RUN feedback")
        return item


@dataclass(frozen=True)
class Device:
    """Authorized application, radio and station binding for one installation."""

    app: str
    eui: str
    station: int
    epoch: int

    @property
    def topic(self) -> str:
        """Scope all data and commands to this device."""
        return f"application/{self.app}/device/{self.eui}"
