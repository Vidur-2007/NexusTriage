"""Forecasts, remaining capacity and the staffing recommendation (L3 spec F36).

``GET /forecast?date=`` (any date: hourly arrivals and mix from the train-day weekday profiles, with the
pack's actual counts on pack days), ``GET /forecast/evaluation`` (holdout MAPE vs "same weekday last
week"), ``GET /forecast/capacity`` (live queue: when it clears at this rate; simulated casualty beds) and
``GET /forecast/staffing`` (cheapest roster per weekday, simulated with the digital twin).
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from nexus.api import deps
from nexus.config import Settings, get_settings
from nexus.db.models import QueueItemRow
from nexus.features.l3.forecast import (
    Capacity,
    DayForecast,
    Evaluation,
    Recommendation,
    capacity,
    evaluation,
    forecast_day,
    recommend,
)

router = APIRouter(tags=["forecast"])
_503: dict[int | str, dict[str, Any]] = {503: {"description": "data pack missing"}}
Weekday = Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def _cfg() -> Settings:
    cfg = get_settings()
    if not cfg.data_path("arrival_log").is_file():
        raise HTTPException(status_code=503, detail="forecasts need the data pack in FULL_CODE/data/")
    return cfg


@router.get(
    "/forecast",
    response_model=DayForecast,
    summary="Hourly arrival forecast and mix for one date",
    responses=_503,
)
async def forecast(
    request: Request,
    date: Annotated[dt.date | None, Query(description="default: today on the queue clock")] = None,
) -> DayForecast:
    cfg = _cfg()
    day = (date or deps.now(request).date()).isoformat()
    return await run_in_threadpool(forecast_day, cfg, day)


@router.get(
    "/forecast/evaluation",
    response_model=Evaluation,
    summary="Holdout-week MAPE: weekday profile vs same weekday last week",
    responses=_503,
)
async def forecast_evaluation() -> Evaluation:
    return await run_in_threadpool(evaluation, _cfg())


def _queue_counts(request: Request) -> tuple[int, int]:
    with deps.database(request).sessions() as s:
        rows = list(s.scalars(select(QueueItemRow).where(QueueItemRow.status.in_(["waiting", "called"]))))
    now = deps.now(request)
    waiting = sum(1 for r in rows if r.status == "waiting" and r.arrival_ts <= now)
    casualty = sum(1 for r in rows if r.status == "called" and r.level in {"1", "2"})
    return waiting, casualty


@router.get(
    "/forecast/capacity",
    response_model=Capacity,
    summary="Remaining capacity today: when the queue clears at this rate",
    responses=_503,
)
async def forecast_capacity(request: Request) -> Capacity:
    cfg = _cfg()
    waiting, casualty = await run_in_threadpool(_queue_counts, request)
    return await run_in_threadpool(capacity, cfg, deps.now(request), waiting, casualty)


@router.get(
    "/forecast/staffing",
    response_model=list[Recommendation],
    summary="Cheapest roster meeting the wait targets for each weekday (simulated with the digital twin)",
    responses=_503,
)
async def forecast_staffing(
    weekday: Annotated[Weekday | None, Query(description="one weekday; default all six")] = None,
) -> list[Recommendation]:
    cfg = _cfg()
    days: list[str] = [weekday] if weekday else ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]
    return [await run_in_threadpool(recommend, cfg, d) for d in days]
