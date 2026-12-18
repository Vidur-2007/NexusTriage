"""F13 adaptive follow-up questions API. Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F13).

- ``POST /api/followup/questions {visit_id}``: the questions worth asking for a triaged visit (max 3).
- ``POST /api/followup/preview {visit_id, answers}``: the stored form with the answers applied, re-triaged
  through the what-if path (nothing queued, nothing audited), compared with the stored triage.
- Using the update is a normal ``POST /api/triage`` with the same ``visit_id`` and ``source=followup``;
  an ``on_triaged`` handler adds a ``followup_apply`` audit entry next to the scaffold's triage entry.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.api import deps, events
from nexus.api.schemas import TriageRequest, WhatIfRequest
from nexus.api.triage import whatif
from nexus.audit import append_entry
from nexus.config import get_settings
from nexus.contracts import IntakeRecord, TriageResult
from nexus.db.models import QueueItemRow, TriageHistoryRow
from nexus.db.queue import get_item, get_result
from nexus.features.l1.followup import FollowupPreview, QuestionSet, apply_answers, pick_questions, preview

router = APIRouter(tags=["followup"])


class QuestionsRequest(BaseModel):
    visit_id: str


class PreviewRequest(BaseModel):
    visit_id: str
    answers: dict[str, list[str]] = Field(description="question id -> ticked option ids")


def _cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = get_settings().features.get("followup", {})
    return cfg


def _stored(request: Request, visit_id: str) -> tuple[IntakeRecord, TriageResult]:
    db = deps.database(request)
    result, record = get_result(db, visit_id), events.get_intake(db, visit_id)
    if result is None or record is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage and intake record")
    return record, result


@router.post(
    "/followup/questions",
    response_model=QuestionSet,
    summary="Follow-up questions for a triaged visit (at most 3; none when nothing is worth asking)",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def questions(req: QuestionsRequest, request: Request) -> QuestionSet:
    record, result = _stored(request, req.visit_id)
    cfg = _cfg()
    picked = pick_questions(result, record, cfg) if cfg.get("enabled", True) else []
    return QuestionSet(visit_id=req.visit_id, questions=picked)


@router.post(
    "/followup/preview",
    response_model=FollowupPreview,
    summary="Re-triage the form with the answers applied (what-if: nothing queued)",
    responses={
        404: {"description": "visit not triaged through the queue"},
        422: {"description": "bad answer"},
    },
)
async def preview_answers(req: PreviewRequest, request: Request) -> FollowupPreview:
    record, before = _stored(request, req.visit_id)
    try:
        updated = apply_answers(record, req.answers, _cfg())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    old, new = record.model_dump(), updated.model_dump()
    changes = {k: v for k, v in new.items() if old[k] != v}
    after = await whatif(WhatIfRequest(record=TriageRequest.model_validate(old), changes=changes))
    item = get_item(deps.database(request), req.visit_id, get_settings().policy, deps.now(request))
    return preview(before, after, updated, str(item.level) if item else None)


def _audit_apply(app: FastAPI, record: IntakeRecord, result: TriageResult, row: QueueItemRow) -> None:
    db = app.state.db
    actor = deps.actor_for_app(app, "nurse")
    with db.write_lock, db.sessions() as s, s.begin():
        history = s.scalars(
            select(TriageHistoryRow.result_json).where(TriageHistoryRow.visit_id == record.visit_id)
            .order_by(TriageHistoryRow.id.desc()).limit(2)
        ).all()  # fmt: skip
        before = str(TriageResult.model_validate_json(history[1]).level) if len(history) > 1 else ""
        append_entry(
            s, action="followup_apply", actor_role=actor.role, visit_id=record.visit_id, before_level=before,
            after_level=row.level, reason=f"re-triaged with follow-up answers (pipeline: {result.level})",
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip


@events.on_triaged
async def _on_triaged(
    app: FastAPI, record: IntakeRecord, result: TriageResult, row: QueueItemRow, source: str
) -> None:
    if source == "followup":
        await run_in_threadpool(_audit_apply, app, record, result, row)
