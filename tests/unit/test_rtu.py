"""Whole-frame RTU tests with no serial hardware or storage."""

from unittest.mock import Mock

import pytest

from src.services.rtu import frame, handle

READ = bytes.fromhex("01 03 00 00 00 14 45 C5")
DATA = bytes(range(40))
WRITE = frame(bytes.fromhex("01 10 00 64 00 14 28") + DATA)


def test_crc_and_single_frozen_read() -> None:
    assert frame(READ[:-2]) == READ
    snapshot = Mock(return_value=DATA)
    submit = Mock()
    assert handle(READ, 1, snapshot, submit) == frame(b"\x01\x03\x28" + DATA)
    snapshot.assert_called_once_with()
    submit.assert_not_called()


def test_exact_write_returns_transport_echo_only() -> None:
    submit = Mock(return_value=3)
    snapshot = Mock()
    assert handle(WRITE, 1, snapshot, submit) == frame(WRITE[:6])
    submit.assert_called_once_with(DATA)
    snapshot.assert_not_called()


@pytest.mark.parametrize(
    "request_bytes",
    [
        b"",
        b"\x01",
        WRITE[:-1],
        WRITE[:-2] + b"xx",
        frame(b"\x00" + WRITE[1:-2]),
        frame(b"\xf7" + WRITE[1:-2]),
        frame(b"\x01\x10" + bytes(253)),
    ],
)
def test_invalid_or_foreign_frames_are_silent(request_bytes: bytes) -> None:
    untouched = Mock()
    assert handle(request_bytes, 1, untouched, untouched) == b""
    untouched.assert_not_called()


def test_interframe_and_internal_gaps() -> None:
    submit = Mock()
    assert not handle(WRITE, 1, Mock(), submit, silence_ns=2_009_999)
    assert not handle(WRITE, 1, Mock(), submit, max_gap_ns=859_376)
    submit.assert_not_called()
    assert handle(WRITE, 1, Mock(), submit, max_gap_ns=859_375)
    submit.assert_called_once_with(DATA)


@pytest.mark.parametrize(
    "adu, code",
    [
        (b"\x01\x06\x00\x64\x00\x01", 1),
        (b"\x01\x03\x00\x01\x00\x14", 2),
        (b"\x01\x03\x00\x00\x00\x01", 3),
        (b"\x01\x03", 3),
        (WRITE[:3] + b"\x65" + WRITE[4:-2], 2),
        (WRITE[:5] + b"\x13" + WRITE[6:-2], 3),
        (WRITE[:6] + b"\x27" + DATA, 3),
        (WRITE[:-4], 3),
    ],
)
def test_rejected_requests_have_no_effect(adu: bytes, code: int) -> None:
    untouched = Mock()
    answer = handle(frame(adu), 1, untouched, untouched)
    assert answer == frame(bytes((1, adu[1] | 0x80, code)))
    untouched.assert_not_called()


@pytest.mark.parametrize(
    "exc, code", [(BlockingIOError, 6), (OSError, 4), (ValueError, 3)]
)
def test_submit_exception(exc: type[Exception], code: int) -> None:
    answer = handle(WRITE, 1, Mock(), Mock(side_effect=exc))
    assert answer == frame(bytes((1, 0x90, code)))


def test_invalid_snapshot_or_config() -> None:
    assert handle(READ, 1, Mock(return_value=b""), Mock()) == frame(b"\x01\x83\x04")
    with pytest.raises(ValueError):
        handle(READ, 0, Mock(), Mock())
