"""Command line entry point for the Linux commissioning bench."""

import argparse
import json
import sys
from pathlib import Path

from src.services.scenario import run


def main() -> None:
    """Run the synthetic fixture and save a machine-readable station report."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for local results")
    parser.add_argument("--mqtt", action="store_true", help="use the loopback broker")
    parser.add_argument("--stations", type=int, default=25)
    args = parser.parse_args()
    records = run(args.output, mqtt=args.mqtt, count=args.stations)
    report = args.output / "report.json"
    report.write_text(json.dumps(records, indent=2) + "\n")
    sys.stdout.write(f"{len(records)} stations verified. Report saved in {report}\n")


if __name__ == "__main__":
    main()
