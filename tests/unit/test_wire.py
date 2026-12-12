"""Independent contract vectors, strict decoding and counter semantics."""

from dataclasses import replace

import pytest

from src.config.bench import fleet
from src.models.wire import MAILBOX, MAX_U32, Event, Kind, from_plc
from src.services.ingestion import Totals, account, decode_downlink, downlink

GOLDEN = bytes.fromhex(
    "0102000000000001000000026b49d20000000065000003850007030700000e10"
)
START = Event(Kind.RUN_ON, 0, 1, 2, 1800000000, 101, 901, 7, 0x307, 3600)
OPEN = replace(START, kind=Kind.SESSION_OPEN, seq=1, feedback=0x206, utc=START.utc - 1)
STOP = replace(
    START, kind=Kind.RUN_OFF, seq=3, feedback=0x406, utc=START.utc + 2700, run_s=6300
)
END = replace(STOP, kind=Kind.SESSION_END, seq=4, feedback=0)


def test_contract_vectors() -> None:
    assert START.encode() == GOLDEN and Event.parse(GOLDEN) == START
    body = MAILBOX.pack(19, 2, 1800000000, 33, 101, 901, 7, 2, 0x307, 0, 2**32 + 3600)
    assert from_plc(body, 1) == (19, 2, START)
    receipt = bytes.fromhex("01010000000100000002")
    b = fleet()[0]
    assert decode_downlink(b, *downlink(b, receipt)) == receipt
    with pytest.raises(ValueError):
        decode_downlink(fleet()[1], *downlink(b, receipt))


@pytest.mark.parametrize(
    "bad",
    [
        GOLDEN[:-1],
        bytes(32),
        b"\x02" + GOLDEN[1:],
        b"\x01\xff" + GOLDEN[2:],
        replace(START, seq=0).encode(),
        replace(START, utc=0).encode(),
        replace(START, operator=0).encode(),
        replace(START, feedback=0).encode(),
        replace(START, feedback=0x8001).encode(),
        replace(START, quality=3).encode(),
    ],
)
def test_invalid_events(bad: bytes) -> None:
    with pytest.raises(ValueError):
        Event.parse(bad)


def test_counter_wrap_and_unknown_intervals() -> None:
    assert account([OPEN, START, STOP, END]) == Totals(2700, False)
    assert account(
        [OPEN, replace(START, run_s=MAX_U32 - 9), replace(STOP, run_s=2690), END]
    ) == Totals(2700, False)
    for stop in (
        replace(STOP, run_s=1),
        replace(STOP, quality=8),
        replace(STOP, operator=102),
        replace(STOP, kind=Kind.BOOT),
        replace(STOP, seq=4),
    ):
        assert account([OPEN, START, stop, END]) == Totals(0, True)
    assert account([OPEN, START]) == Totals(0, True)


@pytest.mark.parametrize("feedback", [0x301, 0x303, 0x305])
def test_unqualified_run_receives_no_credit(feedback: int) -> None:
    assert account([OPEN, replace(START, feedback=feedback), STOP, END]) == Totals(
        0, True
    )


def test_removal_prevents_a_new_run_until_reauthorization() -> None:
    loss = replace(START, kind=Kind.BADGE_LOSS, feedback=0)
    events = [
        OPEN,
        loss,
        replace(START, seq=3),
        replace(STOP, seq=4),
        replace(END, seq=5),
    ]
    assert account(events) == Totals(0, True)
    loss_during_run = replace(loss, seq=3, feedback=0x301, utc=START.utc + 10)
    events = [OPEN, START, loss_during_run, replace(STOP, seq=4), replace(END, seq=5)]
    assert account(events) == Totals(2700, False)
    next_session = [
        replace(e, seq=e.seq + 5, utc=e.utc + 3000, run_s=e.run_s + 2700)
        for e in (OPEN, START, STOP, END)
    ]
    assert account(events + next_session) == Totals(5400, False)
