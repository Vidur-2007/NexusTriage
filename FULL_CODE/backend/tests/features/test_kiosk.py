"""F16 self-registration kiosk (owner L2): options from the YAML, urgent picks, drafts, consume."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from nexus.api import create_app
from nexus.config import get_settings
from nexus.db.models import AuditRow, QueueItemRow, TriageResultRow
from nexus.features.l2.kiosk import DraftIn, kiosk_config, open_drafts, to_draft, unknown_urgent
from tests.conftest import make_record

BASE: dict[str, Any] = {"lang": "en", "age_years": 58, "sex": "M", "speaker": "self", "problems": []}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "kiosk.db")) as c:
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


def _draft(client: TestClient, **over: Any) -> dict[str, Any]:
    res = client.post("/api/kiosk/drafts", json=BASE | over)
    assert res.status_code == 200, res.text
    body: dict[str, Any] = res.json()
    return body


def test_options_are_built_from_intake_form_yaml(client: TestClient) -> None:
    cfg = get_settings()
    items = cfg.intake_form["ticks"]["problems"]["items"]
    body = client.get("/api/kiosk/options").json()
    assert [p["key"] for p in body["problems"]] == [i["key"] for i in items]
    for opt, item in zip(body["problems"], items, strict=True):
        assert opt["label"] == {"en": item["en"], "te": item["te"], "hi": item["hi"]}
        assert opt["urgent"] == (item["key"] in kiosk_config(cfg).urgent_items)
    assert [s["value"] for s in body["sex"]] == ["M", "F", "Other"]
    assert body["languages"] == ["te", "hi", "en"]
    assert body["idle_reset_s"] == 60


def test_every_urgent_id_is_a_real_problem_key() -> None:
    assert unknown_urgent(get_settings()) == []


def test_urgent_items_are_exactly_the_problems_that_raise_a_red_flag(client: TestClient) -> None:
    """kiosk.yaml's choice, re-checked against the pipeline: each phrase alone, no vitals."""
    cfg = get_settings()
    urgent = set(kiosk_config(cfg).urgent_items)
    for n, item in enumerate(cfg.intake_form["ticks"]["problems"]["items"]):
        female = item["key"] == "preg_bleed"
        rec = make_record(
            visit_id=f"K-{n}", arrival_ts=datetime.now(), chief_complaint=item["phrase"],
            age_years=26 if female else 40, sex="F" if female else "M",
            bp_systolic=None, bp_diastolic=None, pulse_bpm=None, temp_c=None, spo2_pct=None,
        )  # fmt: skip
        result = client.post("/api/triage", json=rec.model_dump(mode="json")).json()
        flagged = bool(result["red_flags"]) and str(result["level"]) in ("1", "2")
        assert flagged == (item["key"] in urgent), (item["key"], result["level"], result["red_flags"])


def test_an_urgent_pick_is_flagged_and_published(client: TestClient, published: list[dict[str, Any]]) -> None:
    receipt = _draft(client, problems=["fever", "chest_pain"])
    assert receipt["code"] == "K-1"
    assert receipt["urgent"] is True
    assert set(receipt) == {"id", "code", "urgent"}, "the kiosk never gets a level"
    urgent = [e for e in published if e["type"] == "kiosk.urgent"]
    assert urgent == [
        {"type": "kiosk.urgent", "id": receipt["id"], "code": "K-1", "problems": ["Fever", "Chest pain"]}
    ]
    [open_] = client.get("/api/kiosk/drafts?status=open").json()
    assert open_["urgent"] == ["chest_pain"]


def test_a_non_urgent_draft_is_not_flagged(client: TestClient, published: list[dict[str, Any]]) -> None:
    receipt = _draft(client, problems=["cough", "fever"])
    assert receipt["urgent"] is False
    assert [e["type"] for e in published] == ["kiosk.draft"]


def test_the_kiosk_never_triages_or_queues(client: TestClient) -> None:
    _draft(client, problems=["chest_pain"])
    _draft(client, problems=["cough"])
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        assert s.scalar(select(func.count()).select_from(QueueItemRow)) == 0
        assert s.scalar(select(func.count()).select_from(TriageResultRow)) == 0


def test_draft_fields_are_worded_like_the_paper_form() -> None:
    cfg = get_settings()
    en = to_draft(DraftIn(**BASE | {"problems": ["fever", "cough"], "other_text": "since 3 days"}), cfg)
    assert en.chief_complaint == "fever, cough; since 3 days"
    assert (en.age_years, en.sex, en.arrival_mode) == ("58", "M", "walk-in")
    assert en.bp_systolic == en.pulse_bpm == en.spo2_pct == "", "vitals stay blank for the nurse"
    hi = to_draft(DraftIn(**BASE | {"lang": "hi", "problems": ["fever", "cough"], "speaker": "family"}), cfg)
    assert hi.chief_complaint == "बुखार, खाँसी"
    assert hi.arrival_mode == "brought by family"
    # Telugu script is not read by triage yet: Telugu answers fill in English.
    te = to_draft(DraftIn(**BASE | {"lang": "te", "problems": ["fever"]}), cfg)
    assert te.chief_complaint == "fever"
    # One item without a Hindi phrase keeps the whole complaint English (a mix can hide a red flag).
    mixed = to_draft(DraftIn(**BASE | {"lang": "hi", "problems": ["fever", "preg_bleed"]}), cfg)
    assert mixed.chief_complaint == "fever, bleeding in pregnancy"


def test_consume_once_then_409_and_it_leaves_the_open_list(client: TestClient) -> None:
    first = _draft(client, problems=["fever"])
    second = _draft(client, problems=["cough"])
    assert second["code"] == "K-2"
    assert [d["code"] for d in client.get("/api/kiosk/drafts").json()] == ["K-1", "K-2"]
    res = client.post(f"/api/kiosk/drafts/{first['id']}/consume", json={"role": "nurse"})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "consumed"
    assert res.json()["draft"]["chief_complaint"] == "fever"
    assert client.post(f"/api/kiosk/drafts/{first['id']}/consume").status_code == 409
    assert client.post("/api/kiosk/drafts/9999/consume").status_code == 404
    assert [d["code"] for d in client.get("/api/kiosk/drafts").json()] == ["K-2"]
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        audit = s.scalars(select(AuditRow).where(AuditRow.action.in_(["kiosk_draft", "kiosk_consume"]))).all()
    assert [(a.action, a.actor_role, a.reason) for a in audit] == [
        ("kiosk_draft", "kiosk", "K-1: fever"),
        ("kiosk_draft", "kiosk", "K-2: cough"),
        ("kiosk_consume", "nurse", "K-1 loaded"),
    ]


def test_urgent_drafts_list_first_and_old_drafts_expire(client: TestClient) -> None:
    _draft(client, problems=["cough"])
    _draft(client, problems=["snake_bite"])
    assert [d["code"] for d in client.get("/api/kiosk/drafts").json()] == ["K-2", "K-1"]
    db = client.app.state.db  # type: ignore[attr-defined]
    later = datetime.now() + timedelta(minutes=kiosk_config(get_settings()).draft_ttl_min + 1)
    assert open_drafts(db, get_settings(), later) == []


def test_bad_drafts_are_422(client: TestClient) -> None:
    assert client.post("/api/kiosk/drafts", json=BASE | {"problems": ["nope"]}).status_code == 422
    assert client.post("/api/kiosk/drafts", json=BASE | {"problems": ["fever", "fever"]}).status_code == 422
    assert client.post("/api/kiosk/drafts", json=BASE | {"other_text": "x" * 301}).status_code == 422
    assert client.post("/api/kiosk/drafts", json=BASE | {"age_years": 130}).status_code == 422
    assert client.post("/api/kiosk/drafts", json=BASE | {"lang": "fr"}).status_code == 422
