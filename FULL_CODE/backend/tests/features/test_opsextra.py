"""F45 ops extras (flow, summaries, measured times) and F51 visit search and audit filters."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from nexus.api import create_app
from nexus.audit import append_entry
from nexus.config import Settings
from nexus.db.models import ActionRow, AuditRow, IntakeRecordRow, QueueItemRow, TokenRow
from nexus.features.l3.search import _local_date

DAY = "2026-08-25"


@pytest.fixture
def app(synthetic_env: Settings, tmp_path: Path) -> Iterator[FastAPI]:
    app = create_app(db_path=tmp_path / "extras.db")
    with TestClient(app):
        yield app


def test_flow_links_add_up_at_both_stages(synthetic_env: Settings, app: FastAPI) -> None:
    c = TestClient(app)
    body = c.get("/api/ops/flow", params={"date": DAY}).json()
    log = pd.read_csv(synthetic_env.data_path("arrival_log"), dtype={"opd_date": str})
    assert body["total"] == int((log["opd_date"] == DAY).sum())
    stage = [n["stage"] for n in body["nodes"]]
    assert stage == sorted(stage, key=["mode", "level", "department"].index)
    first = [lk for lk in body["links"] if stage[lk["source"]] == "mode"]
    second = [lk for lk in body["links"] if stage[lk["source"]] == "level"]
    assert sum(lk["value"] for lk in first) == body["total"]
    assert sum(lk["value"] for lk in second) == body["total"]
    assert all(stage[lk["target"]] == "level" for lk in first)
    assert all(stage[lk["target"]] == "department" for lk in second)
    assert c.get("/api/ops/flow", params={"date": "2026-07-01"}).status_code == 404


def test_week_and_month_summaries_cover_every_day(synthetic_env: Settings, app: FastAPI) -> None:
    body = TestClient(app).get("/api/ops/summaries").json()
    log = pd.read_csv(synthetic_env.data_path("arrival_log"), dtype={"opd_date": str})
    for key in ("weeks", "months"):
        assert sum(p["arrivals"] for p in body[key]) == len(log)
        assert sum(p["days"] for p in body[key]) == log["opd_date"].nunique()
    for w in body["weeks"]:
        assert datetime.fromisoformat(w["start"]).weekday() == 0
        assert w["partial"] == (w["days"] < 7)
    m = body["months"][0]
    assert m["mean_per_day"] == round(m["arrivals"] / m["days"], 1)


def _queue(app: FastAPI, now: datetime) -> None:
    q = {
        "level": "4",
        "triaged_level": "4",
        "department": "General Medicine",
        "red_flags": "",
        "status": "waiting",
        "updated_at": now,
    }
    with app.state.db.sessions() as s, s.begin():
        s.add_all([
            QueueItemRow(visit_id="OPD-AAA111", arrival_ts=now - timedelta(minutes=30), **q),
            QueueItemRow(visit_id="OPD-BBB222", arrival_ts=now - timedelta(minutes=20), **q),
            QueueItemRow(visit_id="OPD-CCC333", arrival_ts=now - timedelta(days=2), **q),
            TokenRow(visit_id="OPD-AAA111", opd_date=now.date().isoformat(), token_no=3, room="R1", called_at=now - timedelta(minutes=20)),
            TokenRow(visit_id="OPD-BBB222", opd_date=now.date().isoformat(), token_no=4, room=""),
            ActionRow(visit_id="OPD-AAA111", action="seen", actor_role="doctor", before_level="4", after_level="4", reason="", ts=now - timedelta(minutes=12)),
            ActionRow(visit_id="OPD-BBB222", action="call", actor_role="nurse", before_level="4", after_level="4", reason="", ts=now - timedelta(minutes=15)),
            IntakeRecordRow(visit_id="OPD-AAA111", record_json=json.dumps({"chief_complaint": "Chest pain since morning"}), created_at=now),
            IntakeRecordRow(visit_id="OPD-BBB222", record_json=json.dumps({"chief_complaint": "pain in knee"}), created_at=now),
            IntakeRecordRow(visit_id="OPD-CCC333", record_json=json.dumps({"chief_complaint": "chest pain"}), created_at=now),
        ])  # fmt: skip


def test_measured_times_from_tokens_and_actions(app: FastAPI) -> None:
    c = TestClient(app)
    empty = c.get("/api/ops/times").json()
    assert empty["available"] is False
    assert empty["reason"] == "nobody in the queue for this day"
    now = datetime.now().replace(
        hour=12, minute=0, second=0, microsecond=0
    )  # noon: every arrival below falls on the same day, whatever the hour
    app.state.clock.freeze(now)
    _queue(app, now)
    body = c.get("/api/ops/times", params={"date": now.date().isoformat()}).json()
    assert body["available"] is True
    assert body["patients"] == 2
    assert body["registration_to_call"]["n"] == 2  # 10 min (token) and 5 min (call action)
    assert body["registration_to_call"]["median"] == 7.5
    assert body["call_to_seen"] == {"n": 1, "median": 8.0, "p90": 8.0}
    assert body["rooms"] == [
        {"room": "R1", "called": 1, "consults": 1, "median_consult_min": 8.0},
        {"room": "unassigned", "called": 1, "consults": 0, "median_consult_min": None},
    ]


def test_search_by_id_token_and_complaint_words(app: FastAPI) -> None:
    now = datetime.now().replace(
        hour=12, minute=0, second=0, microsecond=0
    )  # noon: every arrival below falls on the same day, whatever the hour
    app.state.clock.freeze(now)
    _queue(app, now)
    c = TestClient(app)

    def ids(q: str) -> list[str]:
        body = c.get("/api/ops/search", params={"q": q}).json()
        return [h["visit_id"] for h in body["hits"]]

    assert ids("aaa1") == ["OPD-AAA111"]
    assert ids("#3") == ["OPD-AAA111"]
    assert ids("T4") == ["OPD-BBB222"]
    assert ids("PAIN  chest") == ["OPD-AAA111"]  # every word, any order; CCC333 is another day
    assert ids("pain") == ["OPD-BBB222", "OPD-AAA111"]  # newest arrival first
    assert ids("") == []
    assert ids("op") == []  # too short for an id match
    hit = c.get("/api/ops/search", params={"q": "3"}).json()["hits"][0]
    assert hit["matched"] == ["token"]
    assert hit["href"] == "/emergencies?visit=OPD-AAA111"
    assert hit["complaint"] == "Chest pain since morning"
    other = c.get(
        "/api/ops/search", params={"q": "chest", "date": (now - timedelta(days=2)).date().isoformat()}
    )
    assert [h["visit_id"] for h in other.json()["hits"]] == ["OPD-CCC333"]


def test_audit_filters_keep_the_whole_chain_check(app: FastAPI) -> None:
    with app.state.db.sessions() as s, s.begin():
        for action, role, visit in [
            ("accept", "nurse", "V1"),
            ("override", "doctor", "V2"),
            ("accept", "doctor", "V2"),
            ("twin_save", "admin", ""),
        ]:
            append_entry(
                s,
                action=action,
                actor_role=role,
                config_hash="c",
                manifest_version="m",
                visit_id=visit,
                reason="",
            )
    c = TestClient(app)

    def get(**params: str) -> dict:
        return c.get("/api/ops/audit", params=params).json()  # type: ignore[no-any-return]

    full = get()
    assert full["matched"] == full["n_entries"]
    assert {"accept", "override", "twin_save"} <= set(full["actions"])
    assert [e["actor_role"] for e in get(action="accept")["entries"]] == ["doctor", "nurse"]
    assert get(role="doctor", visit="v2")["matched"] == 2
    assert get(action="accept", role="admin")["matched"] == 0
    today = full["entries"][0]["ts"][:10]
    assert get(date=today)["matched"] == full["n_entries"]
    assert get(date="2020-01-01")["matched"] == 0
    with app.state.db.sessions() as s, s.begin():
        row = s.scalars(select(AuditRow).where(AuditRow.action == "twin_save")).one()
        row.reason = "edited"
    broken = get(action="accept")
    assert broken["chain_valid"] is False  # the filter hides the edited row, not the broken chain
    assert broken["matched"] == 2


def test_local_date_uses_the_offset() -> None:
    assert _local_date("2026-08-25T20:00:00+00:00", 0) == "2026-08-25"
    assert _local_date("2026-08-25T20:00:00+00:00", 330) == "2026-08-26"
    assert _local_date("2026-08-25T02:00:00Z", -300) == "2026-08-24"
