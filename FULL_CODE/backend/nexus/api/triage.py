"""``POST /api/triage``: one intake form -> full ``TriageResult`` with explanation."""

from __future__ import annotations

from fastapi import APIRouter

from nexus.api.schemas import TriageRequest
from nexus.contracts import TriageResult
from nexus.pipeline import triage

router = APIRouter(tags=["triage"])


@router.post(
    "/triage",
    response_model=TriageResult,
    summary="Triage one intake form",
    description="visit_id and arrival_ts are optional; the server fills them. The level is never less "
    "urgent than the rule floor; ABSTAIN means 'cannot assess, send to nurse now'.",
)
def triage_one(req: TriageRequest) -> TriageResult:
    return triage(req.to_record(), explain=True)
