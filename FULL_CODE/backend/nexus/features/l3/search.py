"""Visit search and audit filters (L3 spec F51; catalogue 312, 330).

- ``search_visits(cfg, db, day, q)``: the day's queue by visit id (substring), token number or complaint
  words (every word must appear), each hit linking to the emergency journey page.
- ``filter_audit(db, ...)``: audit entries filtered by action, role, visit and local date, newest first,
  while the chain check still runs over the whole log (a filter never hides a broken chain).
"""

from __future__ import annotations

import datetime as dt
import json
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.api.schemas import AuditEntry
from nexus.audit import verify_chain
from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import AuditRow, IntakeRecordRow, QueueItemRow, TokenRow
from nexus.features.l3.config import feature_cfg

Match = Literal["visit", "token", "complaint"]


class VisitHit(BaseModel):
    visit_id: str
    token_no: int | None
    level: str
    department: str
    status: str
    arrival_ts: str
    complaint: str
    matched: list[Match]
    href: str = Field(description="journey page for the visit")


class VisitSearch(BaseModel):
    date: str
    q: str
    total: int = Field(description="matches before the limit")
    hits: list[VisitHit]


class AuditFiltered(BaseModel):
    n_entries: int = Field(description="whole log")
    chain_valid: bool = Field(description="checked over the whole log, not only the matches")
    matched: int
    entries: list[AuditEntry] = Field(description="newest matches first, up to the limit")
    actions: list[str] = Field(description="every action in the log, for the filter list")
    roles: list[str]


def _token_query(q: str) -> int | None:
    t = q.strip().lstrip("#").removeprefix("T").removeprefix("t").strip()
    return int(t) if t.isdigit() else None


def search_visits(cfg: Settings, db: Database, day: dt.date, q: str) -> VisitSearch:
    """Visits that arrived on ``day`` matching ``q``; empty for a blank query."""
    ocfg = feature_cfg(cfg, "ops")
    limit, min_id = int(ocfg.get("search_limit", 25)), int(ocfg.get("search_min_id_chars", 3))
    text = " ".join(q.split()).lower()
    iso = day.isoformat()
    if not text:
        return VisitSearch(date=iso, q=q, total=0, hits=[])
    token = _token_query(text)
    words = text.split()
    with db.sessions() as s:
        queue = [r for r in s.scalars(select(QueueItemRow)) if r.arrival_ts.date() == day]
        ids = {r.visit_id for r in queue}
        tokens = {
            t.visit_id: t.token_no for t in s.scalars(select(TokenRow).where(TokenRow.visit_id.in_(ids)))
        }
        forms = {r.visit_id: r.record_json for r in s.scalars(select(IntakeRecordRow).where(IntakeRecordRow.visit_id.in_(ids)))}  # fmt: skip
    hits: list[VisitHit] = []
    for r in sorted(queue, key=lambda r: r.arrival_ts, reverse=True):
        complaint = (
            str(json.loads(forms[r.visit_id]).get("chief_complaint") or "") if r.visit_id in forms else ""
        )
        matched: list[Match] = []
        if len(text) >= min_id and text in r.visit_id.lower():
            matched.append("visit")
        if token is not None and tokens.get(r.visit_id) == token:
            matched.append("token")
        if complaint and all(w in complaint.lower() for w in words):
            matched.append("complaint")
        if matched:
            hits.append(VisitHit(
                visit_id=r.visit_id, token_no=tokens.get(r.visit_id), level=r.level, department=r.department,
                status=r.status, arrival_ts=r.arrival_ts.isoformat(timespec="seconds"), complaint=complaint,
                matched=matched, href=f"/emergencies?visit={r.visit_id}",
            ))  # fmt: skip
    return VisitSearch(date=iso, q=q, total=len(hits), hits=hits[:limit])


def _local_date(ts: str, offset_min: int) -> str:
    when = dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    return (when.astimezone(dt.UTC) + dt.timedelta(minutes=offset_min)).date().isoformat()


def filter_audit(db: Database, *, action: str = "", role: str = "", visit: str = "", date: str = "",
                 tz_offset_min: int = 0, limit: int = 500) -> AuditFiltered:  # fmt: skip
    """Audit entries matching every given filter (blank = any); ``date`` is local to ``tz_offset_min``."""
    with db.sessions() as s:
        rows = list(s.scalars(select(AuditRow).order_by(AuditRow.id)))
    v = visit.strip().lower()
    match = [
        r for r in rows
        if (not action or r.action == action) and (not role or r.actor_role == role)
        and (not v or v in r.visit_id.lower()) and (not date or _local_date(r.ts, tz_offset_min) == date)
    ]  # fmt: skip
    return AuditFiltered(
        n_entries=len(rows), chain_valid=verify_chain(rows), matched=len(match),
        entries=[AuditEntry.model_validate(r, from_attributes=True) for r in match[::-1][:limit]],
        actions=sorted({r.action for r in rows}), roles=sorted({r.actor_role for r in rows}),
    )  # fmt: skip


__all__ = ["AuditFiltered", "VisitSearch", "filter_audit", "search_visits"]
