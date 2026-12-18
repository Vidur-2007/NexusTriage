"""``GET /api/dataquality``: data quality of the pack as the real cleaner sees it (L3 spec F37)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool

from nexus.config import get_settings
from nexus.features.l3.dataquality import DataQuality, data_quality

router = APIRouter(tags=["dataquality"])


@router.get(
    "/dataquality",
    response_model=DataQuality,
    summary="Missing, implausible and fixed vitals, BP 0, junk complaints, languages, by day, with real raw → used examples",
    responses={503: {"description": "data pack missing"}},
)
async def dataquality() -> DataQuality:
    cfg = get_settings()
    if not cfg.data_path("arrival_log").is_file():
        raise HTTPException(status_code=503, detail="data quality needs the data pack in FULL_CODE/data/")
    return await run_in_threadpool(data_quality, cfg)
