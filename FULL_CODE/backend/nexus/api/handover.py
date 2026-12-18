"""F2 doctor handover summary API. Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F2).

``GET /api/queue/{visit_id}/handover`` returns the seven-line summary of ``nexus.features.l1.handover``;
the printable slip gets the same lines as a section (order 50). The doctor view (L2 F17) calls the same
endpoint.
"""

from __future__ import annotations

from html import escape
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select

from nexus.api import deps, events, slip_extras
from nexus.config import get_settings
from nexus.contracts import TriageResult
from nexus.db import Database
from nexus.db.models import ActionRow, TokenRow
from nexus.db.queue import QueueItem, get_item, get_result
from nexus.features.l1.handover import Handover, StaffAction, handover_summary

router = APIRouter(tags=["handover"])


def _cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = get_settings().features.get("handover", {})
    return cfg


def _actions(db: Database, visit_id: str) -> list[StaffAction]:
    with db.sessions() as s:
        rows = s.scalars(select(ActionRow).where(ActionRow.visit_id == visit_id).order_by(ActionRow.id))
        return [
            StaffAction(
                action=r.action,
                actor_role=r.actor_role,
                before_level=r.before_level,
                after_level=r.after_level,
                reason=r.reason,
                ts=r.ts,
            )
            for r in rows
        ]


def _token(db: Database, item: QueueItem | None) -> int | None:
    """The visit's token for the day it arrived (F6 tokens table; None when F6 has not issued one)."""
    if item is None:
        return None
    with db.sessions() as s:
        row = s.get(TokenRow, item.visit_id)
    return row.token_no if row is not None and row.opd_date == item.arrival_ts.date().isoformat() else None


def build(request: Request, visit_id: str, result: TriageResult | None = None) -> Handover | None:
    """The handover for a queued visit, or None when it has no stored triage or intake record."""
    db = deps.database(request)
    result = result or get_result(db, visit_id)
    record = events.get_intake(db, visit_id)
    if result is None or record is None:
        return None
    now = deps.now(request)
    item = get_item(db, visit_id, get_settings().policy, now)
    return handover_summary(
        record, result, item, _actions(db, visit_id), cfg=_cfg(), token=_token(db, item), now=now
    )


@router.get(
    "/queue/{visit_id}/handover",
    response_model=Handover,
    summary="Doctor handover summary: seven plain lines, no model or LLM",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def handover(visit_id: str, request: Request) -> Handover:
    out = build(request, visit_id)
    if out is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage and intake record")
    return out


def slip_section(result: TriageResult, item: QueueItem | None, request: Request) -> str:
    """The handover box on the printable slip; every line is HTML-escaped."""
    if not _cfg().get("enabled", True):
        return ""
    out = build(request, result.visit_id, result)
    if out is None:
        return ""
    lines = "<br>".join(escape(line) for line in out.lines)
    return (
        '<h2>Handover</h2><div class="handover" style="border:1px solid #999;padding:8px 10px;'
        f'font-size:13px;line-height:1.45">{lines}</div>'
    )


slip_extras.register(50, slip_section)
