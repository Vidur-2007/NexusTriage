"""F10 input quality API. Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F10).

``GET /api/quality/{visit_id}``: the quality report of a triaged visit, from its stored intake record and
triage result. Read-only: it never changes a level.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from nexus.api import deps, events
from nexus.config import get_settings
from nexus.db.queue import get_result
from nexus.features.l1.quality import QualityReport, assess_quality

router = APIRouter(tags=["quality"])


def _cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = get_settings().features.get("quality", {})
    return cfg


@router.get(
    "/quality/{visit_id}",
    response_model=QualityReport,
    summary="Input quality score, unusual-input warning and contradictions (never changes the level)",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def quality(visit_id: str, request: Request) -> QualityReport:
    db = deps.database(request)
    result = get_result(db, visit_id)
    record = events.get_intake(db, visit_id)
    if result is None or record is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage and intake record")
    return assess_quality(record, result, _cfg())
