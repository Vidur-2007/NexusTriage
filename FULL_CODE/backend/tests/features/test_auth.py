"""F18 sign-in with roles (owner L2): off by default; with it on, the role comes from the session."""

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

PINS = {"NURSE_PIN": "4821", "DOCTOR_PIN": "7390", "ADMIN_PIN": "5512"}
CHEST = {"chief_complaint": "chest pain since morning, sweating", "pulse_bpm": 135.0}
DOWNGRADE = {"action": "override", "new_level": 4, "reason": "musculoskeletal on examination"}


@pytest.fixture
def off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.delenv("AUTH_ENABLED", raising=False)
    with TestClient(create_app(db_path=tmp_path / "off.db")) as c:
        yield c


@pytest.fixture
def on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    monkeypatch.setenv("AUTH_ENABLED", "true")
    for key, pin in PINS.items():
        monkeypatch.setenv(key, pin)
    with TestClient(create_app(db_path=tmp_path / "on.db")) as c:
        yield c


def _login(client: TestClient, role: str, pin: str | None = None, name: str = "Asha") -> dict[str, str]:
    res = client.post(
        "/api/auth/login", json={"name": name, "role": role, "pin": pin or PINS[f"{role.upper()}_PIN"]}
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['token']}"}


def _triage(client: TestClient, vid: str, headers: dict[str, str] | None = None, **fields: Any) -> str:
    form = make_record(visit_id=vid, arrival_ts=datetime.now() - timedelta(minutes=5), **fields)
    res = client.post("/api/triage", json=form.model_dump(mode="json"), headers=headers or {})
    assert res.status_code == 200, res.text
    return str(res.json()["level"])


def _audit(client: TestClient, prefix: str = "auth_") -> list[tuple[str, str, str]]:
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        rows = s.scalars(
            select(AuditRow).where(AuditRow.action.like(f"{prefix}%")).order_by(AuditRow.id)
        ).all()
    return [(r.action, r.actor_role, r.reason) for r in rows]


def test_off_by_default_the_body_role_is_trusted_as_before(off: TestClient) -> None:
    me = off.get("/api/auth/me").json()
    assert me["enabled"] is False
    assert me["signed_in"] is False
    assert off.post("/api/auth/login", json={"name": "A", "role": "nurse", "pin": "1"}).status_code == 409
    assert _triage(off, "V1", **CHEST) in ("1", "2")
    res = off.post("/api/queue/V1/action", json=DOWNGRADE | {"role": "doctor"})
    assert res.status_code == 200, res.text


def test_on_writes_need_a_session_reads_do_not(on: TestClient) -> None:
    assert on.get("/api/auth/me").json()["enabled"] is True
    form = make_record(visit_id="V1", arrival_ts=datetime.now())
    res = on.post("/api/triage", json=form.model_dump(mode="json"))
    assert res.status_code == 401
    assert res.headers["www-authenticate"] == "Bearer"
    assert on.get("/api/queue").status_code == 200
    assert (
        on.post(
            "/api/triage", json=form.model_dump(mode="json"), headers={"Authorization": "Bearer nope"}
        ).status_code
        == 401
    )


def test_a_nurse_cannot_de_escalate_even_by_claiming_doctor(on: TestClient) -> None:
    nurse = _login(on, "nurse")
    assert _triage(on, "V1", nurse, **CHEST) in ("1", "2")
    claimed = on.post("/api/queue/V1/action", json=DOWNGRADE | {"role": "doctor"}, headers=nurse)
    assert claimed.status_code == 403
    assert "signed in as nurse" in claimed.json()["detail"]
    honest = on.post("/api/queue/V1/action", json=DOWNGRADE | {"role": "nurse"}, headers=nurse)
    assert honest.status_code == 403, "the override policy still forbids a nurse de-escalation"
    doctor = _login(on, "doctor", name="Dr Rao")
    res = on.post("/api/queue/V1/action", json=DOWNGRADE | {"role": "doctor"}, headers=doctor)
    assert res.status_code == 200, res.text
    assert str(res.json()["level"]) == "4"


def test_the_role_comes_from_the_session_when_the_body_omits_it(on: TestClient) -> None:
    nurse = _login(on, "nurse")
    _triage(on, "V1", nurse)
    doctor = _login(on, "doctor")
    res = on.post("/api/tokens/call-next", json={"room": "Room 1"}, headers=doctor)
    assert res.status_code == 200, res.text
    db = on.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        [call] = s.scalars(select(AuditRow).where(AuditRow.action == "call")).all()
    assert call.actor_role == "doctor"


def test_admin_reads_everything_but_cannot_act_on_patients(on: TestClient) -> None:
    admin = _login(on, "admin", name="Ops")
    assert on.get("/api/queue", headers=admin).status_code == 200
    form = make_record(visit_id="V1", arrival_ts=datetime.now())
    res = on.post("/api/triage", json=form.model_dump(mode="json"), headers=admin)
    assert res.status_code == 403
    assert on.post("/api/tokens/call-next", json={"room": "Room 1"}, headers=admin).status_code == 403
    assert on.post("/api/config/reload", headers=admin).status_code == 200


def test_the_patient_kiosk_needs_no_sign_in(on: TestClient) -> None:
    body = {"lang": "en", "age_years": 30, "sex": "F", "speaker": "self", "problems": ["fever"]}
    assert on.post("/api/kiosk/drafts", json=body).status_code == 200
    assert on.post("/api/kiosk/drafts/1/consume", json={}).status_code == 401


def test_wrong_pins_lock_the_role_and_are_audited_without_the_pin(on: TestClient) -> None:
    for _ in range(4):
        assert (
            on.post("/api/auth/login", json={"name": "X", "role": "doctor", "pin": "0000"}).status_code == 401
        )
    fifth = on.post("/api/auth/login", json={"name": "X", "role": "doctor", "pin": "0000"})
    assert fifth.status_code == 429
    right = on.post("/api/auth/login", json={"name": "X", "role": "doctor", "pin": PINS["DOCTOR_PIN"]})
    assert right.status_code == 429, "a locked role refuses even the right PIN"
    _login(on, "nurse")  # other roles are not locked
    assert _audit(on) == [
        ("auth_lockout", "doctor", "5 wrong PINs: doctor locked for 5 min"),
        ("auth_login", "nurse", "Asha signed in"),
    ]
    db = on.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        reasons = " ".join(r for r in s.scalars(select(AuditRow.reason)))
    assert all(pin not in reasons for pin in [*PINS.values(), "0000"])


def test_logout_and_idle_timeout_end_the_session_and_are_audited(on: TestClient) -> None:
    nurse = _login(on, "nurse")
    assert on.post("/api/auth/logout", headers=nurse).json() == {"signed_out": True}
    assert on.post("/api/auth/ping", headers=nurse).status_code == 401
    doctor = _login(on, "doctor", name="Dr Rao")
    store = on.app.state.auth_store  # type: ignore[attr-defined]
    session = store.get(doctor["Authorization"][7:], datetime.now())
    session.last_active -= timedelta(minutes=16)
    assert on.get("/api/auth/me", headers=doctor).json()["signed_in"] is False
    assert on.post("/api/auth/ping", headers=doctor).status_code == 401
    assert _audit(on) == [
        ("auth_login", "nurse", "Asha signed in"),
        ("auth_logout", "nurse", "Asha signed out"),
        ("auth_login", "doctor", "Dr Rao signed in"),
        ("auth_timeout", "doctor", "Dr Rao signed out after 15 min idle"),
    ]


def test_actions_keep_a_session_alive_plain_reads_do_not(on: TestClient) -> None:
    nurse = _login(on, "nurse")
    store = on.app.state.auth_store  # type: ignore[attr-defined]
    session = store.get(nurse["Authorization"][7:], datetime.now())
    session.last_active -= timedelta(minutes=10)
    before = session.expires_at
    on.get("/api/queue", headers=nurse)
    assert session.expires_at == before
    me = on.post("/api/auth/ping", headers=nurse).json()
    assert me["signed_in"] is True
    assert me["name"] == "Asha"
    assert session.expires_at > before + timedelta(minutes=9)


def test_a_role_without_a_pin_cannot_sign_in(on: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ADMIN_PIN")
    res = on.post("/api/auth/login", json={"name": "Ops", "role": "admin", "pin": PINS["ADMIN_PIN"]})
    assert res.status_code == 401
    assert "no PIN is set" in res.json()["detail"]
