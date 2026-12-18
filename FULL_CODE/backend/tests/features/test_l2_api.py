"""L2 tier 1 endpoints (owner L2): tokens, call next, seen, display, waits, re-check reminders, slip."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from nexus.api import create_app
from nexus.db.models import AuditRow
from nexus.db.records import list_records
from nexus.features.l2.tokens import CONSULT_KIND
from tests.conftest import make_record

CHEST = {"chief_complaint": "chest pain since morning, sweating", "pulse_bpm": 135.0}
TOOTH = {"chief_complaint": "daant mein dard"}
CLINICAL = {
    "level",
    "triaged_level",
    "department",
    "red_flags",
    "complaint_text",
    "chief_complaint",
    "visit_id",
    "flags",
}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "l2.db")) as c:
        yield c


def _triage(
    client: TestClient, vid: str, minutes_ago: float, source: str | None = None, **fields: Any
) -> str:
    form = make_record(visit_id=vid, arrival_ts=datetime.now() - timedelta(minutes=minutes_ago), **fields)
    body = form.model_dump(mode="json") | ({"source": source} if source else {})
    res = client.post("/api/triage", json=body)
    assert res.status_code == 200, res.text
    return str(res.json()["level"])


def _keys(obj: object) -> set[str]:
    if isinstance(obj, dict):
        return set(obj) | {k for v in obj.values() for k in _keys(v)}
    if isinstance(obj, list):
        return {k for v in obj for k in _keys(v)}
    return set()


def test_every_triaged_visit_gets_a_token(client: TestClient) -> None:
    _triage(client, "LIVE-A", 10, **TOOTH)
    _triage(client, "LIVE-B", 5, **TOOTH)
    body = client.get("/api/tokens").json()
    assert body["rooms"] == ["Room 1", "Room 2"]
    numbers = {t["visit_id"]: t["token"] for t in body["tokens"]}
    assert set(numbers) == {"LIVE-A", "LIVE-B"}
    assert numbers["LIVE-A"] != numbers["LIVE-B"]


def test_call_next_takes_a_level_2_over_an_earlier_level_4_and_is_audited(client: TestClient) -> None:
    assert _triage(client, "EARLY-L4", 40, **TOOTH) in ("4", "5")
    assert _triage(client, "LATE-L2", 2, **CHEST) in ("1", "2")
    res = client.post("/api/tokens/call-next", json={"room": "Room 2", "role": "nurse"})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["item"]["visit_id"] == "LATE-L2"
    assert body["item"]["status"] == "called"
    assert body["room"] == "Room 2"
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        audit = s.scalars(
            select(AuditRow).where(AuditRow.visit_id == "LATE-L2", AuditRow.action == "call")
        ).all()
    assert [a.reason for a in audit] == ["Room 2"]
    nxt = client.post("/api/tokens/call-next", json={"room": "Room 1"}).json()
    assert nxt["item"]["visit_id"] == "EARLY-L4"


def test_call_next_errors(client: TestClient) -> None:
    assert client.post("/api/tokens/call-next", json={"room": "Room 1"}).status_code == 404
    _triage(client, "V1", 5, **TOOTH)
    assert client.post("/api/tokens/call-next", json={"room": "Room 9"}).status_code == 422


def test_seen_leaves_the_queue_and_times_the_consult(client: TestClient) -> None:
    _triage(client, "V1", 5, **TOOTH)
    client.post("/api/tokens/call-next", json={"room": "Room 1"})
    res = client.post("/api/tokens/V1/seen", json={"role": "doctor"})
    assert res.status_code == 200
    assert res.json()["status"] == "seen"
    assert all(i["visit_id"] != "V1" for i in client.get("/api/queue").json())
    db = client.app.state.db  # type: ignore[attr-defined]
    [consult] = list_records(db, CONSULT_KIND, visit_id="V1")
    assert consult.status == "done"
    assert consult.payload["minutes"] >= 0
    assert client.post("/api/tokens/NOPE/seen", json={}).status_code == 404


def test_display_payload_has_no_clinical_fields(client: TestClient) -> None:
    _triage(client, "V1", 30, **TOOTH)
    _triage(client, "V2", 3, **CHEST)
    _triage(client, "V3", 1, **TOOTH)
    client.post("/api/tokens/call-next", json={"room": "Room 1"})
    body = client.get("/api/display").json()
    assert len(body["now_calling"]) == 1
    assert body["now_calling"][0]["room"] == "Room 1"
    assert body["waiting"] == 2
    assert len(body["next_tokens"]) == 2
    assert not _keys(body) & CLINICAL
    text = client.get("/api/display").text
    assert "RF_" not in text
    assert "Emergency" not in text


def test_waits_in_queue_order_with_backtest(client: TestClient) -> None:
    _triage(client, "V1", 30, **TOOTH)
    _triage(client, "V2", 3, **CHEST)
    queue = [i["visit_id"] for i in client.get("/api/queue").json()]
    body = client.get("/api/waits").json()
    assert [e["visit_id"] for e in body["estimates"]] == queue
    assert [e["position"] for e in body["estimates"]] == [1, 2]
    assert (
        body["estimates"][0]["minutes_p50"] < 0.5
    )  # next, with a free doctor (v1 or v2, whichever is active)
    assert body["average_p50_min"] is not None
    if body["backtest"] is not None:
        assert body["backtest"]["label"] == "simulated day"
    one = client.get(f"/api/waits/{queue[1]}").json()
    assert one["position"] == 2
    client.post("/api/tokens/call-next", json={"room": "Room 1"})
    assert client.get(f"/api/waits/{queue[0]}").status_code == 404  # called: no longer waiting


def test_recheck_triage_clears_the_reminder_and_never_lowers_the_level(client: TestClient) -> None:
    level = _triage(client, "R1", 400, **TOOTH)  # past 2x every level's first reminder: unattended
    due = client.get("/api/reassess").json()
    assert [d["visit_id"] for d in due["due"]] == ["R1"]
    assert due["unattended"] == 1
    worse = _triage(client, "R1", 400, source="recheck", **CHEST)
    item = next(i for i in client.get("/api/queue").json() if i["visit_id"] == "R1")
    assert str(item["level"]) == worse  # more urgent after the re-check
    assert int(worse) <= int(level)
    assert client.get("/api/reassess").json()["due"] == []
    calm = _triage(client, "R1", 400, source="recheck", **TOOTH)
    item = next(i for i in client.get("/api/queue").json() if i["visit_id"] == "R1")
    assert str(item["level"]) == worse != calm  # a calmer re-check never lowers it
    arrived = (datetime.now() - timedelta(minutes=400)).date()  # yesterday when run before ~6:40
    comp = client.get("/api/reassess/compliance", params={"date": arrived.isoformat()}).json()
    assert comp["due"] >= 1


def test_slip_shows_the_expected_wait(client: TestClient) -> None:
    _triage(client, "V1", 30, **TOOTH)
    _triage(client, "V2", 3, **TOOTH)
    html = client.get("/api/queue/V2/slip").text
    assert "Expected wait" in html
    assert "estimate" in html
