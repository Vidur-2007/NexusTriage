"""Internal referral board (F32). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

- ``GET /api/referrals/board``: departments, urgencies, checklist and the ack warning (board settings).
- ``GET /api/referrals/prefill/{visit_id}?reason=``: the note to start from: L1's handover lines (or, until
  that endpoint is merged, the stored triage reasons) plus "Reason for referral".
- ``POST /api/referrals``; ``GET /api/referrals?department=&open=``; ``POST /api/referrals/{id}/status``.
Every change is audited and published as ``referrals.updated``. Receiving departments are simulated in a
demo (a teammate clicks).
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from nexus.api import deps, events
from nexus.config import get_settings
from nexus.db.models import TokenRow
from nexus.db.queue import QueueError, get_result
from nexus.features.l2.referrals import (
    Referral,
    ReferralIn,
    StatusIn,
    change_status,
    create_referral,
    departments,
    list_referrals,
    prefill_note,
    referrals_config,
    today_start,
)

log = logging.getLogger(__name__)
router = APIRouter(tags=["referrals"])


class BoardConfig(BaseModel):
    departments: list[str]
    urgencies: list[str]
    checklist: list[str]
    ack_warn_min: float
    simulated: bool


class Prefill(BaseModel):
    note: str
    source: Literal["handover", "triage"]


def _http(exc: QueueError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.detail)


def _handover_lines(request: Request, visit_id: str) -> list[str] | None:
    """L1's handover summary lines when their endpoint is merged (``nexus.api.handover.build``), else None."""
    from nexus.api import handover as l1

    build = getattr(l1, "build", None)
    if build is None:
        return None
    try:
        out = build(request, visit_id)
    except Exception:
        log.exception("handover summary failed for %s", visit_id)
        return None
    lines = getattr(out, "lines", None)
    return [str(x) for x in lines] if lines else None


def _fallback_lines(request: Request, visit_id: str) -> list[str]:
    db = deps.database(request)
    result = get_result(db, visit_id)
    record = events.get_intake(db, visit_id)
    lines: list[str] = []
    if record is not None and record.chief_complaint:
        lines.append(f'C/O: "{record.chief_complaint.strip()[:160]}"')
    if result is not None:
        flags = ", ".join(result.red_flags) or "none"
        lines.append(f"Triage: Level {result.level}, {result.department or 'nurse now'}; red flags: {flags}")
        lines += (
            result.explanation.reasons[: referrals_config(get_settings()).handover_fallback_reasons]
            if result.explanation
            else []
        )
    return lines


def _prefill(request: Request, visit_id: str, reason: str) -> Prefill:
    lines = _handover_lines(request, visit_id)
    if lines:
        return Prefill(note=prefill_note(lines, [], reason), source="handover")
    return Prefill(note=prefill_note(None, _fallback_lines(request, visit_id), reason), source="triage")


def _token(request: Request, visit_id: str) -> int | None:
    with deps.database(request).sessions() as s:
        row = s.get(TokenRow, visit_id)
        return row.token_no if row else None


@router.get("/referrals/board", response_model=BoardConfig, summary="Referral board settings (F32)")
def board() -> BoardConfig:
    cfg = get_settings()
    rc = referrals_config(cfg)
    return BoardConfig(
        departments=departments(cfg), urgencies=rc.urgencies, checklist=rc.checklist,
        ack_warn_min=rc.ack_warn_min, simulated=rc.receiving_simulated,
    )  # fmt: skip


@router.get(
    "/referrals/prefill/{visit_id}",
    response_model=Prefill,
    summary="The referral note to start from: handover summary plus the reason (F32)",
)
async def prefill(visit_id: str, request: Request, reason: str = "") -> Prefill:
    return await run_in_threadpool(_prefill, request, visit_id, reason)


@router.post(
    "/referrals",
    response_model=Referral,
    summary="Refer a patient to another department (F32, audited)",
    description="The note defaults to the prefill (handover summary + reason). Status starts at sent.",
    responses={
        404: {"description": "not in the queue"},
        422: {"description": "unknown department or urgency"},
    },
)
async def create(body: ReferralIn, request: Request) -> Referral:
    actor = deps.actor(request, body.role, default="doctor")
    note = (
        body.note.strip()
        if body.note and body.note.strip()
        else (await run_in_threadpool(_prefill, request, body.visit_id, body.reason)).note
    )
    token = await run_in_threadpool(_token, request, body.visit_id)
    try:
        ref = await run_in_threadpool(
            create_referral, deps.database(request), body, note, token, actor, get_settings()
        )
    except QueueError as exc:
        raise _http(exc) from exc
    deps.hub(request).publish(
        {"type": "referrals.updated", "id": ref.id, "status": ref.status, "to_department": ref.to_department}
    )
    return ref


@router.get("/referrals", response_model=list[Referral], summary="Referrals today, newest first (F32)")
async def referrals(
    request: Request,
    department: str | None = Query(None, description="receiving department"),
    open_only: bool = Query(False, alias="open", description="only sent or acknowledged"),
) -> list[Referral]:
    now = datetime.now()
    return await run_in_threadpool(
        list_referrals, deps.database(request), get_settings(), now, department, open_only, today_start(now)
    )


@router.post(
    "/referrals/{referral_id}/status",
    response_model=Referral,
    summary="Acknowledge, complete (Patient sent) or reject a referral (F32, audited)",
    description="sent -> acknowledged -> completed, or rejected (with a reason) from sent or acknowledged. "
    "completed needs every transfer checklist item ticked.",
    responses={
        404: {"description": "no such referral"},
        409: {"description": "not allowed from the current status"},
        422: {"description": "missing reason or checklist"},
    },
)
async def status(referral_id: int, body: StatusIn, request: Request) -> Referral:
    actor = deps.actor(request, body.role, default="nurse")
    try:
        ref = await run_in_threadpool(
            change_status, deps.database(request), referral_id, body, actor, get_settings()
        )
    except QueueError as exc:
        raise _http(exc) from exc
    deps.hub(request).publish(
        {"type": "referrals.updated", "id": ref.id, "status": ref.status, "to_department": ref.to_department}
    )
    return ref
