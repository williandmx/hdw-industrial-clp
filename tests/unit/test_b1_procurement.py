"""Independent checks on the B1 volume quote and its release gates."""

from pathlib import Path

import pytest

from hardware.b1.check_pins import check
from hardware.b1.package_rfq import bill, rows

BOARD = Path(__file__).resolve().parents[2] / "hardware" / "b1"


def test_quote_quantities_and_technologies() -> None:
    parts = rows(BOARD / "BOM-100.csv")
    refs = [ref for part in parts for ref in part["References"].split()]
    assert len(refs) == len(set(refs)) == 115
    for part in parts:
        assert part["Manufacturer"] and part["MPN"]
        assert len(part["References"].split()) == int(part["PerBoard"])
        for n in (5, 25, 100):
            assert int(part[f"Qty{n}"]) == n * int(part["PerBoard"])
    assert sum(int(p["Qty100"]) for p in parts if p["Mount"] == "SMT") == 8100
    assert sum(int(p["Qty100"]) for p in parts if p["Mount"] == "THT") == 3400
    kit = rows(BOARD / "peripherals.csv")
    assert all(None not in p and p["Acceptance"] for p in kit)
    for part in kit:
        if part["Item"] == "Gateway":
            assert part["Qty100"] == "1"
        elif part["Item"] != "Badge":
            assert int(part["Qty100"]) == 100 * int(part["PerStation"])


def test_incomplete_placement_rejected(tmp_path: Path) -> None:
    folder = tmp_path / "assembly"
    folder.mkdir()
    for name in ("smt.csv", "all.csv"):
        (folder / name).write_text("Ref,Val,Side\nR1,2K2,top\n")
    with pytest.raises(ValueError, match="115 placements"):
        bill(tmp_path)


def test_swapped_run_input_rejected(tmp_path: Path) -> None:
    file = tmp_path / "swapped.xml"
    file.write_text(
        '<export><nets><net name="/RUN_P"><node ref="J1" pin="2"/>'
        '<node ref="R1" pin="1"/></net></nets></export>'
    )
    with pytest.raises(ValueError, match="RUN_P"):
        check(file)
