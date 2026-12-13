"""Recalculate the 100-board, ex-freight budget. All inputs are USD except FX."""

import argparse
import csv
from decimal import Decimal
from pathlib import Path


def estimate(fx: Decimal) -> None:
    """Separate distributor prices from allowances and conversion costs."""
    if not fx.is_finite() or fx <= 0:
        raise ValueError("Use positive BRL per USD")
    known, other = Decimal(0), Decimal(0)
    counts = {"SMT": 0, "THT": 0}
    with Path(__file__).with_name("BOM-100.csv").open() as source:
        for row in csv.DictReader(source):
            amount = int(row["per_board"])
            counts[row["technology"]] += amount
            price = amount * Decimal(row["usd_each"])
            if row["source"]:
                known += price
            else:
                other += price
    # Price factors are sensitivity assumptions. These are not vendor bids.
    cases = [
        ("Lower", "0.90", "0.80", 10, 14, 5, 250),
        ("Base", "1.00", "1.00", 16, 23, 8, 500),
        ("Upper", "1.20", "1.35", 26, 38, 15, 1000),
    ]
    print(f"Per board {counts}, USD listed {known:.5f}, allowed {other:.5f}")
    print("Scenario,PartsUSD,PCB,Assembly,Test,SetupLot,USD100,BRL100,BRLeach")
    for name, factor, margin, pcb, assembly, test, setup in cases:
        parts = known * Decimal(factor) + other * Decimal(margin)
        total = (parts + pcb + assembly + test) * 100 + setup
        print(
            f"{name},{parts:.5f},{pcb},{assembly},{test},{setup},"
            f"{total:.2f},{total * fx:.2f},{total * fx / 100:.2f}"
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--brl-per-usd", type=Decimal, default=Decimal("5.50"))
    estimate(cli.parse_args().brl_per_usd)
