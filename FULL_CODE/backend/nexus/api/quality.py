"""F10 input quality API. Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F10).

``GET /api/quality/{visit_id}``: the quality report of a triaged visit, from its stored intake record and
triage result. ``GET /api/quality/{visit_id}/structure`` (F26): the structured complaint, alternative
departments and "possible" flags. Read-only: neither changes a level.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request

from nexus.api import deps, events
from nexus.config import get_settings
from nexus.db.queue import get_result
from nexus.features.l1.quality import QualityReport, assess_quality
from nexus.features.l1.risk import RiskBadge, risk_badges
from nexus.features.l1.structure import ComplaintStructure, structure_complaint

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


@router.get(
    "/quality/{visit_id}/structure",
    response_model=ComplaintStructure,
    summary="Structured complaint, top-3 departments and 'possible, not confirmed' flags (F26)",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def structure(visit_id: str, request: Request) -> ComplaintStructure:
    result = get_result(deps.database(request), visit_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage")
    cfg: dict[str, Any] = get_settings().features.get("reference", {})
    return structure_complaint(result, cfg)


@router.get(
    "/quality/{visit_id}/risk",
    response_model=list[RiskBadge],
    summary="Risk badges: infant, child, elderly, pregnant, postpartum, insulin, chemotherapy, ambulance (F27)",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def risk(visit_id: str, request: Request) -> list[RiskBadge]:
    db = deps.database(request)
    result, record = get_result(db, visit_id), events.get_intake(db, visit_id)
    if result is None or record is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage and intake record")
    cfg: dict[str, Any] = get_settings().features.get("reference", {})
    return risk_badges(record, result, cfg.get("risk_badges", {}))
