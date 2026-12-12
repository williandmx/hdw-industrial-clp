"""ChirpStack JSON boundary and measured production-time projection."""

from base64 import b64decode, b64encode
from dataclasses import dataclass
from json import dumps, loads

from src.config.bench import Binding
from src.models.wire import MAX_U32, Event, Kind, read_receipt
from src.repositories.events import EventStore


def envelope(b: Binding, payload: bytes) -> tuple[str, bytes]:
    """Produce a synthetic ChirpStack event for the local broker."""
    return b.prefix + "/event/up", dumps(
        {
            "deviceInfo": {"applicationId": b.app, "devEui": b.eui},
            "data": b64encode(payload).decode(),
            "fPort": 10,
        }
    ).encode()


def _decode(body: bytes) -> tuple[dict, bytes]:
    if len(body) > 65536:
        raise ValueError("oversized message")
    payload = loads(body)
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), str):
        raise TypeError("invalid envelope")
    return payload, b64decode(payload["data"], validate=True)


def ingest(store: EventStore, b: Binding, topic: str, body: bytes, now: int) -> int:
    """Authenticate routing against the provisioned binding and commit matching bytes."""
    message, data = _decode(body)
    info = message.get("deviceInfo")
    if (
        topic != b.prefix + "/event/up"
        or message.get("fPort") != 10
        or not isinstance(info, dict)
        or info.get("applicationId") != b.app
        or info.get("devEui") != b.eui
    ):
        raise ValueError("wrong event source")
    return store.save(b, Event.parse(data), now)


def downlink(b: Binding, data: bytes) -> tuple[str, bytes]:
    """Build only unconfirmed FPort 11 application receipts."""
    read_receipt(11, data, b.station, b.epoch)
    return b.prefix + "/command/down", dumps(
        {
            "devEui": b.eui,
            "data": b64encode(data).decode(),
            "fPort": 11,
            "confirmed": False,
        }
    ).encode()


def decode_downlink(b: Binding, topic: str, body: bytes) -> bytes:
    """Reject unrelated traffic before offering any receipt to the board."""
    packet, data = _decode(body)
    if (
        topic != b.prefix + "/command/down"
        or packet.get("devEui") != b.eui
        or packet.get("confirmed") is not False
        or packet.get("fPort") != 11
        or set(packet) != {"devEui", "data", "fPort", "confirmed"}
    ):
        raise ValueError("invalid receipt envelope")
    read_receipt(11, data, b.station, b.epoch)
    return data


@dataclass(frozen=True)
class Totals:
    """Measured whole seconds and incomplete or inconsistent interval flag."""

    seconds: int
    uncertain: bool


def account(history: list[Event]) -> Totals:
    """Sum only complete validated RUN pairs, never time between messages."""
    seconds = 0
    uncertain = False
    withdrawn = False
    opened = start = None
    for index, e in enumerate(history, 1):
        if (
            e.seq != index
            or e.quality not in (0, 1)
            or e.kind
            in (Kind.POWER_FAIL, Kind.BOOT, Kind.UNAUTHORIZED_RUN, Kind.TIME_UNCERTAIN)
        ):
            uncertain = True
            opened = start = None
        elif e.kind == Kind.SESSION_OPEN:
            if opened:
                uncertain = True
            opened, start = e, None
            withdrawn = False
        elif e.kind in (Kind.BADGE_LOSS, Kind.FAULT):
            # Preserve the active segment up to measured RUN_OFF, never a new start.
            withdrawn = True
        elif e.kind in (Kind.RUN_ON, Kind.RUN_OFF, Kind.SESSION_END):
            if not opened or e.context != opened.context or e.epoch != opened.epoch:
                uncertain = True
                opened = start = None
            elif e.kind == Kind.RUN_ON:
                if start or withdrawn or e.feedback & 0b110 != 0b110:
                    uncertain = True
                    opened = start = None
                else:
                    start = e
            elif e.kind == Kind.RUN_OFF:
                if start:
                    delta = (e.run_s - start.run_s) & MAX_U32
                    if e.utc >= start.utc and abs(delta - (e.utc - start.utc)) <= 2:
                        seconds += delta
                    else:
                        uncertain = True
                else:
                    uncertain = True
                start = None
            else:
                uncertain |= start is not None
                opened = start = None
    return Totals(seconds, uncertain or start is not None or opened is not None)


def status(store: EventStore, b: Binding, now: int) -> tuple[str, str]:
    """Distinguish stale telemetry from an observed stopped machine."""
    latest = store.latest(b)
    if latest is None or now < latest.utc:
        return "UNKNOWN", "UNKNOWN"
    age = now - latest.utc
    if age >= 65 * 60:
        return "OFFLINE", "UNKNOWN"
    if age >= 35 * 60:
        return "STALE", "UNKNOWN"
    return "ONLINE", "RUN" if latest.feedback & 1 else "STOP"
