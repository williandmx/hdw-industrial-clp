"""B2 checks suitable for CI without KiCad or an ARM toolchain."""

import csv
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_b2_indicative_batch() -> None:
    hardware = ROOT / "hardware" / "b2"
    with (hardware / "BOM-100.csv").open() as source:
        rows = list(csv.DictReader(source))
    refs = [r for row in rows for r in row["references"].split()]
    assert len(rows) == len({row["mpn"] for row in rows}) == 62
    assert len(set(refs)) == len(refs) == 223
    counts: Counter[str] = Counter()
    for row in rows:
        qty = len(row["references"].split())
        assert int(row["per_board"]) == qty
        assert int(row["qty_100"]) == 100 * qty
        counts[row["technology"]] += qty
    assert counts == {"SMT": 198, "THT": 25}
    run = subprocess.run(
        [sys.executable, str(hardware / "estimate.py")],
        capture_output=True,
        text=True,
        check=True,
    )
    assert "Base,108.77200,16,23,8,500,16077.20,88424.60,884.25" in run.stdout


def test_b2_default_and_incomplete_provisioning(tmp_path: Path) -> None:
    path = tmp_path / "profile.inc"
    command = [
        sys.executable,
        str(ROOT / "firmware/b2/profile.py"),
        "--output",
        str(path),
    ]
    subprocess.run(command, check=True)
    content = path.read_text()
    assert "constexpr bool synthetic = true;" in content
    assert "constexpr uint32_t reviewedUTC = 0u;" in content
    for args in (["--station", "7"], ["--reviewed-utc", "1700000000"]):
        failed = subprocess.run(command + args, capture_output=True, check=False)
        assert failed.returncode != 0
        assert path.read_text() == content
