"""F9 department load and overload alerts: thresholds, change detection, publish + audit, /api/ops/live."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, select

from nexus.api import create_app
from nexus.config import get_settings
from nexus.db.models import AuditRow, IntakeRecordRow, QueueItemRow, TriageHistoryRow
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.opsdata import compute_visits
from nexus.features.l3.overload import LiveLoad, OverloadWatcher, department_load, live_load

NOW = datetime(2026, 8, 25, 10, 30)
GM = "General Medicine"


def _row(
    i: int, minutes_ago: float, dept: str = GM, level: str = "4", status: str = "waiting"
) -> QueueItemRow:
    ts = NOW - timedelta(minutes=minutes_ago)
    return QueueItemRow(
        visit_id=f"V{i:04d}",
        level=level,
        triaged_level=level,
        department=dept,
        red_flags="",
        arrival_ts=ts,
        status=status,
        updated_at=ts,
    )


def _gm(rows: list[QueueItemRow]) -> Any:
    ocfg = feature_cfg(get_settings(), "overload")
    return next(
        d for d in department_load(rows, NOW, get_settings().policy, ocfg).departments if d.department == GM
    )


def test_config_covers_every_department() -> None:
    ocfg = feature_cfg(get_settings(), "overload")
    assert set(ocfg["capacity_per_hour"]) == set(get_settings().departments.departments)
    assert ocfg["busy_at"] < ocfg["overloaded_at"]


@pytest.mark.parametrize(
    ("n", "status"),
    [(0, "ok"), (67, "ok"), (68, "busy"), (84, "busy"), (85, "overloaded"), (120, "overloaded")],
)
def test_status_thresholds(n: int, status: str) -> None:
    gm = _gm([_row(i, minutes_ago=i * 50 / max(n, 1)) for i in range(n)])  # all inside the last hour
    assert gm.in_window == n
    assert gm.capacity == 85
    assert gm.status == status
    assert (gm.suggestion is None) == (status == "ok")
    assert gm.suggestion_key == (None if status == "ok" else "default")


def test_window_counts_only_the_last_hour_of_queue_time() -> None:
    rows = [
        _row(1, 30),
        _row(2, 59.9),
        _row(3, 61),
        _row(4, -5),
        _row(5, 10, dept="ENT"),
        _row(6, 20, status="seen"),
        _row(7, 25, level="2"),
    ]
    gm = _gm(rows)
    assert (
        gm.in_window == 4
    )  # 30, 59.9, the seen one at 20 and the Level 2 at 25; not 61 min ago, not the future one
    assert gm.waiting == 4  # still waiting: 30, 59.9, 61 and the Level 2 (the future one hasn't arrived)
    assert gm.oldest_wait_min == 61.0
    assert gm.overdue == 1  # only the Level 2, past its 15 min target; Level 4's target is 2 h
    assert gm.load == round(4 / 85, 3)


def test_most_loaded_departments_come_first() -> None:
    rows = [_row(i, 5, dept="Cardiology") for i in range(4)] + [_row(10 + i, 5) for i in range(10)]
    ocfg = feature_cfg(get_settings(), "overload")
    first = department_load(rows, NOW, get_settings().policy, ocfg).departments[0]
    assert (first.department, first.status) == ("Cardiology", "overloaded")


@pytest.fixture
def app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[FastAPI]:
    async def idle(self: OverloadWatcher, app: FastAPI, stop: asyncio.Event) -> None:
        await stop.wait()

    # The lifespan starts the real watcher; keep it idle so only the test's own watcher audits.
    real_run = OverloadWatcher.run
    monkeypatch.setattr(OverloadWatcher, "run", idle)
    app = create_app(db_path=tmp_path / "overload.db")
    with TestClient(app):
        monkeypatch.setattr(OverloadWatcher, "run", real_run)  # started idle; tests get the real loop
        yield app


def _insert(app: FastAPI, rows: list[QueueItemRow]) -> None:
    db = app.state.db
    with db.write_lock, db.sessions() as s, s.begin():
        s.add_all(rows)


def test_watcher_publishes_and_audits_only_changes(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[dict[str, Any]] = []
    monkeypatch.setattr(app.state.hub, "publish", events.append)
    monkeypatch.setattr(app.state.clock, "now", lambda: NOW)
    watcher = OverloadWatcher()
    assert watcher.check(app) == []

    _insert(app, [_row(i, i * 0.5) for i in range(90)])
    changes = watcher.check(app)
    assert [(c.department, c.before, c.after) for c in changes] == [(GM, "ok", "overloaded")]
    assert events[-1]["type"] == "overload.changed"
    assert events[-1]["changes"][0]["after"] == "overloaded"
    with app.state.db.sessions() as s:
        audit = s.scalars(select(AuditRow).where(AuditRow.action == "overload_changed")).all()
    assert len(audit) == 1
    assert audit[0].actor_role == "system"
    assert "General Medicine: ok -> overloaded" in audit[0].reason
    assert "simulated" in audit[0].reason

    assert watcher.check(app) == []  # no change, nothing published
    assert len(events) == 1

    with app.state.db.write_lock, app.state.db.sessions() as s, s.begin():
        s.execute(delete(QueueItemRow).where(QueueItemRow.visit_id >= "V0020"))
    assert [(c.before, c.after) for c in watcher.check(app)] == [("overloaded", "ok")]


def test_live_endpoint(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app.state.clock, "now", lambda: NOW)
    _insert(app, [_row(i, 1) for i in range(70)])
    body = TestClient(app).get("/api/ops/live").json()
    assert body["capacity_simulated"] is True
    assert body["window_min"] == 60
    assert len(body["departments"]) == 13
    assert body["departments"][0]["department"] == GM
    assert body["departments"][0]["status"] == "busy"
    assert "desk" in body["departments"][0]["suggestion"]
    assert body["departments"][0]["suggestion_key"] == "default"


def test_casualty_has_its_own_suggestion() -> None:
    ocfg = feature_cfg(get_settings(), "overload")
    rows = [_row(i, minutes_ago=1, dept="Emergency/Casualty") for i in range(20)]
    er = next(
        d
        for d in department_load(rows, NOW, get_settings().policy, ocfg).departments
        if d.department == "Emergency/Casualty"
    )
    assert er.status == "overloaded"
    assert er.suggestion_key == "Emergency/Casualty"
    assert er.suggestion is not None
    assert "on-call" in er.suggestion


def test_run_loop_checks_until_stopped(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[int] = []
    watcher = OverloadWatcher()
    empty = LiveLoad(now=NOW, window_min=60, departments=[])
    monkeypatch.setattr(watcher, "evaluate", lambda _app: (calls.append(1), ([], empty))[1])

    async def go() -> None:
        stop = asyncio.Event()
        task = asyncio.create_task(watcher.run(app, stop))
        await asyncio.sleep(0.05)
        stop.set()
        await asyncio.wait_for(task, timeout=2)

    asyncio.run(go())
    assert calls == [1]


def test_capacities_trip_only_at_busy_hours_of_the_pack(real_data: Path) -> None:
    """Sanity check of the team-chosen numbers: General Medicine is ok most hours, not overloaded all day."""
    busy_weekdays = {"2026-08-10", "2026-08-11", "2026-08-12", "2026-08-13"}  # Mon-Thu of a train week
    v = compute_visits(get_settings(), busy_weekdays)
    v = v[v["department"] == GM]
    per_hour = v.groupby(["opd_date", "hour"]).size()
    assert 0 < float((per_hour >= 85).mean()) < 0.25


def test_seen_patients_gone_from_the_queue_still_count(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    """triage_history + intake_records: a visit seen and removed from the queue stays in the window."""
    monkeypatch.setattr(app.state.clock, "now", lambda: NOW)
    db = app.state.db
    with db.write_lock, db.sessions() as s, s.begin():
        for i in range(70):
            vid = f"H{i:04d}"
            arrival = (NOW - timedelta(minutes=5)).isoformat()
            s.add(
                IntakeRecordRow(
                    visit_id=vid,
                    record_json=json.dumps({"visit_id": vid, "arrival_ts": arrival}),
                    created_at=NOW,
                )
            )
            s.add(
                TriageHistoryRow(
                    visit_id=vid,
                    result_json=json.dumps({"department": "Paediatrics"}),
                    created_at=NOW,
                    source="replay",
                )
            )
            s.add(
                TriageHistoryRow(
                    visit_id=vid, result_json=json.dumps({"department": GM}), created_at=NOW, source="recheck"
                )
            )
        old = (NOW - timedelta(minutes=90)).isoformat()
        s.add(IntakeRecordRow(visit_id="OLD", record_json=json.dumps({"arrival_ts": old}), created_at=NOW))
        s.add(
            TriageHistoryRow(
                visit_id="OLD", result_json=json.dumps({"department": GM}), created_at=NOW, source="replay"
            )
        )
    gm = next(d for d in live_load(app).departments if d.department == GM)
    assert gm.in_window == 70  # latest triage wins (GM, not Paediatrics); the 90-min-old visit is outside
    assert gm.waiting == 0
    assert gm.status == "busy"
