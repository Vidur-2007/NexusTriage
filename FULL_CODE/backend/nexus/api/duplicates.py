"""F22 duplicate-registration detection API. Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F22).

- An ``on_triaged`` handler compares each new form (sources in ``duplicates.yaml``) with the same day's
  queued visits; a match is stored and published on the feed as ``duplicates.suspected``.
- ``GET /api/duplicates?status=open``: the suspicions, newest first.
- ``POST /api/duplicates/{id} {decision, role}``: "same_patient" keeps the more urgent visit and marks the
  other seen ("duplicate of …"); "different" closes the suspicion. Audited as ``duplicates_decide``;
  published as ``duplicates.decided``.
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from nexus.api import deps, events
from nexus.config import get_settings
from nexus.contracts import IntakeRecord, TriageResult
from nexus.db.models import QueueItemRow
from nexus.db.queue import to_item
from nexus.features.l1.duplicates import (
    Decision,
    Duplicate,
    DuplicateError,
    decide,
    find_duplicates,
    list_duplicates,
)

router = APIRouter(tags=["duplicates"])


class DecisionRequest(BaseModel):
    decision: Decision
    role: Literal["nurse", "doctor"] = "nurse"


def _cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = get_settings().features.get("duplicates", {})
    return cfg


@router.get(
    "/duplicates",
    response_model=list[Duplicate],
    summary="Suspected duplicate registrations (a heuristic: the pack has no patient identity)",
)
def duplicates(
    request: Request, status: Literal["open", "same_patient", "different"] | None = Query(default=None)
) -> list[Duplicate]:
    return list_duplicates(deps.database(request), status)


@router.post(
    "/duplicates/{dup_id}",
    response_model=Duplicate,
    summary="Decide a suspicion: same patient (keep the more urgent visit) or different",
    responses={404: {"description": "unknown id"}, 409: {"description": "already decided"}},
)
async def decide_duplicate(dup_id: int, req: DecisionRequest, request: Request) -> Duplicate:
    settings = get_settings()
    actor = deps.actor(request, req.role)
    try:
        dup, seen = await run_in_threadpool(
            decide, deps.database(request), dup_id, req.decision, actor, settings
        )
    except DuplicateError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    hub = deps.hub(request)
    if seen is not None:
        hub.publish(
            {
                "type": "remove",
                "item": to_item(seen, settings.policy, deps.now(request)).model_dump(mode="json"),
            }
        )
        await events.emit_action(request.app, seen, "seen", actor)
    hub.publish({"type": "duplicates.decided", "duplicate": dup.model_dump(mode="json")})
    return dup


@events.on_triaged
async def _on_triaged(
    app: FastAPI, record: IntakeRecord, result: TriageResult, row: QueueItemRow, source: str
) -> None:
    cfg = _cfg()
    if not cfg.get("enabled", True) or source not in cfg.get("sources", ["console", "recheck", "followup"]):
        return
    for dup in await run_in_threadpool(find_duplicates, app.state.db, record, cfg):
        app.state.hub.publish({"type": "duplicates.suspected", "duplicate": dup.model_dump(mode="json")})
