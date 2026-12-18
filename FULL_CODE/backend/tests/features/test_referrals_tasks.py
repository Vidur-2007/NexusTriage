"""F32 referral board and F33 tasks and visit notes (owner L2)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from nexus.api import create_app
from nexus.api import handover as handover_api
from nexus.config import get_settings
from nexus.db.models import AuditRow
from nexus.db.records import get_record
from nexus.features.l2.referrals import list_referrals
from nexus.features.l2.tasks import task_view
from tests.conftest import make_record

CHEST = {"chief_complaint": "chest pain since morning, sweating", "pulse_bpm": 135.0}
TICKS = {"identity_checked": True, "handover_given": True, "escort_arranged": True}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "ref.db")) as c:
        yield c


@pytest.fixture
def published(client: TestClient) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    hub = client.app.state.hub  # type: ignore[attr-defined]
    original = hub.publish

    def record(event: dict[str, Any]) -> None:
        events.append(event)
        original(event)

    hub.publish = record
    return events


def _triage(client: TestClient, vid: str = "V1", source: str | None = None, **fields: Any) -> None:
    form = make_record(visit_id=vid, arrival_ts=datetime.now() - timedelta(minutes=5), **(CHEST | fields))
    body = form.model_dump(mode="json") | ({"source": source} if source else {})
    assert client.post("/api/triage", json=body).status_code == 200


def _refer(client: TestClient, **over: Any) -> dict[str, Any]:
    body = {
        "visit_id": "V1",
        "to_department": "Cardiology",
        "urgency": "urgent",
        "reason": "ECG changes, needs echo",
    }
    res = client.post("/api/referrals", json=body | over)
    assert res.status_code == 200, res.text
    out: dict[str, Any] = res.json()
    return out


def _status(client: TestClient, rid: int, status: str, **over: Any) -> Any:
    return client.post(f"/api/referrals/{rid}/status", json={"status": status} | over)


def _audit(client: TestClient, prefix: str) -> list[tuple[str, str]]:
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        rows = s.scalars(
            select(AuditRow).where(AuditRow.action.like(f"{prefix}%")).order_by(AuditRow.id)
        ).all()
    return [(r.action, r.reason) for r in rows]


# --- F32 referrals ----------------------------------------------------------------------------------


def test_note_is_prefilled_from_the_handover_or_the_triage(client: TestClient) -> None:
    _triage(client)
    pre = client.get("/api/referrals/prefill/V1", params={"reason": "needs echo"}).json()
    has_handover = hasattr(handover_api, "build")  # L1's F2 summary, once merged
    assert pre["source"] == ("handover" if has_handover else "triage")
    if not has_handover:
        assert 'C/O: "chest pain since morning, sweating"' in pre["note"]
    assert "chest pain since morning" in pre["note"]
    assert pre["note"].endswith("Reason for referral: needs echo")
    ref = _refer(client)
    assert ref["status"] == "sent"
    assert ref["note"].endswith("Reason for referral: ECG changes, needs echo")
    assert ref["simulated"] is True
    edited = _refer(client, note="Seen in OPD; please review today")
    assert edited["note"] == "Seen in OPD; please review today"


def test_note_uses_l1_handover_lines_when_present(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from nexus.api import handover as l1

    _triage(client)
    monkeypatch.setattr(
        l1,
        "build",
        lambda request, vid: SimpleNamespace(
            lines=["66 M, waiting 12 min (token 4)", "Red flags: RF_CHEST_PAIN_CARDIAC"]
        ),
        raising=False,
    )
    pre = client.get("/api/referrals/prefill/V1", params={"reason": "echo"}).json()
    assert pre == {
        "note": "66 M, waiting 12 min (token 4)\nRed flags: RF_CHEST_PAIN_CARDIAC\nReason for referral: echo",
        "source": "handover",
    }


def test_status_transitions_are_audited_and_published(
    client: TestClient, published: list[dict[str, Any]]
) -> None:
    _triage(client)
    rid = _refer(client)["id"]
    assert _status(client, rid, "completed", checklist=TICKS).status_code == 409, "not acknowledged yet"
    assert _status(client, rid, "acknowledged", role="doctor").json()["status"] == "acknowledged"
    assert _status(client, rid, "acknowledged").status_code == 409
    done = _status(client, rid, "completed", checklist=TICKS).json()
    assert done["status"] == "completed"
    assert done["checklist"] == TICKS
    assert [h["status"] for h in done["history"]] == ["sent", "acknowledged", "completed"]
    assert _status(client, rid, "rejected", reason="late").status_code == 409, "completed is final"
    assert [e["status"] for e in published if e["type"] == "referrals.updated"] == [
        "sent",
        "acknowledged",
        "completed",
    ]
    assert [a for a, _ in _audit(client, "referral_")] == [
        "referral_sent",
        "referral_acknowledged",
        "referral_completed",
    ]
    assert _audit(client, "referral_sent")[0][1].endswith("-> Cardiology (urgent): ECG changes, needs echo")


def test_patient_sent_needs_every_checklist_tick(client: TestClient) -> None:
    _triage(client)
    rid = _refer(client)["id"]
    _status(client, rid, "acknowledged")
    assert _status(client, rid, "completed").status_code == 422
    partial = _status(client, rid, "completed", checklist=TICKS | {"escort_arranged": False})
    assert partial.status_code == 422
    assert "escort_arranged" in partial.json()["detail"]
    assert _status(client, rid, "completed", checklist=TICKS).status_code == 200


def test_rejection_needs_a_reason(client: TestClient) -> None:
    _triage(client)
    rid = _refer(client)["id"]
    assert _status(client, rid, "rejected").status_code == 422
    res = _status(client, rid, "rejected", reason="no cardiologist today (simulated)")
    assert res.json()["status"] == "rejected"
    assert _audit(client, "referral_rejected")[0][1].endswith(": no cardiologist today (simulated)")


def test_board_filters_and_ack_warning(client: TestClient) -> None:
    _triage(client)
    _refer(client)
    _refer(client, to_department="Dental", urgency="routine")
    assert [
        r["to_department"] for r in client.get("/api/referrals", params={"department": "Dental"}).json()
    ] == ["Dental"]
    assert client.get("/api/referrals").json()[0]["ack_overdue"] is False
    db = client.app.state.db  # type: ignore[attr-defined]
    later = datetime.now() + timedelta(minutes=16)
    assert [r.ack_overdue for r in list_referrals(db, get_settings(), later)] == [True, True]
    assert client.get("/api/referrals/board").json()["ack_warn_min"] == 15
    assert len(client.get("/api/referrals/board").json()["departments"]) == 13


def test_referral_errors(client: TestClient) -> None:
    body = {"visit_id": "NOPE", "to_department": "Cardiology", "reason": "x"}
    assert client.post("/api/referrals", json=body).status_code == 404
    _triage(client)
    assert (
        client.post("/api/referrals", json=body | {"visit_id": "V1", "to_department": "Mars"}).status_code
        == 422
    )
    assert client.post("/api/referrals", json=body | {"visit_id": "V1", "urgency": "soon"}).status_code == 422
    assert _status(client, 999, "acknowledged").status_code == 404


# --- F33 tasks and notes ----------------------------------------------------------------------------


def test_task_due_logic() -> None:
    from nexus.db.records import FeatureRecord

    created = datetime(2026, 8, 25, 10, 0)
    rec = FeatureRecord(id=1, kind="task", visit_id="V1", status="open", created_at=created, updated_at=created,
                        payload={"type": "recheck", "to_role": "nurse", "due_at": (created + timedelta(minutes=15)).isoformat()})  # fmt: skip
    cfg = get_settings()
    early = task_view(rec, cfg, created + timedelta(minutes=5))
    assert (early.overdue, early.due_soon, early.minutes_left) == (False, False, 10.0)
    soon = task_view(rec, cfg, created + timedelta(minutes=11))
    assert (soon.overdue, soon.due_soon) == (False, True)
    late = task_view(rec, cfg, created + timedelta(minutes=17))
    assert (late.overdue, late.due_soon, late.minutes_left) == (True, False, -2.0)
    done = task_view(rec.model_copy(update={"status": "done"}), cfg, created + timedelta(minutes=17))
    assert (done.overdue, done.due_soon) == (False, False), "a done task is never overdue"


def test_tasks_inbox_done_and_summary(client: TestClient, published: list[dict[str, Any]]) -> None:
    _triage(client)
    rid = client.post(
        "/api/tasks", json={"visit_id": "V1", "type": "recheck", "to_role": "nurse", "role": "doctor"}
    ).json()
    assert rid["from_role"] == "doctor"
    assert 14.9 <= rid["minutes_left"] <= 15.0, "recheck defaults to 15 min"
    client.post(
        "/api/tasks", json={"visit_id": "V1", "type": "bring_report", "to_role": "doctor", "due_min": 0}
    )
    assert [t["type"] for t in client.get("/api/tasks", params={"role": "nurse"}).json()] == ["recheck"]
    assert client.get("/api/tasks/summary", params={"role": "doctor"}).json() == {
        "open": 1,
        "overdue": 1,
        "due_soon": 0,
    }
    res = client.post(f"/api/tasks/{rid['id']}/done", json={"role": "nurse"})
    assert res.json()["status"] == "done"
    assert client.post(f"/api/tasks/{rid['id']}/done", json={}).status_code == 409
    assert client.get("/api/tasks", params={"role": "nurse"}).json() == []
    assert [a for a, _ in _audit(client, "task_")] == ["task_created", "task_created", "task_done"]
    assert sum(e["type"] == "tasks.updated" for e in published) == 3
    assert (
        client.post("/api/tasks", json={"visit_id": "NOPE", "type": "escort", "to_role": "nurse"}).status_code
        == 404
    )


def test_a_recheck_triage_closes_the_recheck_task(client: TestClient) -> None:
    _triage(client)
    task = client.post(
        "/api/tasks", json={"visit_id": "V1", "type": "recheck", "to_role": "nurse", "role": "doctor"}
    ).json()
    other = client.post("/api/tasks", json={"visit_id": "V1", "type": "escort", "to_role": "nurse"}).json()
    _triage(client, source="recheck", pulse_bpm=140.0)
    db = client.app.state.db  # type: ignore[attr-defined]
    assert get_record(db, task["id"]).status == "done"  # type: ignore[union-attr]
    assert get_record(db, other["id"]).status == "open"  # type: ignore[union-attr]
    assert _audit(client, "task_done")[-1][1] == f"recheck task #{task['id']} done by the re-check triage"


def test_visit_notes_thread_is_audited_without_the_text(
    client: TestClient, published: list[dict[str, Any]]
) -> None:
    _triage(client)
    for text, role in (("BP repeated, 150/96", "nurse"), ("Thanks, will see next", "doctor")):
        assert client.post("/api/visits/V1/notes", json={"text": text, "role": role}).status_code == 200
    thread = client.get("/api/visits/V1/notes").json()
    assert [(n["role"], n["text"]) for n in thread] == [
        ("nurse", "BP repeated, 150/96"),
        ("doctor", "Thanks, will see next"),
    ]
    assert [r for _, r in _audit(client, "visit_note")] == [
        "visit note added, 19 chars",
        "visit note added, 21 chars",
    ]
    assert [e for e in published if e["type"] == "notes.added"] == [
        {"type": "notes.added", "visit_id": "V1"}
    ] * 2
    assert client.post("/api/visits/V1/notes", json={"text": "   "}).status_code == 422
    assert client.post("/api/visits/V1/notes", json={"text": "x" * 501}).status_code == 422
    assert client.post("/api/visits/NOPE/notes", json={"text": "hi"}).status_code == 404
