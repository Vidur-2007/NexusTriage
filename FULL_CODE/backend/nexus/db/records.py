"""Generic ``feature_records`` helpers for the light feature packs (00-OVERALL-SPEC.md Section 4.1).

One table holds kiosk drafts, consult notes, referrals, tasks, visit notes, feedback, incidents,
pre-alerts, duplicates, consent and timings, told apart by ``kind``. The payload is stored as JSON text
and returned as a dict. Callers that change state also write an audit entry (``<feature>_<verb>``).
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select

from nexus.db import Database
from nexus.db.models import FeatureRecordRow


class FeatureRecord(BaseModel):
    id: int
    kind: str
    visit_id: str
    status: str
    created_at: datetime
    updated_at: datetime
    payload: dict[str, Any]


def _out(row: FeatureRecordRow) -> FeatureRecord:
    return FeatureRecord(
        id=row.id, kind=row.kind, visit_id=row.visit_id, status=row.status, created_at=row.created_at,
        updated_at=row.updated_at, payload=json.loads(row.payload_json or "{}"),
    )  # fmt: skip


def add_record(
    db: Database, kind: str, payload: dict[str, Any], visit_id: str = "", status: str = ""
) -> FeatureRecord:
    """Insert one record and return it (with its id)."""
    now = datetime.now()
    with db.write_lock, db.sessions() as s, s.begin():
        row = FeatureRecordRow(
            kind=kind, visit_id=visit_id, status=status, created_at=now, updated_at=now,
            payload_json=json.dumps(payload, ensure_ascii=False, default=str),
        )  # fmt: skip
        s.add(row)
        s.flush()
        return _out(row)


def get_record(db: Database, record_id: int) -> FeatureRecord | None:
    """One record by id, or None."""
    with db.sessions() as s:
        row = s.get(FeatureRecordRow, record_id)
        return _out(row) if row else None


def list_records(
    db: Database,
    kind: str,
    visit_id: str | None = None,
    status: str | None = None,
    since: datetime | None = None,
) -> list[FeatureRecord]:
    """Records of one kind, oldest first, optionally for one visit, one status, or created since a time."""
    query = select(FeatureRecordRow).where(FeatureRecordRow.kind == kind)
    if visit_id is not None:
        query = query.where(FeatureRecordRow.visit_id == visit_id)
    if status is not None:
        query = query.where(FeatureRecordRow.status == status)
    if since is not None:
        query = query.where(FeatureRecordRow.created_at >= since)
    with db.sessions() as s:
        return [_out(r) for r in s.scalars(query.order_by(FeatureRecordRow.id))]


def update_record(
    db: Database, record_id: int, *, status: str | None = None, payload: dict[str, Any] | None = None
) -> FeatureRecord | None:
    """Change a record's status and/or replace its payload; None when the id does not exist."""
    with db.write_lock, db.sessions() as s, s.begin():
        row = s.get(FeatureRecordRow, record_id)
        if row is None:
            return None
        if status is not None:
            row.status = status
        if payload is not None:
            row.payload_json = json.dumps(payload, ensure_ascii=False, default=str)
        row.updated_at = datetime.now()
        return _out(row)
