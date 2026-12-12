"""Exercise B1 session integrity and time-weighted projections without a machine."""

from pathlib import Path

import pytest

from src.services.oee import Plan, dashboard, factors, read_plan, report

NOW = 1_800_000_000
PLANS = {(1, 101): Plan(1000, 3.0)}


def session() -> list[dict]:
    """Build one completed session and its later idle heartbeat."""
    base = {
        "station": 1,
        "order": 101,
        "operator": 17,
        "epoch": 9,
        "received": NOW,
        "gap": False,
        "frozen": False,
        "current": False,
        "synthetic": False,
    }
    rows = [
        (1, 6, 0, 0, 0, 0),
        (2, 7, 100, 0, 0, 0),
        (10, 7, 400, 300, 60, 4),
        (12, 1, 899, 799, 199, 9),
        (3, 0, 900, 800, 200, 10),
        (4, 0, 1000, 800, 200, 10),
    ]
    events = [
        base
        | {
            "seq": index,
            "kind": kind,
            "flags": flags,
            "utc": NOW - 1000 + second,
            "run_s": run,
            "total": total,
            "rejects": rejects,
        }
        for index, (kind, flags, second, run, total, rejects) in enumerate(rows, 1)
    ]
    events.append(
        events[0]
        | {
            "kind": 0,
            "current": True,
            "utc": NOW,
            "flags": 0,
            "operator": 0,
            "order": 0,
            "seq": 6,
        }
    )
    return events


def test_weighted_fleet_and_no_double_counting() -> None:
    first = session()
    second = [r | {"station": 2} for r in first]
    result = report(first + second, PLANS | {(2, 101): Plan(2000, 2)}, NOW, "test")
    station = result["stations"][0]
    assert station["run_s"] == 800 and station["idle_s"] == 200
    assert station["good"] == 190 and station["rejects"] == 10
    assert station["availability"] == 0.8 and station["performance"] == 0.75
    assert station["quality"] == 0.95 and station["oee"] == 0.57
    assert station["state"] == "stopped" and not station["active"]
    summary = result["summary"]
    assert summary["eligible"] == 2
    assert summary["oee"] == pytest.approx(190 * (3 + 2) / 3000)
    assert summary["oee"] == pytest.approx(
        summary["availability"] * summary["performance"] * summary["quality"]
    )
    assert result["stations"][2]["reason"] == "no_session"


@pytest.mark.parametrize(
    ("lag", "link"), [(0, "online"), (2100, "stale"), (3900, "offline")]
)
def test_connectivity_is_distinct_from_history(lag: int, link: str) -> None:
    rows = session()
    rows[-1]["flags"] = 1
    rows[-1]["utc"] -= lag
    row = report(rows, PLANS, NOW, "test")["stations"][0]
    assert row["link"] == link
    assert row["state"] == ("running" if not lag else "unknown")
    assert row["oee"] == 0.57


@pytest.mark.parametrize(
    "change",
    [
        {"gap": True},
        {"frozen": True},
        {"order": 99},
        {"epoch": 10},
        {"seq": 888},
        {"flags": 32},
        {"flags": 128},
        {"operator": 888},
        {"utc": NOW + 10},
        {"kind": 7},
        {"total": 999},
        {"run_s": 999},
    ],
)
def test_inconsistent_session_is_not_credited(change: dict) -> None:
    rows = session()
    rows[2].update(change)
    result = report(rows, PLANS, NOW, "test")
    assert result["stations"][0]["reason"] in {"gap", "inconsistent"}
    assert "oee" not in result["summary"]


def test_unauthorized_start_and_badge_loss() -> None:
    rows = session()
    rows[1]["flags"] = 1
    assert report(rows, PLANS, NOW, "test")["summary"]["eligible"] == 0
    rows = session()
    rows[4].update(kind=2, flags=7)
    assert report(rows, PLANS, NOW, "test")["summary"]["eligible"] == 0


def test_latest_session_only() -> None:
    old = [r | {"utc": r["utc"] - 2000} for r in session()[:-1]]
    new = [r | {"seq": r["seq"] + 6, "order": 102} for r in session()[:3]]
    current = new[-1] | {"current": True, "flags": 8}
    data = report(old + new + [current], PLANS | {(1, 102): Plan(1000, 3)}, NOW, "test")
    assert data["stations"][0]["total"] == 60
    assert data["stations"][0]["active"] and data["stations"][0]["state"] == "fault"
    assert data["summary"]["eligible"] == 1


def test_missing_and_impossible_factors() -> None:
    assert factors(0, 0, 0, None) == {"reason": "no_plan"}
    assert factors(0, 0, 0, Plan(100, 2)) == {"reason": "no_output"}
    assert factors(20, 11, 1, Plan(100, 2)) == {"reason": "check_cycle"}
    assert factors(20, 1, 2, Plan(100, 2)) == {"reason": "check_counts"}
    assert factors(20, 1, 1, Plan(0, 2)) == {"reason": "check_plan"}
    assert factors(20, 1, 1, Plan(20, 2))["oee"] == 0


def test_production_inputs_never_default_to_sample_plans(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "station.sqlite"
    with pytest.raises(ValueError):
        dashboard(source, None)
    source.touch()
    monkeypatch.setattr(
        "src.repositories.b1_store.read_observations", lambda _: session()
    )
    monkeypatch.setattr("src.services.oee.time.time", lambda: NOW)
    assert dashboard(source, None)["stations"][0]["reason"] == "no_plan"
    plan = tmp_path / "shift.toml"
    record = "[[plan]]\nstation=1\norder=101\nplanned_s=1000\nideal_cycle_s=3.0\n"
    plan.write_text(record)
    result = dashboard(source, plan)
    assert result["source"] == "database"
    assert result["summary"]["oee"] == 0.57
    for invalid in (
        record + record,
        record.replace("3.0", "nan"),
        record.replace("station=1", "station=true"),
        "",
        "[[plan]]\nplanned_s=0",
    ):
        plan.write_text(invalid)
        with pytest.raises(ValueError):
            read_plan(plan)


@pytest.mark.parametrize("veto", [12, 5, None])
def test_run_rising_with_veto_is_excluded(veto: int | None) -> None:
    """A veto can emit BadgeLoss + Fault, two Faults, or just Fault for END."""
    opened, start, _, _, stop, end, _ = session()
    fault = start | {"kind": 5, "flags": 17}
    rows = [opened]
    if veto is not None:
        rows.append(fault | {"kind": veto})
    rows.extend([fault, stop, end])
    events = [row | {"seq": i} for i, row in enumerate(rows, 1)]
    result = report(events, PLANS, NOW, "test")
    assert result["stations"][0]["reason"] == "inconsistent"
    assert result["summary"] == {"eligible": 0}


@pytest.mark.parametrize("veto", [12, 5])
def test_measured_stop_after_authorized_run_is_still_credited(veto: int) -> None:
    rows = session()
    rows[3]["kind"] = veto
    row = report(rows, PLANS, NOW, "test")["stations"][0]
    assert rows[3]["run_s"] == 799
    assert row["run_s"] == 800 and row["oee"] == 0.57


def test_an_earlier_completed_run_cannot_authorize_a_later_fault_edge() -> None:
    opened, start, checkpoint, _, stop, end, _ = session()
    paused = checkpoint | {"kind": 3, "flags": 6}
    fault = paused | {"kind": 5, "flags": 1, "seq": 4, "utc": NOW - 599}
    rows = [opened, start, paused, fault, stop, end]
    assert report(rows, PLANS, NOW, "test")["stations"][0]["reason"] == "inconsistent"
