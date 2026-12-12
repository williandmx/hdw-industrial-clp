"""Single-frame station RTU adapter. The PLC is always the client."""

from collections.abc import Callable
from struct import unpack_from


def frame(adu_without_crc: bytes) -> bytes:
    """Append the little-endian Modbus CRC-16 to the address and PDU."""
    crc = 0xFFFF
    for octet in adu_without_crc:
        crc ^= octet
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return adu_without_crc + crc.to_bytes(2, "little")


def handle(
    request: bytes,
    unit: int,
    snapshot: Callable[[], bytes],
    submit: Callable[[bytes], object],
    *,
    silence_ns: int = 2_010_000,
    max_gap_ns: int = 0,
) -> bytes:
    """Handle one RTU ADU, returning empty bytes for frames requiring silence.

    Timing inputs simulate an 8E1, 19200 bit/s receiver. A serial adapter must
    measure these intervals. The submit callback validates mailbox semantics,
    journals the exact bytes and owns the application result read by FC03.
    """
    if not 1 <= unit <= 247:
        raise ValueError("Invalid station address")
    if (
        silence_ns < 2_010_000
        or not 0 <= max_gap_ns <= 859_375
        or not 4 <= len(request) <= 256
        or request[0] != unit
        or frame(request[:-2]) != request
    ):
        return b""
    function = request[1]

    def error(code: int) -> bytes:
        return frame(bytes((unit, function | 0x80, code)))

    if function not in (3, 16):
        return error(1)
    if len(request) != (8 if function == 3 else 49):
        return error(3)
    start, count = unpack_from(">HH", request, 2)
    if start != (0 if function == 3 else 100):
        return error(2)
    if count != 20 or (function == 16 and request[6] != 40):
        return error(3)
    try:
        if function == 3:
            body = snapshot()
            if len(body) != 40:
                return error(4)
            return frame(bytes((unit, function, 40)) + body)
        submit(bytes(request[7:-2]))
        return frame(request[:6])
    except BlockingIOError:
        return error(6)
    except OSError:
        return error(4)
    except ValueError:
        return error(3 if function == 16 else 4)
