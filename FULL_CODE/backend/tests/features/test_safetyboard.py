"""F37 data quality over the pack; F38 safety board (empty and filled tables) and incidents."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from nexus.api import create_app
from nexus.config import Settings, get_settings
from nexus.db.models import ActionRow, AlertRow, AuditRow, QueueItemRow, TokenRow, TriageHistoryRow
from nexus.features.l3.dataquality import compute


def test_data_quality_on_the_pack(real_data: Path) -> None:
    dq = compute(get_settings())
    assert dq.visits == 30327
    fields = {f.field: f for f in dq.fields}
    assert 0 < fields["spo2_pct"].implausible < 0.05
    assert fields["temp_c"].recovered > 0
    kinds = {k.kind: k for k in dq.fixes}
    assert {
        "temp_fahrenheit",
        "bp_swapped",
        "bp_zero",
        "pulse_implausible",
        "spo2_implausible",
        "junk_complaint",
    } <= kinds.keys()
    for k in kinds.values():
        assert len({e.visit_id for e in k.examples}) == min(5, k.count)
    f = kinds["temp_fahrenheit"].examples[0]
    assert float(f.used) == pytest.approx((float(f.raw) - 32) * 5 / 9, abs=0.06)
    swap = kinds["bp_swapped"].examples
    assert float(swap[0].raw) < float(swap[1].raw)  # systolic was recorded lower than diastolic
    assert float(swap[0].used) == float(swap[1].raw)
    assert all(e.raw == "0" for e in kinds["bp_zero"].examples if e.field == "bp_systolic")
    assert sum(d.visits for d in dq.by_day) == dq.visits
    assert sum(dq.languages.values()) == pytest.approx(1.0, abs=0.01)


@pytest.fixture
def app(synthetic_env: Settings, tmp_path: Path) -> Iterator[FastAPI]:
    app = create_app(db_path=tmp_path / "board.db")
    with TestClient(app):
        yield app


def test_empty_tables_say_no_data(app: FastAPI) -> None:
    body = TestClient(app).get("/api/safetyboard").json()
    sections = {s["key"]: s for s in body["sections"]}
    assert set(sections) == {
        "alerts",
        "first_assessment",
        "overdue",
        "unattended",
        "recheck",
        "tokens",
        "rule_hits",
    }
    assert all(not s["available"] and s["reason"] for s in sections.values())
    assert all(s["metrics"] == [] for s in sections.values())


def test_filled_tables(app: FastAPI) -> None:
    now = datetime.now().replace(
        hour=12, minute=0, second=0, microsecond=0
    )  # noon: every arrival below falls on the same day, whatever the hour
    app.state.clock.freeze(now)
    day = now.date().isoformat()
    with app.state.db.sessions() as s, s.begin():
        s.add_all([
            QueueItemRow(visit_id="V1", level="2", triaged_level="2", department="Emergency/Casualty", red_flags="", arrival_ts=now - timedelta(minutes=30), status="waiting", updated_at=now),
            QueueItemRow(visit_id="V2", level="1", triaged_level="1", department="Emergency/Casualty", red_flags="", arrival_ts=now - timedelta(minutes=20), status="called", updated_at=now),
            QueueItemRow(visit_id="V3", level="4", triaged_level="4", department="General Medicine", red_flags="", arrival_ts=now - timedelta(minutes=300), status="waiting", updated_at=now),
            ActionRow(visit_id="V2", action="call", actor_role="nurse", before_level="1", after_level="1", reason="", ts=now - timedelta(minutes=12)),
            AlertRow(visit_id="V1", level="2", severity="high", raised_at=now - timedelta(minutes=29), status="open", simulated=False),
            AlertRow(visit_id="V2", level="1", severity="critical", raised_at=now - timedelta(minutes=19), acked_at=now - timedelta(minutes=17), acked_role="nurse", status="acked", simulated=True),
            TokenRow(visit_id="V3", opd_date=day, token_no=3, room="R1", missed_count=3),
            TokenRow(visit_id="V1", opd_date=day, token_no=1, room="", missed_count=0),
            TriageHistoryRow(visit_id="V1", result_json=json.dumps({"rule_floor": {"hits": [{"rule_id": "B.RED_FLAG"}, {"rule_id": "B.RED_FLAG"}]}}), created_at=now, source="console"),
            TriageHistoryRow(visit_id="V3", result_json=json.dumps({"rule_floor": {"hits": []}}), created_at=now, source="console"),
        ])  # fmt: skip
    body = TestClient(app).get("/api/safetyboard", params={"date": day}).json()
    sec = {s["key"]: s for s in body["sections"]}
    m = {k: {x["key"]: x["value"] for x in s["metrics"]} for k, s in sec.items()}
    assert m["alerts"] == {
        "raised": 2,
        "acknowledged": 1,
        "escalated": 0,
        "open": 1,
        "median_ack": 2.0,
        "simulated_alerts": 1,
    }
    assert sec["alerts"]["simulated"] is True
    assert m["first_assessment"]["patients"] == 2
    assert m["first_assessment"]["assessed"] == 1
    assert m["first_assessment"]["median"] == 8.0
    assert m["overdue"]["waiting"] == 2
    assert m["overdue"]["overdue"] >= 1
    assert m["unattended"]["unattended"] == 1  # V1: Level 2, 30 min, nobody acted
    assert m["tokens"] == {"tokens": 2, "missed": 1, "left_without_being_seen": 1, "lwbs_missed_calls": 3}
    assert sec["rule_hits"]["rules"][0] == {
        "rule_id": "B.RED_FLAG",
        "day": 1,
        "day_per_100": 50.0,
        "holdout_per_100": None,
    }
    assert not sec["recheck"]["available"]


def test_incidents_report_review_and_audit(app: FastAPI) -> None:
    c = TestClient(app)
    r = c.post(
        "/api/incidents",
        json={
            "type": "near_miss",
            "severity": "moderate",
            "description": "Wrong token called <b>twice</b>",
            "visit_id": "V9",
            "anonymous": True,
            "role": "nurse",
        },
    )
    assert r.status_code == 200, r.text
    inc = r.json()
    assert (inc["reporter"], inc["status"]) == ("anonymous", "open")
    assert inc["description"] == "Wrong token called <b>twice</b>"  # stored as typed; the page escapes it
    assert (
        c.post(
            "/api/incidents", json={"type": "bogus", "severity": "low", "description": "xxxxxx"}
        ).status_code
        == 422
    )
    assert (
        c.post(
            "/api/incidents", json={"type": "delay", "severity": "catastrophic", "description": "xxxxxx"}
        ).status_code
        == 422
    )
    c.post(
        "/api/incidents",
        json={"type": "delay", "severity": "low", "description": "Waited long for the ECG", "role": "doctor"},
    )
    rev = c.post(
        f"/api/incidents/{inc['id']}/review",
        json={"status": "closed", "note": "token display fixed", "role": "doctor"},
    )
    assert rev.json()["status"] == "closed"
    assert rev.json()["reviewed_by"] == "doctor"
    assert c.post("/api/incidents/999/review", json={"status": "closed"}).status_code == 404
    assert c.post(f"/api/incidents/{inc['id']}/review", json={"status": "done"}).status_code == 422
    listed = c.get("/api/incidents").json()
    assert [i["type"] for i in listed["items"]] == ["delay", "near_miss"]
    assert listed["by_status"] == {"open": 1, "closed": 1}
    assert listed["trend"][-1]["total"] == 2
    with app.state.db.sessions() as s:
        audit = [(a.action, a.actor_role, a.visit_id) for a in s.scalars(select(AuditRow))]
    assert ("incident_report", "anonymous", "V9") in audit
    assert ("incident_report", "doctor", "") in audit
    assert ("incident_review", "doctor", "V9") in audit


def test_dataquality_endpoint(real_data: Path, tmp_path: Path) -> None:
    with TestClient(create_app(db_path=tmp_path / "dq.db")) as c:
        body = c.get("/api/dataquality").json()
    assert body["visits"] == 30327
    assert body["bp_zero"] > 0
