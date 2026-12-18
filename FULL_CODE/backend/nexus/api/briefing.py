"""``GET /api/briefing?date=``: the printable daily OPD briefing, also the shift handover record (L3 F21)."""

from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

from nexus.config import get_settings
from nexus.features.l3.briefing import render_briefing

router = APIRouter(tags=["briefing"])


@router.get(
    "/briefing",
    response_class=HTMLResponse,
    summary="Printable A4 daily OPD briefing (HTML); sections without data are left out",
    responses={
        200: {"content": {"text/html": {}}, "description": "self-contained HTML with print CSS"},
        404: {"description": "no arrivals that day"},
        503: {"description": "data pack missing"},
    },
)
async def briefing(
    request: Request, date: Annotated[dt.date, Query(examples=["2026-08-25"])] = dt.date(2026, 8, 25)
) -> HTMLResponse:
    cfg = get_settings()
    if not cfg.data_path("arrival_log").is_file():
        raise HTTPException(status_code=503, detail="the briefing needs the data pack in FULL_CODE/data/")
    try:
        html = await render_briefing(request.app, cfg, date.isoformat())
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return HTMLResponse(html)
