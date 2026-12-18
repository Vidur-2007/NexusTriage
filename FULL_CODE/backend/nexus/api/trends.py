"""``GET /api/trends?from=&to=``: fever, dengue and monsoon-complaint trends with a spike alert (L3 F20)."""

from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from nexus.config import get_settings
from nexus.features.l3.trends import TrendsResponse, trends

router = APIRouter(tags=["trends"])


@router.get(
    "/trends",
    response_model=TrendsResponse,
    summary="Daily counts and rates per 100 arrivals for fever, dengue warning, diarrhoea/vomiting, bites and heat, with spike days",
    responses={404: {"description": "no pack days in that range"}, 503: {"description": "data pack missing"}},
)
async def get_trends(
    start: Annotated[dt.date | None, Query(alias="from", examples=["2026-08-03"])] = None,
    end: Annotated[dt.date | None, Query(alias="to", examples=["2026-09-09"])] = None,
    simulate_outbreak: Annotated[
        bool, Query(description="add the configured synthetic counts (labelled simulated) to show the alert")
    ] = False,
) -> TrendsResponse:
    cfg = get_settings()
    if not cfg.data_path("arrival_log").is_file():
        raise HTTPException(status_code=503, detail="trends need the data pack in FULL_CODE/data/")
    try:
        return await run_in_threadpool(
            trends,
            cfg,
            start.isoformat() if start else None,
            end.isoformat() if end else None,
            simulate_outbreak,
        )
    except LookupError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
