"""Model monitoring (F24) and staff-vs-AI disagreement (F15). Owner: L3.

``GET /api/monitor``: the live window vs the holdout reference. ``POST /api/monitor/file``: the same
check for an uploaded CSV (pack columns), triaged but not stored. ``GET /api/monitor/disagreement``.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool

from nexus.api.batch import _read_csv, _split_valid
from nexus.config import get_settings
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.disagreement import DisagreementResponse, disagreement
from nexus.features.l3.monitor import MonitorResponse, frame, live_frame, monitor
from nexus.pipeline import records_from_frame, triage_frame

router = APIRouter(tags=["monitor"])
_503: dict[int | str, dict[str, Any]] = {503: {"description": "no reference: the data pack is missing"}}


def _need_pack() -> None:
    if not get_settings().data_path("arrival_log").is_file():
        raise HTTPException(status_code=503, detail="monitoring needs the data pack (holdout reference)")


@router.get(
    "/monitor",
    response_model=MonitorResponse,
    summary="Input drift (PSI) and abstain rate of the last N triages vs the holdout",
    responses=_503,
)
async def get_monitor(
    request: Request,
    date: Annotated[dt.date | None, Query(description="only triages made on this day")] = None,
) -> MonitorResponse:
    _need_pack()
    cfg = get_settings()
    window = int(feature_cfg(cfg, "monitor").get("window", 200))
    live = await run_in_threadpool(live_frame, request.app, window, date)
    label = f"last {window} triages" + (f" on {date.isoformat()}" if date else "")
    return await run_in_threadpool(monitor, cfg, live, label)


@router.post(
    "/monitor/file",
    response_model=MonitorResponse,
    summary="Check an uploaded CSV (pack columns) against the holdout; triaged, not stored",
    responses={
        **_503,
        413: {"description": "file too large"},
        422: {"description": "unreadable CSV or no valid rows"},
    },
)
async def check_file(file: UploadFile) -> MonitorResponse:
    _need_pack()
    cfg = get_settings()
    limit = int(cfg.policy.batch_max_mb * 1024 * 1024)
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"file is larger than {cfg.policy.batch_max_mb:g} MB")

    def run() -> MonitorResponse:
        valid, _ = _split_valid(_read_csv(data))
        if valid.empty:
            raise HTTPException(status_code=422, detail="no valid rows")
        records = {r.visit_id: r for r in records_from_frame(valid)}
        return monitor(
            cfg, frame(triage_frame(valid, explain=False), records), f"file {file.filename or 'upload.csv'}"
        )

    return await run_in_threadpool(run)


@router.get(
    "/monitor/disagreement",
    response_model=DisagreementResponse,
    summary="Staff vs AI: agreement rate, suggested x final matrix, by role, top reasons (real actions only)",
)
async def get_disagreement(
    request: Request,
    date: Annotated[dt.date | None, Query(description="actions on this day (default: all)")] = None,
) -> DisagreementResponse:
    top = int(feature_cfg(get_settings(), "monitor").get("top_reasons", 8))
    return await run_in_threadpool(disagreement, request.app, date, top)
