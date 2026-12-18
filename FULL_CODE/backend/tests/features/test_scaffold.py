"""Feature-pack scaffold (docs/specs/features/00-OVERALL-SPEC.md Section 4.1): new tables, event bus,
call/seen, keep-more-urgent re-triage, stored intake records, slip sections and stub routers."""

from __future__ import annotations

from collections.abc import Iterator
from html import escape
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select

from nexus.api import FEATURE_ROUTERS, create_app, events, slip_extras
from nexus.config import Settings
from nexus.db import open_database
from nexus.db.models import AuditRow, Base, TriageHistoryRow
from nexus.db.records import add_record, get_record, list_records, update_record
from tests.conftest import make_record

L1_VITALS = {"bp_systolic": 66, "bp_diastolic": 40, "spo2_pct": 87}
OLD_TABLES = ("queue_items", "actions", "audit_log", "triage_results")
NEW_TABLES = ("intake_records", "triage_history", "alerts", "tokens", "feature_records")


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "scaffold.db")) as c:
        yield c


def _form(visit_id: str, **fields: Any) -> dict[str, Any]:
    return make_record(visit_id=visit_id, **fields).model_dump(mode="json")


def _queued(client: TestClient, visit_id: str) -> dict[str, Any] | None:
    return next((i for i in client.get("/api/queue").json() if i["visit_id"] == visit_id), None)


def _history(client: TestClient, visit_id: str) -> list[TriageHistoryRow]:
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        return list(s.scalars(select(TriageHistoryRow).where(TriageHistoryRow.visit_id == visit_id)))


# --- database --------------------------------------------------------------------------------------


def test_new_tables_are_added_to_an_existing_database(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    engine = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(engine, tables=[Base.metadata.tables[t] for t in OLD_TABLES])
    with engine.begin() as conn:
        conn.exec_driver_sql(
            "INSERT INTO queue_items VALUES ('OPD-OLD00001','3','3','','','2026-08-25 09:00:00','waiting',"
            "'2026-08-25 09:00:00')"
        )
    assert set(inspect(engine).get_table_names()) == set(OLD_TABLES)
    engine.dispose()

    db = open_database(path)
    try:
        assert set(inspect(db.engine).get_table_names()) >= set(OLD_TABLES + NEW_TABLES)
        with db.engine.connect() as conn:
            assert conn.exec_driver_sql("SELECT visit_id FROM queue_items").scalar() == "OPD-OLD00001"
    finally:
        db.dispose()


def test_feature_records_helpers(tmp_path: Path) -> None:
    db = open_database(tmp_path / "records.db")
    try:
        a = add_record(db, "task", {"note": "bring report", "due_min": 15}, visit_id="OPD-T1", status="open")
        add_record(db, "task", {"note": "escort"}, visit_id="OPD-T2", status="done")
        add_record(db, "referral", {"to": "Cardiology"}, visit_id="OPD-T1")
        assert get_record(db, a.id) == a
        assert a.payload == {"note": "bring report", "due_min": 15}
        assert [r.visit_id for r in list_records(db, "task")] == ["OPD-T1", "OPD-T2"]
        assert [r.id for r in list_records(db, "task", status="open")] == [a.id]
        assert [r.kind for r in list_records(db, "referral", visit_id="OPD-T1")] == ["referral"]
        assert list_records(db, "task", since=a.created_at.replace(year=2100)) == []
        updated = update_record(db, a.id, status="done", payload={"note": "done"})
        assert updated is not None
        assert (updated.status, updated.payload) == ("done", {"note": "done"})
        assert update_record(db, 999, status="x") is None
        assert get_record(db, 999) is None
    finally:
        db.dispose()


# --- config and routers ----------------------------------------------------------------------------


def test_feature_configs_load(base_settings: Settings) -> None:
    owners: dict[str, str] = {}
    for path in sorted((base_settings.config_dir / "features").glob("*.yaml")):
        owners[path.stem] = path.read_text().split(".")[0].removeprefix("# Owner: ")
    assert set(base_settings.features) == set(owners)
    assert len(owners) == 36
    assert all(cfg["enabled"] is True for cfg in base_settings.features.values())
    assert {owners[n] for n in ("alerts", "waits", "ops")} == {"L1", "L2", "L3"}
    assert "admin" in base_settings.policy.roles


def test_stub_routers_are_registered(client: TestClient) -> None:
    tags = {t["name"] for t in client.get("/openapi.json").json()["tags"]}
    names = {r.router.tags[0] for r in FEATURE_ROUTERS}
    assert len(names) == 27
    assert names <= tags
    assert {"alerts", "tokens", "twin", "safetyboard"} <= names


# --- triage, history and the stored intake form ----------------------------------------------------


def test_triage_stores_intake_record_and_history(client: TestClient) -> None:
    form = _form("OPD-SCF00001", chief_complaint="fever for 2 days", known_conditions="sugar")
    assert client.post("/api/triage", json=form).status_code == 200
    stored = client.get("/api/queue/OPD-SCF00001/record")
    assert stored.status_code == 200
    assert stored.json() == form
    assert client.post("/api/triage", json={**form, "source": "recheck"}).status_code == 200
    assert [h.source for h in _history(client, "OPD-SCF00001")] == ["console", "recheck"]
    assert client.get("/api/queue/OPD-NOPE0000/record").status_code == 404


def test_not_enqueued_triage_is_not_stored(client: TestClient) -> None:
    client.post("/api/triage?enqueue=false", json=_form("OPD-SCF00002"))
    assert client.get("/api/queue/OPD-SCF00002/record").status_code == 404


def test_retriage_keeps_the_more_urgent_level(client: TestClient) -> None:
    form = _form("OPD-SCF00003")
    routine = client.post("/api/triage", json=form).json()["level"]
    assert routine in (4, 5)
    act = {"action": "override", "new_level": 2, "reason": "looks unwell", "role": "nurse"}
    assert client.post("/api/queue/OPD-SCF00003/action", json=act).status_code == 200
    # Same form again: the pipeline still says routine, the nurse's Level 2 stays.
    again = client.post("/api/triage", json={**form, "source": "recheck"}).json()
    assert again["level"] == routine
    item = _queued(client, "OPD-SCF00003")
    assert item is not None
    assert (item["level"], item["triaged_level"]) == (2, routine)
    entries = client.get("/api/audit").json()["entries"]
    assert "kept current 2 (more urgent)" in entries[0]["reason"]
    # A re-check with critical vitals makes it more urgent.
    worse = client.post("/api/triage", json={**form, **L1_VITALS, "source": "recheck"}).json()
    assert worse["level"] == 1
    item = _queued(client, "OPD-SCF00003")
    assert item is not None
    assert item["level"] == 1


def test_call_and_seen_change_status_only(client: TestClient) -> None:
    level = client.post("/api/triage", json=_form("OPD-SCF00004")).json()["level"]
    with client.websocket_connect("/api/queue/stream") as ws:
        assert ws.receive_json()["item"]["visit_id"] == "OPD-SCF00004"  # snapshot
        called = client.post("/api/queue/OPD-SCF00004/action", json={"action": "call"}).json()
        assert (called["status"], called["level"]) == ("called", level)
        assert ws.receive_json()["type"] == "upsert"
        seen = client.post("/api/queue/OPD-SCF00004/action", json={"action": "seen", "role": "doctor"}).json()
        assert (seen["status"], seen["level"]) == ("seen", level)
        event = ws.receive_json()
        assert (event["type"], event["item"]["visit_id"]) == ("remove", "OPD-SCF00004")
    assert _queued(client, "OPD-SCF00004") is None  # seen leaves the queue
    actions = [e["action"] for e in client.get("/api/audit").json()["entries"][:2]]
    assert actions == ["seen", "call"]
    bad = client.post("/api/queue/OPD-SCF00004/action", json={"action": "call", "role": "admin"})
    assert bad.status_code == 422  # admin views; it cannot act on the queue


# --- event bus -------------------------------------------------------------------------------------


def test_event_handlers_run_and_failures_do_not_break_triage(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[tuple[str, str]] = []

    def broken(*_: Any) -> None:
        raise RuntimeError("feature bug")

    async def record_async(app: Any, record: Any, result: Any, row: Any, source: str) -> None:
        seen.append((record.visit_id, source))

    def on_act(app: Any, row: Any, action: str, actor: Any) -> None:
        seen.append((row.visit_id, f"{action}:{actor.role}"))

    monkeypatch.setattr(events, "_triaged", [broken, record_async])
    monkeypatch.setattr(events, "_action", [broken, on_act])
    resp = client.post("/api/triage", json=_form("OPD-SCF00005"))
    assert resp.status_code == 200
    assert client.post("/api/queue/OPD-SCF00005/action", json={"action": "accept"}).status_code == 200
    assert seen == [("OPD-SCF00005", "console"), ("OPD-SCF00005", "accept:nurse")]
    assert len(_history(client, "OPD-SCF00005")) == 1


def test_startup_shutdown_hooks_and_middleware(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    class Stamp:
        def __init__(self, app: Any, value: str) -> None:
            self.app, self.value = app, value

        async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
            async def stamped(message: dict[str, Any]) -> None:
                if message["type"] == "http.response.start":
                    message["headers"] = [*message.get("headers", []), (b"x-stamp", self.value.encode())]
                await send(message)

            await self.app(scope, receive, stamped if scope["type"] == "http" else send)

    def broken(_: Any) -> None:
        raise RuntimeError("startup bug")

    monkeypatch.setattr(events, "_startup", [broken, lambda app: calls.append("start")])
    monkeypatch.setattr(events, "_shutdown", [lambda app: calls.append("stop")])
    monkeypatch.setattr(events, "_middlewares", [])
    events.add_middleware(Stamp, value="scaffold")
    with TestClient(create_app(db_path=tmp_path / "hooks.db")) as c:
        assert calls == ["start"]
        assert c.get("/api/health").headers["x-stamp"] == "scaffold"
    assert calls == ["start", "stop"]


# --- slip sections ---------------------------------------------------------------------------------


def test_slip_renders_registered_sections_after_decision(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def handover(result: Any, item: Any, request: Any) -> str:
        return f"<h2>Handover</h2><p>{escape('<b>' + result.visit_id + '</b>')}</p>"

    def broken(*_: Any) -> str:
        raise RuntimeError("section bug")

    monkeypatch.setattr(slip_extras, "_sections", [])
    slip_extras.register(50, handover)
    slip_extras.register(10, broken)
    slip_extras.register(20, lambda result, item, request: "<h2>First</h2>")
    client.post("/api/triage", json=_form("OPD-SCF00006"))
    html = client.get("/api/queue/OPD-SCF00006/slip").text
    assert html.index("<h2>Decision</h2>") < html.index("<h2>First</h2>") < html.index("<h2>Handover</h2>")
    assert "&lt;b&gt;OPD-SCF00006&lt;/b&gt;" in html


def test_audit_chain_stays_valid(client: TestClient) -> None:
    form = _form("OPD-SCF00007")
    client.post("/api/triage", json=form)
    client.post("/api/triage", json={**form, "source": "followup"})
    client.post("/api/queue/OPD-SCF00007/action", json={"action": "call"})
    audit = client.get("/api/audit").json()
    assert audit["chain_valid"] is True
    db = client.app.state.db  # type: ignore[attr-defined]
    with db.sessions() as s:
        assert len(list(s.scalars(select(AuditRow)))) == audit["n_entries"]
