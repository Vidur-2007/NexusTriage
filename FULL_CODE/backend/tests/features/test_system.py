"""F39: system status, online backup (same row counts), downtime, purge keeps audit rows and the chain."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select

from nexus.api import create_app
from nexus.audit import append_entry, verify_chain
from nexus.config import Settings
from nexus.db import open_database
from nexus.db.models import ActionRow, AuditRow, FeatureRecordRow, QueueItemRow, TokenRow, TriageHistoryRow
from nexus.features.l3.retention import purge
from nexus.features.l3.system import SystemEvent, backup, downtime


def _app(db: Path, backups: Path) -> FastAPI:
    app = create_app(db_path=db)
    app.state.backups_dir = backups
    return app


def _counts(path: Path) -> dict[str, int]:
    con = sqlite3.connect(str(path))
    try:
        tables = [
            r[0]
            for r in con.execute(
                "select name from sqlite_master where type='table' and name not like 'sqlite_%'"
            )
        ]
        return {t: con.execute(f'select count(*) from "{t}"').fetchone()[0] for t in tables}
    finally:
        con.close()


def test_status_backup_and_restart(synthetic_env: Settings, tmp_path: Path) -> None:
    db, backups = tmp_path / "sys.db", tmp_path / "backups"
    with TestClient(_app(db, backups)) as c:
        for _ in range(3):
            c.get("/api/health")
        c.post("/api/triage", json={"visit_id": "OPD-SYS0001", "arrival_ts": "2026-08-25T09:30:00", "age_years": 40, "sex": "M",
                                     "arrival_mode": "walk-in", "chief_complaint": "fever 2 days", "temp_c": 38.4})  # fmt: skip
        st = c.get("/api/system").json()
        assert st["journal_mode"] == "wal"
        assert st["integrity"]["ok"] is True
        assert st["latency"]["requests"] >= 4
        assert st["latency"]["p50_ms"] is not None
        assert {e["event"] for e in st["events"]} >= {"start", "integrity"}
        assert st["last_backup"] is None
        assert st["db_bytes"] > 0
        assert st["disk_free_bytes"] > 0
        b = c.post("/api/system/backup", json={"role": "admin"})
        assert b.status_code == 200, b.text
        info = b.json()
        live = _counts(db)
        copy = _counts(Path(info["path"]))
        live["audit_log"] -= 1  # the backup's own audit entry is written after the copy
        live["feature_records"] -= 1  # and so is its "backup" system event
        assert copy == live
        assert copy["triage_history"] == 1
        st2 = c.get("/api/system").json()
        assert st2["last_backup"]["file"] == info["file"]
        assert any(e["event"] == "backup" for e in st2["events"])
    with TestClient(_app(db, backups)) as c:  # restart on the same database
        st = c.get("/api/system").json()
        assert len(st["downtime"]) == 1
        assert st["downtime"][0]["clean"] is True
    with sqlite3.connect(str(db)) as con:
        actions = [r[0] for r in con.execute("select action from audit_log")]
    assert "system_backup" in actions


def test_backup_needs_admin_once_sign_in_is_installed(synthetic_env: Settings, tmp_path: Path) -> None:
    app = _app(tmp_path / "a.db", tmp_path / "b")
    app.add_api_route("/api/auth/login", lambda: {"ok": True}, methods=["POST"])
    with TestClient(app) as c:
        assert c.post("/api/system/backup", json={"role": "nurse"}).status_code == 403
        assert c.post("/api/system/backup", json={"role": "admin"}).status_code == 200


def test_backup_keeps_the_newest(tmp_path: Path) -> None:
    db = open_database(tmp_path / "k.db")
    try:
        files = [backup(db, tmp_path / "bk", keep=2).file for _ in range(3)]
    finally:
        db.dispose()
    assert sorted(p.name for p in (tmp_path / "bk").glob("nexus-*.db")) == files[1:]


def test_downtime_clean_and_unclean() -> None:
    t = datetime(2026, 12, 18, 9, 0)
    ev = lambda i, m, e: SystemEvent(id=i, at=t + timedelta(minutes=m), event=e, detail="")  # noqa: E731
    out = downtime(
        [ev(1, 0, "start"), ev(2, 30, "stop"), ev(3, 40, "start"), ev(4, 50, "backup"), ev(5, 70, "start")]
    )
    assert [(d.clean, d.minutes) for d in out] == [(False, 20.0), (True, 10.0)]  # newest first


def test_purge_keeps_audit_rows_and_the_chain(tmp_path: Path) -> None:
    db = open_database(tmp_path / "p.db")
    now = datetime(2026, 12, 18, 12, 0)
    old, new = now - timedelta(days=100), now - timedelta(days=2)
    try:
        with db.write_lock, db.sessions() as s, s.begin():
            for i, ts in enumerate([old, new]):
                s.add_all([
                    QueueItemRow(visit_id=f"V{i}", level="4", triaged_level="4", department="", red_flags="", arrival_ts=ts, status="seen", updated_at=ts),
                    ActionRow(visit_id=f"V{i}", action="accept", actor_role="nurse", before_level="4", after_level="4", reason="", ts=ts),
                    TriageHistoryRow(visit_id=f"V{i}", result_json="{}", created_at=ts, source="console"),
                    TokenRow(visit_id=f"V{i}", opd_date=ts.date().isoformat(), token_no=i + 1),
                    FeatureRecordRow(kind="incident", visit_id=f"V{i}", status="open", created_at=ts, updated_at=ts, payload_json="{}"),
                ])  # fmt: skip
                append_entry(
                    s,
                    action="accept",
                    actor_role="nurse",
                    config_hash="x",
                    manifest_version="m",
                    visit_id=f"V{i}",
                )
        dry = purge(db, 30, now=now, dry_run=True)
        assert dry["queue_items"] == dry["actions"] == dry["tokens"] == dry["feature_records"] == 1
        with db.sessions() as s:
            assert len(list(s.scalars(select(QueueItemRow)))) == 2  # dry run deleted nothing
        counts = purge(db, 30, now=now)
        assert counts == dry
        with db.sessions() as s:
            assert [q.visit_id for q in s.scalars(select(QueueItemRow))] == ["V1"]
            assert [t.visit_id for t in s.scalars(select(TokenRow))] == ["V1"]
            audit = list(s.scalars(select(AuditRow)))
        assert [a.action for a in audit] == [
            "accept",
            "accept",
            "purge",
        ]  # nothing removed, the purge appended
        assert verify_chain(audit)
    finally:
        db.dispose()
