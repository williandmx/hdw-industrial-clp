"""Synthetic B1 traces for an isolated commissioning broker."""

from base64 import b64encode
from json import dumps

from src.models.b1 import Device, Observation


def trace(d: Device, now: int) -> list[Observation]:
    """Model a 45-minute session with a 5-minute pause and an idle heartbeat."""
    station = d.station
    total = 180 + (station * 7) % 46
    rejects = 1 + (station * 3) % 8
    # Seconds from start, event kind, flags, running seconds, cumulative quantity, scrap.
    script = [
        (0, 1, 18, 0, 0, 0),
        (1, 2, 23, 0, 0, 0),
        (901, 3, 22, 900, total // 3, rejects // 3),
        (1200, 2, 23, 900, total // 3, rejects // 3),
        (1990, 10, 23, 1690, total * 2 // 3, rejects * 2 // 3),
        (2699, 12, 17, 2399, total, rejects),
        (2700, 3, 16, 2400, total, rejects),
        (2700, 4, 16, 2400, total, rejects),
    ]
    events = [
        Observation(
            kind,
            flags,
            station,
            d.epoch,
            i,
            now - 2745 + dt,
            100 + station,
            900 + station,
            run_s,
            quantity,
            scrap,
        )
        for i, (dt, kind, flags, run_s, quantity, scrap) in enumerate(script, 1)
    ]
    events.append(Observation(0, 16, station, d.epoch, len(events), now, 0, 0, 0, 0, 0))
    return events


def uplink(d: Device, item: Observation) -> bytes:
    """Encode the required subset of the ChirpStack v4 JSON uplink envelope."""
    return dumps(
        {
            "deviceInfo": {"applicationId": d.app, "devEui": d.eui},
            "fPort": 10,
            "data": b64encode(item.encode()).decode("ascii"),
        }
    ).encode()
