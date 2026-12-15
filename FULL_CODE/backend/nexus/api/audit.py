"""``GET /api/audit``: newest audit entries and whether the whole SHA-256 hash chain verifies."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import select

from nexus.api import deps
from nexus.api.schemas import AuditEntry, AuditResponse
from nexus.audit import verify_chain
from nexus.db.models import AuditRow

router = APIRouter(tags=["audit"])


@router.get("/audit", response_model=AuditResponse, summary="Audit log (newest first) with chain check")
def audit(request: Request, limit: Annotated[int, Query(ge=1, le=5000)] = 100) -> AuditResponse:
    db = deps.database(request)
    with db.sessions() as s:
        rows = list(s.scalars(select(AuditRow).order_by(AuditRow.id)))
    newest = rows[::-1][:limit]
    return AuditResponse(
        n_entries=len(rows),
        chain_valid=verify_chain(rows),
        entries=[AuditEntry.model_validate(r, from_attributes=True) for r in newest],
    )
