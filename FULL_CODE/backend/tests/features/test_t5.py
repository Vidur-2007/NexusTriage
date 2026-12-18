"""L2 T5 packs: F43 consent, view log, lockout banner, masking; F47 kiosk FAQ; F49 consult template."""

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
from tests.conftest import make_record

SECRET = "zebra-striped headache after the wedding"
PINS = {"NURSE_PIN": "4821", "DOCTOR_PIN": "7390", "ADMIN_PIN": "5512"}
TEMPLATE = {
    "complaint": "Toothache 2 days",
    "findings": "Caries lower left molar",
    "plan": "Dental OPD",
    "follow_up": "",
}


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.delenv("AUTH_ENABLED", raising=False)
    with TestClient(create_app(db_path=tmp_path / "t5.db")) as c:
        yield c


@pytest.fixture
def signed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    for k, v in PINS.items():
        monkeypatch.setenv(k, v)
    with TestClient(create_app(db_path=tmp_path / "t5auth.db")) as c:
        yield c


def _triage(client: TestClient, vid: str, headers: dict[str, str] | None = None, **fields: Any) -> None:
    form = make_record(visit_id=vid, arrival_ts=datetime.now() - timedelta(minutes=5), **fields)
    assert (
        client.post("/api/triage", json=form.model_dump(mode="json"), headers=headers or {}).status_code
        == 200
    )


def _audit(client: TestClient, action: str) -> list[tuple[str, str, str]]:
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        rows = s.scalars(select(AuditRow).where(AuditRow.action == action).order_by(AuditRow.id)).all()
    return [(r.actor_role, r.visit_id, r.reason) for r in rows]


def _login(client: TestClient, role: str) -> dict[str, str]:
    res = client.post(
        "/api/auth/login", json={"name": "Asha", "role": role, "pin": PINS[f"{role.upper()}_PIN"]}
    )
    return {"Authorization": f"Bearer {res.json()['token']}"}


# --- F47 --------------------------------------------------------------------------------------------


def test_kiosk_faq_has_the_pack_hours_and_simulated_locations(client: TestClient) -> None:
    faq = client.get("/api/kiosk/faq").json()
    by_id = {i["id"]: i for i in faq["items"]}
    assert set(by_id) == {"hours", "tokens", "worse", "departments"}
    assert "08:00 to 14:00, Monday to Saturday" in by_id["hours"]["a"]["en"]
    assert "Independence Day" in by_id["hours"]["a"]["en"]
    assert all(by_id[k]["q"]["te"] and by_id[k]["q"]["hi"] for k in by_id)
    assert len(by_id["departments"]["departments"]) == 13
    assert "simulated" in by_id["departments"]["a"]["en"]
    assert faq["departments_simulated"] is True


# --- F43 consent ------------------------------------------------------------------------------------


def test_kiosk_consent_is_stored_with_the_draft_and_audited(client: TestClient) -> None:
    body = {
        "lang": "te",
        "age_years": 30,
        "sex": "F",
        "speaker": "self",
        "problems": ["fever"],
        "consent": True,
    }
    assert client.post("/api/kiosk/drafts", json=body).status_code == 200
    assert client.post("/api/kiosk/drafts", json=body | {"consent": False}).status_code == 200
    assert [d["consent"] for d in client.get("/api/kiosk/drafts").json()] == [True, False]
    assert [r for _, _, r in _audit(client, "consent")] == [
        "K-1 (kiosk): digital triage support agreed",
        "K-2 (kiosk): digital triage support not agreed",
    ]


def test_console_consent_is_stored_and_audited(client: TestClient) -> None:
    assert client.post("/api/consent", json={"visit_id": "NOPE", "given": True}).status_code == 404
    _triage(client, "V1")
    assert client.get("/api/consent/V1").status_code == 404
    assert (
        client.post("/api/consent", json={"visit_id": "V1", "given": True, "role": "nurse"}).json()["given"]
        is True
    )
    got = client.get("/api/consent/V1").json()
    assert (got["given"], got["source"], got["role"]) == (True, "console", "nurse")
    assert _audit(client, "consent") == [("nurse", "V1", "console: digital triage support agreed")]


# --- F43 view log, lockout banner, masking ----------------------------------------------------------


def test_views_of_slip_and_record_are_audited_with_sign_in_on(signed: TestClient) -> None:
    nurse = _login(signed, "nurse")
    _triage(signed, "V1", nurse)
    for _ in range(2):
        assert signed.get("/api/queue/V1/slip", headers=nurse).status_code == 200
    assert signed.get("/api/queue/V1/record", headers=nurse).status_code == 200
    signed.get("/api/queue/V1/record")  # not signed in: still logged, as anonymous
    assert _audit(signed, "view") == [
        ("nurse", "V1", "slip viewed by Asha"),
        ("nurse", "V1", "record viewed by Asha"),
        ("anonymous", "V1", "record viewed by not signed in"),
    ], "one entry per person, visit and page within 5 min"


def test_views_are_not_logged_with_sign_in_off(client: TestClient) -> None:
    _triage(client, "V1")
    client.get("/api/queue/V1/slip")
    assert _audit(client, "view") == []


def test_wrong_pins_show_up_for_the_admin_banner(signed: TestClient) -> None:
    assert signed.get("/api/auth/lockouts").json() == []
    for _ in range(5):
        signed.post("/api/auth/login", json={"name": "X", "role": "doctor", "pin": "0000"})
    locks = signed.get("/api/auth/lockouts").json()
    assert [x["role"] for x in locks] == ["doctor"]
    assert datetime.fromisoformat(locks[0]["locked_until"]) > datetime.now() + timedelta(minutes=4)


def test_display_status_and_feedback_never_show_the_complaint(client: TestClient) -> None:
    _triage(client, "V1", chief_complaint=SECRET)
    token = client.get("/api/tokens").json()["tokens"][0]["token"]
    texts = [client.get("/api/display").text, client.get(f"/api/status/{token}").text]
    client.post("/api/tokens/call-next", json={"room": "Room 1"})
    texts.append(client.get(f"/api/status/{token}").text)
    client.post("/api/tokens/V1/seen", json={})
    feedback = {"wait": 2, "staff": 3, "clear": 3, "comment": "kind nurse, long queue", "complaint": True}
    assert client.post(f"/api/status/{token}/feedback", json=feedback).status_code == 200
    texts += [client.get(f"/api/status/{token}").text, client.get("/api/status/feedback/summary").text]
    for text in texts:
        assert "zebra" not in text
        assert "wedding" not in text
    assert "kind nurse" not in texts[-1], "the summary has counts only"


# --- F49 consult template ---------------------------------------------------------------------------


def test_seen_needs_the_required_fields_and_the_identity_tick(client: TestClient) -> None:
    _triage(client, "V1")
    client.post("/api/tokens/call-next", json={"room": "Room 1"})
    url = "/api/doctor/V1/finish"
    res = client.post(url, json={"template": {"complaint": "x"}, "checks": {"identity_checked": False}})
    assert res.status_code == 422
    assert res.json()["detail"] == "before Seen: fill findings, fill plan, tick identity_checked"
    res = client.post(
        url, json={"template": TEMPLATE, "checks": {"identity_checked": False, "handover_read": True}}
    )
    assert res.json()["detail"] == "before Seen: tick identity_checked"
    assert client.get("/api/doctor/Room 1/current").json()["patient"] is not None, "still in consult"
    res = client.post(
        url,
        json={
            "template": TEMPLATE,
            "checks": {"identity_checked": True, "handover_read": True},
            "role": "doctor",
        },
    )
    assert res.status_code == 200, res.text
    assert res.json()["item"]["status"] == "seen"
    assert (
        res.json()["note"]["text"]
        == "Complaint: Toothache 2 days\nFindings: Caries lower left molar\nPlan: Dental OPD"
    )
    assert client.get("/api/doctor/Room 1/current").json()["patient"] is None
    assert _audit(client, "consult_checks") == [("doctor", "V1", "identity checked: yes; handover read: yes")]
    assert [r for _, _, r in _audit(client, "doctor_note")] == [
        f"consult note saved, {len(res.json()['note']['text'])} chars"
    ]
    assert client.get("/api/doctor/Room 1/today").json()["consults"][0]["status"] == "done"
