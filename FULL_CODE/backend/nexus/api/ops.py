"""``/api/ops``: OPD operations dashboard (L3 spec F8). Logic in ``nexus.features.l3.ops``.

``GET /api/ops/day?date=`` and ``GET /api/ops/overview`` (pack days), ``GET /api/ops/live`` (F9: department
load over the live queue, capacities team-chosen and marked simulated). Every section carries ``source``: ``pack``
(arrival_log, intake forms), ``pipeline`` (our triage of the forms) or ``simulation`` (queue waits from
``/api/simulation`` at the brief's 2 doctors). Without the data pack both endpoints return 503.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request

from nexus.api import sim as sim_api
from nexus.config import get_settings
from nexus.features.l3.ops import OpsDay, OpsOverview, PolicyPair, WaitCompare, ops_day, ops_overview
from nexus.features.l3.overload import LiveLoad, live_load
from nexus.sim.staffing import BRIEF_DOCTORS

router = APIRouter(tags=["ops"])
_RESPONSES: dict[int | str, dict[str, Any]] = {
    404: {"description": "no arrivals that day"},
    503: {"description": "data pack missing"},
}


def _require_pack() -> None:
    if not get_settings().data_path("arrival_log").is_file():
        raise HTTPException(
            status_code=503, detail="the ops dashboard needs the data pack in FULL_CODE/data/"
        )


@router.get(
    "/ops/day",
    response_model=OpsDay,
    summary="One OPD day: arrivals, levels, departments, flags",
    responses=_RESPONSES,
)
def day(date: Annotated[dt.date, Query(examples=["2026-08-25"])] = sim_api.DEFAULT_DATE) -> OpsDay:
    _require_pack()
    try:
        out = ops_day(get_settings(), date.isoformat())
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    waits = sim_api.simulation(date=date, doctors=BRIEF_DOCTORS)
    out.fcfs_vs_nexus = WaitCompare(
        doctors=BRIEF_DOCTORS,
        emergency_median=PolicyPair(
            fcfs=waits.fcfs.emergency_wait_median_min, nexus=waits.nexus.emergency_wait_median_min
        ),
        all_p90=PolicyPair(fcfs=waits.fcfs.all_wait_p90_min, nexus=waits.nexus.all_wait_p90_min),
    )
    return out


@router.get(
    "/ops/overview",
    response_model=OpsOverview,
    summary="All pack days: totals, weekday averages, weekday x hour heatmap",
    responses={503: _RESPONSES[503]},
)
def overview() -> OpsOverview:
    _require_pack()
    return ops_overview(get_settings())


@router.get(
    "/ops/live",
    response_model=LiveLoad,
    summary="Live department load and overload status (capacities simulated)",
)
def live(request: Request) -> LiveLoad:
    return live_load(request.app)
