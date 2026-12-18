"""F35 digital twin: the default scenario is today's simulator (pinned), and scenarios move waits the right way."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from nexus.api import create_app
from nexus.config import Settings, get_settings
from nexus.db.models import AuditRow
from nexus.features.l3.config import feature_cfg
from nexus.sim.twin import BreakWindow, RosterBlock, Scenario, Surge, duty, run_scenario
from tests.features.test_sim_regression import DAY, PINS, _digest, _true_levels, busy_day

TCFG: dict[str, Any] = {
    "opd_close": "14:00",
    "nurse_minutes": 0.5,
    "jitter_min": 5,
    "surge_spread_min": 10,
    "queue_step_min": 15,
}


def _fixture(env: Settings, data_dir: Path) -> tuple[pd.DataFrame, dict[str, str]]:
    log = pd.read_csv(data_dir / env.paths.files["arrival_log"], dtype={"visit_id": str, "opd_date": str})
    return busy_day(log), _true_levels(data_dir, env)


def _pinned(case: str, log: pd.DataFrame, levels: dict[str, str], cfg: Settings) -> None:
    pins = json.loads(PINS.read_text())[case]
    for policy in ("fcfs", "nexus"):
        _, full = run_scenario(log, levels, Scenario(date=DAY, policy=policy), cfg, TCFG)
        assert _digest(full) == pins[policy], (
            f"{case} {policy}: the twin's default scenario differs from the pinned simulator"
        )


def test_default_scenario_equals_pinned_fixture(synthetic_env: Settings, synthetic_data_dir: Path) -> None:
    log, levels = _fixture(synthetic_env, synthetic_data_dir)
    _pinned("fixture/true_levels/busy_day", log, levels, synthetic_env)


def test_default_scenario_equals_pinned_pack(real_data: Path) -> None:
    cfg = get_settings()
    log = pd.read_csv(real_data / cfg.paths.files["arrival_log"], dtype={"visit_id": str, "opd_date": str})
    _pinned(
        f"pack/true_levels/{DAY}",
        log[log["opd_date"] == DAY].reset_index(drop=True),
        _true_levels(real_data, cfg),
        cfg,
    )


def test_scenarios_move_waits_the_right_way(synthetic_env: Settings, synthetic_data_dir: Path) -> None:
    log, levels = _fixture(synthetic_env, synthetic_data_dir)

    def run(**kw: Any) -> Any:
        return run_scenario(log, levels, Scenario(date=DAY, **kw), synthetic_env, TCFG)[0]

    base, fcfs = run(), run(policy="fcfs")
    one = run(doctors=1)
    assert one.result.all_wait_p90_min > base.result.all_wait_p90_min
    assert one.result.emergency_wait_p90_min >= base.result.emergency_wait_p90_min
    surge_f, surge_n = run(policy="fcfs", surge=Surge(at="10:00", n=20)), run(surge=Surge(at="10:00", n=20))
    assert surge_f.synthetic_patients == surge_n.synthetic_patients == 20
    assert surge_f.result.emergency_wait_median_min > fcfs.result.emergency_wait_median_min
    assert surge_n.surge_wait_median is not None
    assert surge_f.surge_wait_median is not None
    assert surge_n.surge_wait_median < surge_f.surge_wait_median
    more = run(roster=[RosterBlock(start="08:00", end="12:00", doctors=4)])
    assert more.result.all_wait_p90_min <= base.result.all_wait_p90_min
    assert run(consult_multiplier=1.5).result.all_wait_p90_min > base.result.all_wait_p90_min
    assert run(arrival_multiplier=0.5).result.n_patients == round(len(log) * 0.5)
    assert run(arrival_multiplier=1.5, seed=3).result == run(arrival_multiplier=1.5, seed=3).result  # seeded
    nurse = run(nurses=1)
    assert nurse.stages.nurse_p90 > 0
    assert min(nurse.result.wait_by_level_median_min.values()) >= 0.5  # every patient spends 30 s at the desk


def test_duty_roster_break_and_shift() -> None:
    s = Scenario(doctors=2, roster=[RosterBlock(start="09:00", end="11:00", doctors=3)],
                 break_window=BreakWindow(start="12:00", minutes=30, doctors_off=1), open_shift_min=15)  # fmt: skip
    d = duty(s, "08:00")
    m = 60_000
    assert [d.on(t * m) for t in (0, 15, 60, 179, 180, 240, 269, 270)] == [0, 2, 3, 3, 2, 1, 1, 2]
    assert d.next_start(2, 0) == 60 * m
    assert d.next_start(2, 180 * m) > 10**15  # the third doctor never comes back
    assert d.next_start(1, 240 * m) == 270 * m


@pytest.fixture
def app(synthetic_env: Settings, tmp_path: Path) -> Iterator[FastAPI]:
    app = create_app(db_path=tmp_path / "twin.db")
    with TestClient(app):
        yield app


def test_api_run_save_list_delete_and_optimise(app: FastAPI) -> None:
    c = TestClient(app)
    base = c.post("/api/twin/run", json={"date": DAY}).json()
    sim = c.get("/api/simulation", params={"date": DAY}).json()["nexus"]
    for k in ("n_patients", "emergency_wait_median_min", "emergency_wait_p90_min", "all_wait_p90_min"):
        assert base["result"][k] == sim[k]
    assert base["simulated"] is True
    assert base["result"]["timeline_sample"] == []
    assert {"utilisation", "stages", "queue", "doctor_hours"} <= base.keys()

    saved = c.post(
        "/api/twin/scenarios",
        json={
            "scenario": {"date": DAY, "name": "surge", "surge": {"at": "10:00", "n": 10}},
            "role": "doctor",
        },
    )
    assert saved.status_code == 200, saved.text
    sid = saved.json()["id"]
    assert saved.json()["summary"]["synthetic_patients"] == 10
    listed = c.get("/api/twin/scenarios").json()
    assert [s["id"] for s in listed] == [sid]
    assert c.post(f"/api/twin/scenarios/{sid}/delete", json={"role": "doctor"}).status_code == 200
    assert c.get("/api/twin/scenarios").json() == []
    assert c.post(f"/api/twin/scenarios/{sid}/delete", json={}).status_code == 404
    with app.state.db.sessions() as s:
        actions = [(a.action, a.actor_role) for a in s.scalars(select(AuditRow))]
    assert ("twin_save", "doctor") in actions
    assert ("twin_delete", "doctor") in actions

    opt = c.post("/api/twin/optimise", json={"scenario": {"date": DAY}, "all_p90_max": 600}).json()
    assert opt["brief"]["doctors"] == 2
    assert opt["best"] is not None
    assert opt["best"]["meets"] is True
    assert opt["best"]["doctor_hours"] == min(x["doctor_hours"] for x in opt["candidates"] if x["meets"])

    assert c.post("/api/twin/run", json={"date": "2031-01-01"}).status_code == 404
    assert c.post("/api/twin/run", json={"date": DAY, "doctors": 0}).status_code == 422
    cfg = c.get("/api/twin/config").json()
    assert cfg["emergency_p90_max"] == feature_cfg(get_settings(), "twin")["optimise"]["emergency_p90_max"]
