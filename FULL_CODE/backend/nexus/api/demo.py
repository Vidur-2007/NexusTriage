"""``GET /api/demo-cases``: the 8 demo cases of master spec Section 12 (ids in config/demo.yaml).

The records are read from intake_train.csv by visit_id once, at startup (``app.state.demo_records``).
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from nexus.api.schemas import DemoCase
from nexus.config import get_settings
from nexus.contracts import IntakeRecord

router = APIRouter(tags=["demo"])


@router.get("/demo-cases", response_model=list[DemoCase], summary="The 8 demo cases with expected outcomes")
def demo_cases(request: Request) -> list[DemoCase]:
    cfg = get_settings()
    records: dict[str, IntakeRecord] = request.app.state.demo_records
    if not records:
        raise HTTPException(status_code=503, detail="demo records need the data pack in FULL_CODE/data/")
    return [
        DemoCase(id=c.id, title=c.title, shows=c.shows, record=records[c.visit_id], expected=c.expected)
        for c in cfg.demo.cases
        if c.visit_id in records
    ]
