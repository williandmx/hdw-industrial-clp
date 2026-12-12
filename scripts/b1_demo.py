"""Verify the B1 MQTT → SQLite → OEE path and publish only a complete demo."""

import fcntl
import logging
import os
import re
from datetime import UTC, datetime
from math import isclose
from pathlib import Path

from src.services.b1_network import demo
from src.services.oee import dashboard


def check_dashboard(database: Path) -> None:
    """Compare the persisted view to the expected synthetic 25-station batch."""
    result = dashboard(database, None)
    summary = result["summary"]
    rows = result["stations"]
    if (
        result["source"] != "synthetic"
        or summary["eligible"] != 25
        or summary["run_s"] != 60_000
        or summary["planned_s"] != 67_500
        or not isclose(summary["oee"], 49_610 / 67_500)
        or sum(row["total"] for row in rows) != 5_073
        or sum(row["rejects"] for row in rows) != 112
        or any(
            row["seq"] != 8
            or row["run_s"] != 2400
            or row["idle_s"] != 300
            or row["active"]
            or row["state"] != "stopped"
            for row in rows
        )
    ):
        raise RuntimeError("Unexpected OEE report for the synthetic B1 batch")
    logging.getLogger(__name__).info(
        "Verified 25 sessions, 5,073 parts, 112 rejects, %.2f%% OEE",
        100 * summary["oee"],
    )


def run(build: Path) -> None:
    """Preserve each database and atomically update the lab's latest-result link."""
    build.mkdir(exist_ok=True)
    latest = build / "b1-demo.sqlite"
    with (build / "b1-demo.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if latest.is_symlink():
            if not re.fullmatch(
                r"b1-demo-\d{8}T\d{6}-\d{6}Z\.sqlite", str(latest.readlink())
            ):
                raise SystemExit(
                    f"Preserving unfamiliar symlink {latest}. Move it before retrying."
                )
        elif latest.exists():
            raise SystemExit(f"Preserving {latest}. Move this file before retrying.")
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S-%fZ")
        database = build / f"b1-demo-{stamp}.sqlite"
        demo(database)
        check_dashboard(database)
        link = database.with_suffix(".link")
        link.symlink_to(database.name)
        link.replace(latest)
        logging.getLogger(__name__).info(
            "%s points to %s. Start the dashboard with make oee.", latest, database
        )


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    os.umask(0o077)
    run(Path("build"))
