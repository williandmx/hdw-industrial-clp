"""Produce a private, atomic B2 policy include with no command or radio flags."""

import argparse
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from configure import render

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--catalog", type=Path)
parser.add_argument("--station")
parser.add_argument("--epoch")
parser.add_argument("--reviewed-utc", type=int, default=0)
parser.add_argument("--output", type=Path, required=True)
args = parser.parse_args()
if bool(args.station) != bool(args.catalog) or bool(args.epoch) != bool(args.catalog):
    parser.error("Provide station, epoch and catalog together.")
if args.reviewed_utc and (
    not args.catalog or not 946684800 <= args.reviewed_utc < 4102444800
):
    parser.error(
        "An independent UTC anchor requires a private profile and a valid timestamp."
    )
os.umask(0o077)
args.output.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory() as td:
    sample = Path(td) / "sample.csv"
    sample.write_text(
        "uid,ticket,person,order,start,until\n"
        "01020304,WO1-00000000000000000000000000000001,101,401,946684800,4102444800\n"
    )
    content = render(
        args.catalog or sample, args.station or "1", args.epoch or "1", False, False
    )
    with tempfile.NamedTemporaryFile("w", dir=args.output.parent, delete=False) as out:
        for line in content.splitlines():
            if not line.startswith("constexpr bool"):
                out.write(line + "\n")
        out.write(f"constexpr uint32_t reviewedUTC = {args.reviewed_utc}u;\n")
        out.write(f"constexpr bool synthetic = {str(not args.catalog).lower()};\n")
    os.replace(out.name, args.output)
