"""F21 daily briefing: escaping, empty sections left out, sections that appear when their tables fill."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import Settings
from nexus.db.models import AlertRow, FeatureRecordRow, IntakeRecordRow, QueueItemRow
from nexus.features.l3.overload import EPISODE_KIND
from tests.features.test_sim_regression import DAY

EVIL = '<script>alert("x")</script> & "chest pain"'


@pytest.fixture
def app(synthetic_env: Settings, tmp_path: Path) -> Iterator[FastAPI]:
    app = create_app(db_path=tmp_path / "briefing.db")
    with TestClient(app):
        yield app


def _get(app: FastAPI, date: str = DAY) -> str:
    res = TestClient(app).get(f"/api/briefing?date={date}")
    assert res.status_code == 200, res.text
    assert res.headers["content-type"].startswith("text/html")
    return res.text


def test_day_sections_and_empty_ones_left_out(app: FastAPI) -> None:
    html = _get(app)
    assert f"Daily OPD briefing · {DAY}" in html
    assert "Arrivals" in html
    assert "Level mix" in html
    assert "simulated" in html  # the FCFS vs Nexus wait
    for absent in ("Open at close", "Emergency alerts", "overload episodes", "Re-check compliance"):
        assert absent not in html
    assert "@page{size:A4" in html


def test_escapes_a_complaint_with_a_script(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    now = datetime(2026, 8, 25, 11, 0)
    monkeypatch.setattr(app.state.clock, "now", lambda: now)
    db = app.state.db
    with db.write_lock, db.sessions() as s, s.begin():
        s.add(QueueItemRow(visit_id="V<1>", level="2", triaged_level="2", department="General <b>Medicine</b>",
                           red_flags="", arrival_ts=now - timedelta(minutes=40), status="waiting", updated_at=now))  # fmt: skip
        s.add(
            IntakeRecordRow(
                visit_id="V<1>", record_json=json.dumps({"chief_complaint": EVIL}), created_at=now
            )
        )
        s.add(AlertRow(visit_id="V<1>", level="2", severity="high", raised_at=datetime(2026, 8, 25, 10, 21)))
        s.add(FeatureRecordRow(kind=EPISODE_KIND, status="overloaded", created_at=now, updated_at=now,
                               payload_json=json.dumps({"department": "ENT", "before": "busy", "after": "overloaded",
                                                        "in_window": 9, "capacity": 8.0, "queue_time": f"{DAY}T10:15:00"})))  # fmt: skip
        s.add(FeatureRecordRow(kind="task", visit_id="V<1>", status="open", created_at=now, updated_at=now))
    html = _get(app)
    assert "<script>" not in html
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; &quot;chest pain&quot;" in html
    assert "V&lt;1&gt;" in html
    assert "General &lt;b&gt;Medicine&lt;/b&gt;" in html
    assert "Open at close" in html
    assert "Waiting patients (1)" in html
    assert "Pending tasks (1)" in html
    assert "Unacknowledged alerts (1)" in html
    assert "Emergency alerts" in html
    assert "Department overload episodes" in html
    assert "10:15" in html


def test_unknown_day_is_404(app: FastAPI) -> None:
    assert TestClient(app).get("/api/briefing?date=2030-01-01").status_code == 404
