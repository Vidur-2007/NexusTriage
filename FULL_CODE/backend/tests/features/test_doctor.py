"""F17 doctor view endpoints (owner L2): current patient, today's consults, audited consult notes."""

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
from nexus.features.l2.doctor import NOTE_KIND
from tests.conftest import make_record

CHEST = {"chief_complaint": "chest pain since morning, sweating", "pulse_bpm": 135.0}
TOOTH = {"chief_complaint": "daant mein dard"}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "doctor.db")) as c:
        yield c


def _triage(client: TestClient, vid: str, minutes_ago: float, **fields: Any) -> None:
    form = make_record(visit_id=vid, arrival_ts=datetime.now() - timedelta(minutes=minutes_ago), **fields)
    res = client.post("/api/triage", json=form.model_dump(mode="json"))
    assert res.status_code == 200, res.text


def _call(client: TestClient, room: str) -> str:
    res = client.post("/api/tokens/call-next", json={"room": room})
    assert res.status_code == 200, res.text
    return str(res.json()["item"]["visit_id"])


def test_current_is_empty_until_a_patient_is_called(client: TestClient) -> None:
    _triage(client, "V1", 10, **TOOTH)
    body = client.get("/api/doctor/Room 1/current").json()
    assert body == {"room": "Room 1", "doctor": "Doctor A", "patient": None}


def test_current_shows_the_called_patient_with_reasons_rule_hits_and_vitals(client: TestClient) -> None:
    _triage(client, "CHEST", 5, **CHEST)
    assert _call(client, "Room 2") == "CHEST"
    assert client.get("/api/doctor/Room 1/current").json()["patient"] is None
    body = client.get("/api/doctor/Room 2/current").json()
    assert body["doctor"] == "Doctor B"
    patient = body["patient"]
    assert patient["item"]["visit_id"] == "CHEST"
    assert patient["item"]["status"] == "called"
    assert "chest pain" in patient["complaint"]
    assert patient["reasons"], "the stored result's reasons are the handover fallback"
    assert {v["name"] for v in patient["vitals"]} >= {"pulse_bpm"}
    assert isinstance(patient["rule_hits"], list)
    assert patient["token"] > 0


def test_a_doctor_override_keeps_the_patient_in_the_room(client: TestClient) -> None:
    _triage(client, "CHEST", 5, **CHEST)
    _triage(client, "TOOTH", 30, **TOOTH)
    assert _call(client, "Room 1") == "CHEST"
    res = client.post(
        "/api/queue/CHEST/action",
        json={"action": "override", "new_level": 3, "reason": "pain is musculoskeletal", "role": "doctor"},
    )
    assert res.status_code == 200, res.text
    patient = client.get("/api/doctor/Room 1/current").json()["patient"]
    assert patient["item"]["visit_id"] == "CHEST"
    assert str(patient["item"]["level"]) == "3"
    assert _call(client, "Room 2") == "TOOTH", "an overridden patient in consult is not called again"


def test_seen_closes_the_consult_and_today_lists_it_with_minutes(client: TestClient) -> None:
    _triage(client, "A", 20, **TOOTH)
    _triage(client, "B", 10, **TOOTH)
    assert _call(client, "Room 1") == "A"
    assert client.post("/api/tokens/A/seen", json={"role": "doctor"}).status_code == 200
    assert client.get("/api/doctor/Room 1/current").json()["patient"] is None
    assert _call(client, "Room 1") == "B"
    body = client.get("/api/doctor/Room 1/today").json()
    assert [c["visit_id"] for c in body["consults"]] == ["B", "A"]
    done, open_ = body["consults"][1], body["consults"][0]
    assert done["status"] == "done"
    assert done["minutes"] is not None
    assert done["minutes"] >= 0
    assert open_["status"] == "open"
    assert open_["minutes"] is None
    assert body["median_minutes"] == done["minutes"]
    assert client.get("/api/doctor/Room 2/today").json()["consults"] == []


def test_seen_through_the_plain_queue_action_also_closes_the_consult(client: TestClient) -> None:
    _triage(client, "A", 20, **TOOTH)
    _call(client, "Room 2")
    res = client.post("/api/queue/A/action", json={"action": "seen", "role": "doctor"})
    assert res.status_code == 200, res.text
    consults = client.get("/api/doctor/Room 2/today").json()["consults"]
    assert consults[0]["status"] == "done"


def test_unknown_room_is_422(client: TestClient) -> None:
    assert client.get("/api/doctor/Room 9/current").status_code == 422
    assert client.get("/api/doctor/Room 9/today").status_code == 422


def test_note_is_stored_and_audited_without_its_text(client: TestClient) -> None:
    _triage(client, "A", 5, **TOOTH)
    _call(client, "Room 1")
    text = "Caries lower left molar; refer dental OPD. Paracetamol advised."
    res = client.post("/api/doctor/A/note", json={"text": text, "role": "doctor"})
    assert res.status_code == 200, res.text
    assert res.json()["text"] == text
    db = client.app.state.db  # type: ignore[attr-defined]
    [stored] = list_records(db, NOTE_KIND, visit_id="A")
    assert stored.payload["text"] == text
    with db.sessions() as s:
        audit = s.scalars(select(AuditRow).where(AuditRow.action == "doctor_note")).all()
    assert [a.reason for a in audit] == [f"consult note saved, {len(text)} chars"]
    assert all("molar" not in (a.reason or "") for a in audit)
    patient = client.get("/api/doctor/Room 1/current").json()["patient"]
    assert [n["text"] for n in patient["notes"]] == [text]


def test_note_errors(client: TestClient) -> None:
    assert client.post("/api/doctor/NOPE/note", json={"text": "x"}).status_code == 404
    _triage(client, "A", 5, **TOOTH)
    assert client.post("/api/doctor/A/note", json={"text": "   "}).status_code == 422
    assert client.post("/api/doctor/A/note", json={"text": ""}).status_code == 422
    assert client.post("/api/doctor/A/note", json={"text": "x" * 4001}).status_code == 422
