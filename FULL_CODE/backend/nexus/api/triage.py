"""``POST /api/triage`` (one form -> ``TriageResult``, queued and audited) and ``POST /api/whatif``."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from nexus.api import deps, events
from nexus.api.schemas import TriageRequest, WhatIfRequest
from nexus.config import get_settings
from nexus.contracts import TriageResult
from nexus.db.queue import record_triage, to_item
from nexus.pipeline import triage

router = APIRouter(tags=["triage"])


@router.post(
    "/triage",
    response_model=TriageResult,
    summary="Triage one intake form",
    description="visit_id and arrival_ts are optional; the server fills them. The level is never less "
    "urgent than the rule floor; ABSTAIN means 'cannot assess, send to nurse now'. With enqueue=true "
    "(default) the visit enters the live queue and the triage is written to the audit log. Re-triaging a "
    "queued visit (same visit_id) keeps the more urgent of the new and the current level.",
)
async def triage_one(req: TriageRequest, request: Request, enqueue: bool = True) -> TriageResult:
    record = req.to_record()
    result = await run_in_threadpool(triage, record, explain=True)
    if enqueue:
        actor = deps.actor(request, "system")
        row = await run_in_threadpool(record_triage, deps.database(request), result, record.arrival_ts, actor)
        item = to_item(row, get_settings().policy, deps.now(request))
        deps.hub(request).publish({"type": "upsert", "item": item.model_dump(mode="json")})
        await events.emit_triaged(request.app, record, result, row, req.source or "console")
    return result


@router.post(
    "/whatif",
    response_model=TriageResult,
    summary="Re-triage a form with some fields changed (console sliders)",
    description="Applies `changes` (IntakeRecord field -> new value) to `record` and triages the result. "
    "Nothing is queued or audited.",
)
async def whatif(req: WhatIfRequest) -> TriageResult:
    unknown = sorted(set(req.changes) - set(TriageRequest.model_fields))
    if unknown:
        raise RequestValidationError(
            [{"type": "extra_forbidden", "loc": ("body", "changes", f), "msg": "unknown field", "input": f}
             for f in unknown]
        )  # fmt: skip
    try:
        changed = TriageRequest.model_validate({**req.record.model_dump(), **req.changes})
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc
    return await run_in_threadpool(triage, changed.to_record(), explain=True)
