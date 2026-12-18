"""F30 patient status page and F31 missed tokens / room moves (owner L2)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from nexus.api import create_app
from nexus.db.models import ActionRow, AuditRow
from nexus.db.records import list_records, update_record
from nexus.features.l2.tokens import MISSED_KIND
from tests.conftest import make_record

TOOTH = {"chief_complaint": "daant mein dard since 2 days"}
CHEST = {"chief_complaint": "chest pain since morning, sweating", "pulse_bpm": 135.0}
CLINICAL = {
    "level", "triaged_level", "red_flags", "flags", "complaint", "chief_complaint", "visit_id", "vitals",
    "bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct", "confidence", "reasons", "lane", "overdue",
}  # fmt: skip
FEEDBACK = {
    "wait": 3,
    "staff": 2,
    "clear": 3,
    "comment": "Clear directions",
    "complaint": False,
    "lang": "te",
}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "status.db")) as c:
        yield c


def _triage(client: TestClient, vid: str, minutes_ago: float, **fields: Any) -> int:
    form = make_record(visit_id=vid, arrival_ts=datetime.now() - timedelta(minutes=minutes_ago), **fields)
    assert client.post("/api/triage", json=form.model_dump(mode="json")).status_code == 200
    tokens = {t["visit_id"]: t["token"] for t in client.get("/api/tokens").json()["tokens"]}
    return int(tokens[vid])


def _keys(obj: object) -> set[str]:
    if isinstance(obj, dict):
        return set(obj) | {k for v in obj.values() for k in _keys(v)}
    if isinstance(obj, list):
        return {k for v in obj for k in _keys(v)}
    return set()


def _call(client: TestClient, room: str = "Room 1") -> str:
    res = client.post("/api/tokens/call-next", json={"room": room})
    assert res.status_code == 200, res.text
    return str(res.json()["item"]["visit_id"])


def _audit(client: TestClient, action: str) -> list[str]:
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        return [
            r.reason
            for r in s.scalars(select(AuditRow).where(AuditRow.action == action).order_by(AuditRow.id))
        ]


def _recall_passes(client: TestClient, vid: str) -> None:
    """Backdate the visit's misses past recall_after_min (the queue clock is the wall clock in tests)."""
    db = client.app.state.db  # type: ignore[attr-defined]
    for rec in list_records(db, MISSED_KIND, visit_id=vid):
        old = (datetime.fromisoformat(rec.payload["at_queue"]) - timedelta(minutes=11)).isoformat()
        update_record(db, rec.id, payload={**rec.payload, "at_queue": old})


# --- F30 --------------------------------------------------------------------------------------------


def test_status_payload_has_no_clinical_fields(client: TestClient) -> None:
    _triage(client, "EARLY", 20, **TOOTH)
    token = _triage(client, "CHEST", 5, **CHEST)
    res = client.get(f"/api/status/{token}")
    assert res.status_code == 200, res.text
    body = res.json()
    assert not _keys(body) & CLINICAL
    text = res.text
    for leak in ("chest pain", "sweating", "RF_", "CHEST", "Emergency", "Level"):
        assert leak not in text
    assert body["state"] == "waiting"
    assert body["people_ahead"] == 0, "a Level 2 goes ahead of the earlier tooth ache"
    assert body["wait"]["p10"] <= body["wait"]["p50"] <= body["wait"]["p90"]
    assert body["department"] is None
    assert body["directions"] is None


def test_department_and_directions_only_after_the_nurse_accepted(client: TestClient) -> None:
    token = _triage(client, "TOOTH", 5, **TOOTH)
    assert client.get(f"/api/status/{token}").json()["department"] is None
    assert (
        client.post("/api/queue/TOOTH/action", json={"action": "accept", "role": "nurse"}).status_code == 200
    )
    body = client.get(f"/api/status/{token}").json()
    assert body["department"] == "Dental"
    assert body["directions"]["room"] == "OPD 15"
    assert set(body["directions"]) == {"room", "floor", "en", "te", "hi"}


def test_called_then_seen_opens_feedback_once(client: TestClient) -> None:
    token = _triage(client, "V1", 5, **TOOTH)
    assert client.post(f"/api/status/{token}/feedback", json=FEEDBACK).status_code == 409, (
        "not before the visit"
    )
    _call(client, "Room 2")
    body = client.get(f"/api/status/{token}").json()
    assert (body["state"], body["room"]) == ("called", "Room 2")
    assert body["now_calling"][0]["token"] == token
    assert body["people_ahead"] is None
    client.post("/api/tokens/V1/seen", json={})
    body = client.get(f"/api/status/{token}").json()
    assert (body["state"], body["feedback_open"]) == ("seen", True)
    assert client.post(f"/api/status/{token}/feedback", json=FEEDBACK).status_code == 200
    assert client.post(f"/api/status/{token}/feedback", json=FEEDBACK).status_code == 409, "once per visit"
    assert client.get(f"/api/status/{token}").json()["feedback_open"] is False
    summary = client.get("/api/status/feedback/summary").json()
    assert summary["n"] == 1
    assert summary["questions"]["wait"] == {"mean": 3.0, "happy_pct": 100.0}
    assert summary["questions"]["staff"]["happy_pct"] == 0.0
    assert (summary["complaints"], summary["with_comment"]) == (0, 1)


def test_unknown_token_or_date_is_404(client: TestClient) -> None:
    token = _triage(client, "V1", 5, **TOOTH)
    assert client.get("/api/status/999").status_code == 404
    assert client.get(f"/api/status/{token}?date=2026-08-01").status_code == 404
    assert client.get(f"/api/status/{token}?date={datetime.now().date().isoformat()}").status_code == 200


def test_status_feedback_is_public_when_sign_in_is_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("NURSE_PIN", "4821")
    with TestClient(create_app(db_path=tmp_path / "auth.db")) as c:
        headers = {
            "Authorization": "Bearer "
            + c.post("/api/auth/login", json={"name": "A", "role": "nurse", "pin": "4821"}).json()["token"]
        }
        form = make_record(visit_id="V1", arrival_ts=datetime.now())
        assert c.post("/api/triage", json=form.model_dump(mode="json"), headers=headers).status_code == 200
        token = c.get("/api/tokens").json()["tokens"][0]["token"]
        assert c.post("/api/tokens/V1/seen", json={}, headers=headers).status_code == 200
        assert c.post(f"/api/status/{token}/feedback", json=FEEDBACK).status_code == 200, (
            "no sign-in for patients"
        )
        assert c.post("/api/tokens/call-next", json={"room": "Room 1"}).status_code == 401, (
            "staff paths still guarded"
        )


# --- F31 --------------------------------------------------------------------------------------------


def test_missed_token_cycle(client: TestClient) -> None:
    a = _triage(client, "A", 30, **TOOTH)
    _triage(client, "B", 20, **TOOTH)
    assert _call(client) == "A"
    res = client.post("/api/tokens/A/not-present", json={})
    assert res.status_code == 200, res.text
    assert res.json() | {"recall_after_min": 10} == {
        "visit_id": "A", "token": a, "missed_count": 1, "max_missed": 3, "left": False, "recall_after_min": 10,
    }  # fmt: skip
    queue = {i["visit_id"]: i["status"] for i in client.get("/api/queue").json()}
    assert queue["A"] == "waiting"
    display = client.get("/api/display").json()
    assert display["missed"] == [a]
    assert a not in display["next_tokens"], "not also in the next row"
    assert client.get(f"/api/status/{a}").json()["state"] == "missed"
    assert _call(client) == "B", "a missed patient is skipped for recall_after_min"
    assert client.post("/api/tokens/call-next", json={"room": "Room 2"}).status_code == 404

    for n in (2, 3):
        _recall_passes(client, "A")
        assert _call(client, "Room 2") == "A"
        assert client.get("/api/display").json()["missed"] == [], "called again: no longer missed"
        res = client.post("/api/tokens/A/not-present", json={}).json()
        assert res["missed_count"] == n
    assert res["left"] is True
    assert "A" not in {i["visit_id"] for i in client.get("/api/queue").json()}
    assert client.get(f"/api/status/{a}").json()["state"] == "left"
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        [final] = s.scalars(
            select(ActionRow).where(ActionRow.visit_id == "A", ActionRow.action == "seen")
        ).all()
    assert final.reason == "left without being seen"
    assert _audit(client, "token_missed") == [
        f"Token {a} not present in Room 1 (1 of 3); recall after 10 min",
        f"Token {a} not present in Room 2 (2 of 3); recall after 10 min",
    ]
    consults = client.get("/api/doctor/Room 2/today").json()["consults"]
    assert [c["status"] for c in consults if c["visit_id"] == "A"] == ["missed", "missed"]
    assert client.post("/api/tokens/B/not-present", json={}).status_code == 200
    assert client.post("/api/tokens/B/not-present", json={}).status_code == 409, "only a called patient"


def test_move_to_another_room_is_audited(client: TestClient) -> None:
    token = _triage(client, "A", 10, **TOOTH)
    assert client.post("/api/tokens/A/move", json={"room": "Room 2"}).status_code == 409, "not called yet"
    _call(client, "Room 1")
    res = client.post("/api/tokens/A/move", json={"room": "Room 2", "role": "nurse"})
    assert res.status_code == 200, res.text
    assert res.json()["room"] == "Room 2"
    assert _audit(client, "token_move") == [f"Token {token}: Room 1 -> Room 2"]
    assert client.get("/api/display").json()["now_calling"][0] == {
        "token": token,
        "room": "Room 2",
        "called_at": client.get("/api/display").json()["now_calling"][0]["called_at"],
    }
    assert client.get("/api/doctor/Room 2/current").json()["patient"]["item"]["visit_id"] == "A"
    assert client.get("/api/doctor/Room 1/current").json()["patient"] is None
    assert client.post("/api/tokens/A/move", json={"room": "Room 2"}).status_code == 422
    assert client.post("/api/tokens/A/move", json={"room": "Room 9"}).status_code == 422


def test_call_next_suggests_the_free_room_idle_longest(client: TestClient) -> None:
    _triage(client, "A", 30, **TOOTH)
    _triage(client, "B", 20, **TOOTH)
    body = client.get("/api/tokens").json()
    assert body["suggested_room"] == "Room 1"
    assert [x["busy"] for x in body["loads"]] == [False, False]
    _call(client, "Room 1")
    body = client.get("/api/tokens").json()
    assert body["suggested_room"] == "Room 2"
    assert body["loads"][0] | {"idle_since": None} == {
        "room": "Room 1",
        "busy": True,
        "idle_since": None,
        "consults_last_hour": 1,
    }
    _call(client, "Room 2")
    client.post("/api/tokens/B/seen", json={})
    assert client.get("/api/tokens").json()["suggested_room"] == "Room 2", "the only free room"
