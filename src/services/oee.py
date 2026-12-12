"""Read-only B1 reporting. Session counters are cumulative, never additive per event."""

import math
import time
import tomllib
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

Row = dict[str, Any]


@dataclass(frozen=True)
class Plan:
    """Scheduled productive seconds and ideal seconds per part for one order."""

    planned_s: int
    ideal_cycle_s: float


def read_plan(path: Path) -> dict[tuple[int, int], Plan]:
    """Load a local, explicit station/order plan. Reject ambiguous configuration."""
    with path.open("rb") as file:
        data = tomllib.load(file)
    plans: dict[tuple[int, int], Plan] = {}
    if set(data) != {"plan"} or not isinstance(data["plan"], list):
        raise ValueError("Expected a list of plan entries")
    for entry in data["plan"]:
        if not isinstance(entry, dict) or set(entry) != {
            "station",
            "order",
            "planned_s",
            "ideal_cycle_s",
        }:
            raise ValueError("Invalid plan entry")
        station, order = entry["station"], entry["order"]
        planned, cycle = entry["planned_s"], entry["ideal_cycle_s"]
        if (
            type(station) is not int
            or not 1 <= station <= 25
            or type(order) is not int
            or not 1 <= order < 2**32
            or type(planned) is not int
            or not 1 <= planned < 2**32
            or type(cycle) not in (int, float)
            or not 0 < cycle <= planned
            or (station, order) in plans
        ):
            raise ValueError("Invalid or duplicate production plan")
        plans[station, order] = Plan(planned, float(cycle))
    return plans


def factors(run_s: int, total: int, rejects: int, plan: Plan | None) -> Row:
    """Return unrounded fractions. Never cap an inconsistent measurement at 100%."""
    if plan is None:
        return {"reason": "no_plan"}
    if not 0 < plan.ideal_cycle_s <= plan.planned_s or not 0 <= run_s <= plan.planned_s:
        return {"reason": "check_plan"}
    if not 0 <= rejects <= total:
        return {"reason": "check_counts"}
    if not run_s or not total:
        return {"reason": "no_output"}
    ideal_s = total * plan.ideal_cycle_s
    if ideal_s > run_s and not math.isclose(ideal_s, run_s):
        return {"reason": "check_cycle"}
    return {
        "availability": run_s / plan.planned_s,
        "performance": ideal_s / run_s,
        "quality": (total - rejects) / total,
        "oee": (total - rejects) * plan.ideal_cycle_s / plan.planned_s,
        "reason": None,
    }


def _signal(current: Row | None, now: int) -> Row:
    if not current:
        return {"link": "unknown", "state": "unknown", "age_s": None}
    flags = current["flags"]
    age = now - min(current["utc"], current["received"])
    if (
        flags & 32
        or not current["utc"]
        or current["utc"] > now
        or current["received"] > now
    ):
        return {"link": "unknown", "state": "unknown", "age_s": None}
    link = "offline" if age >= 3900 else "stale" if age >= 2100 else "online"
    state = "unknown"
    if link == "online" and not (current["frozen"] or current["gap"] or flags & 128):
        state = "fault" if flags & 8 else "running" if flags & 1 else "stopped"
    return {"link": link, "state": state, "age_s": age}


def _station(
    number: int, rows: list[Row], plans: dict[tuple[int, int], Plan], now: int
) -> Row:
    current = next((x for x in reversed(rows) if x["current"]), None)
    result: Row = {"station": f"M{number:02}", **_signal(current, now)}
    history = [x for x in rows if not x["current"]]
    if any(x["frozen"] or x["gap"] for x in rows):
        return result | {"reason": "gap"}
    begin = next(
        (i for i in reversed(range(len(history))) if history[i]["kind"] == 1), None
    )
    if begin is None:
        return result | {"reason": "no_session"}
    session = history[begin:]
    first = last = session[0]
    withdrawn = running = False
    for index, row in enumerate(session):
        kind, flags = row["kind"], row["flags"]
        # A veto on a rising edge emits Fault instead of Running. Only Running
        # opens a credited interval, which can then coast through to Stopped.
        if (
            row["seq"] != first["seq"] + index
            or row["epoch"] != first["epoch"]
            or kind == 7
            or flags & (32 | 128)
            or (kind == 2 and (running or withdrawn or flags & 15 != 7))
            or (kind == 3 and (not running or flags & 1))
            or (kind == 4 and running)
            or (kind != 2 and flags & 1 and not running)
            or (not running and row["run_s"] != last["run_s"])
            or row["utc"] <= 0
            or row["utc"] < last["utc"]
            or row["utc"] > now
            or not row["operator"]
            or not row["order"]
            or row["operator"] != first["operator"]
            or row["order"] != first["order"]
            or any(row[key] < last[key] for key in ("run_s", "total", "rejects"))
        ):
            return result | {"reason": "inconsistent"}
        withdrawn |= kind in (5, 12)
        if kind in (2, 3):
            running = kind == 2
        last = row
        if kind == 4:
            break
    run, total, rejects = last["run_s"], last["total"], last["rejects"]
    elapsed = last["utc"] - first["utc"]
    if (
        run > elapsed + 1
        or min(run, total, rejects) < 0
        or rejects > total
        or any(first[key] for key in ("run_s", "total", "rejects"))
    ):
        return result | {"reason": "inconsistent"}
    plan = plans.get((number, last["order"]))
    result.update(
        {
            "operator": last["operator"],
            "order": last["order"],
            "run_s": run,
            "total": total,
            "rejects": rejects,
            "good": total - rejects,
            "start": first["utc"],
            "as_of": last["utc"],
            "active": last["kind"] != 4,
            "idle_s": max(elapsed - run, 0),
            "seq": last["seq"],
            "epoch": last["epoch"],
            **(asdict(plan) if plan else {}),
        }
    )
    return result | factors(run, total, rejects, plan)


def report(
    rows: Iterable[Row], plans: dict[tuple[int, int], Plan], now: int, source: str
) -> Row:
    """Build the 25-station view and a time-weighted score over eligible sessions."""
    grouped: dict[int, list[Row]] = defaultdict(list)
    for row in rows:
        grouped[row["station"]].append(row)
    stations = [_station(i, grouped[i], plans, now) for i in range(1, 26)]
    eligible = [row for row in stations if row["reason"] is None]
    rollup: Row = {"eligible": len(eligible)}
    if eligible:
        planned = sum(r["planned_s"] for r in eligible)
        run = sum(r["run_s"] for r in eligible)
        ideal = sum(r["ideal_cycle_s"] * r["total"] for r in eligible)
        productive = sum(r["ideal_cycle_s"] * r["good"] for r in eligible)
        rollup.update(
            oee=productive / planned,
            availability=run / planned,
            performance=ideal / run,
            quality=productive / ideal,
            run_s=run,
            planned_s=planned,
            ideal_s=ideal,
            productive_s=productive,
        )
    return {"source": source, "now": now, "summary": rollup, "stations": stations}


def _sample(now: int) -> tuple[list[Row], dict[tuple[int, int], Plan]]:
    rows: list[Row] = []
    plans = {}
    for number in range(1, 26):
        order = 8200 + number
        flags = 8 if number in {6, 18} else 0 if number in {4, 8, 13, 16, 22} else 7
        age = {11: 4600, 24: 2800}.get(number, 15 + (number * 37) % 760)
        run_s = (
            2250 - (number * 113) % 640 if flags != 7 else 2340 + (number * 73) % 301
        )
        total = int(run_s * (0.85 + (number * 11 % 14) / 100) / 10)
        base = {
            "station": number,
            "operator": 100 + number,
            "order": order,
            "epoch": 1,
            "gap": False,
            "frozen": False,
            "current": False,
            "received": now - age,
        }
        first = base | {
            "kind": 1,
            "seq": 1,
            "utc": now - age - 2700,
            "run_s": 0,
            "total": 0,
            "rejects": 0,
            "flags": 6,
        }
        start = first | {"kind": 2, "seq": 2, "flags": 7, "utc": now - age - run_s}
        last = base | {
            "kind": 10 if flags & 1 else 3,
            "seq": 3,
            "utc": now - age,
            "run_s": run_s,
            "total": total,
            "rejects": number * 7 % 10,
            "flags": flags,
        }
        rows.extend((first, start, last, last | {"current": True}))
        if number != 19:
            plans[number, order] = Plan(2700, 10)
    return rows, plans


def dashboard(source: Path | None, plan: Path | None) -> Row:
    """Read a registered B1 store or generate an explicitly separate sample."""
    now = int(time.time())
    if source is None:
        rows, plans = _sample(now)
        return report(rows, plans, now, "demo")
    from src.repositories.b1_store import read_observations

    if not source.is_file():
        raise ValueError("B1 source unavailable")
    observations = read_observations(source)
    provenance = {row["synthetic"] for row in observations}
    if len(provenance) > 1:
        raise ValueError("Mixed production and synthetic streams")
    label = "synthetic" if provenance == {True} else "database"
    if plan is not None:
        plans = read_plan(plan)
    elif label == "synthetic":
        plans = {(i, 900 + i): Plan(2700, 10) for i in range(1, 26)}
    else:
        plans = {}
    return report(observations, plans, now, label)
