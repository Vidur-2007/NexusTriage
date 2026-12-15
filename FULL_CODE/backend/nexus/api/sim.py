"""``GET /api/simulation?date=``: FCFS vs Nexus queue waits for one OPD day (Part C's ``sim.simulate``).

Levels come from our pipeline over that day's intake forms. The policy is passed to the simulator as
``cfg.sim["policy"]`` ("fcfs" / "nexus") because the contract has no policy argument. Results are
cached per (date, config hash, data dir); without the data pack the endpoint returns 503.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated

import pandas as pd
from fastapi import APIRouter, HTTPException, Query

from nexus import sim
from nexus.api.schemas import SimulationResponse
from nexus.config import Settings, get_settings
from nexus.pipeline import read_intake_csv, triage_frame

router = APIRouter(tags=["simulation"])
_cache: dict[tuple[str, str, str], SimulationResponse] = {}
DEFAULT_DATE = dt.date(2026, 8, 25)  # a holdout weekday


def _levels(cfg: Settings, visit_ids: set[str]) -> dict[str, str]:
    levels: dict[str, str] = {}
    for key in ("intake_train", "intake_test"):
        path = cfg.data_path(key)
        if not path.is_file():
            continue
        df = read_intake_csv(path)
        df = df[df["visit_id"].isin(visit_ids)]
        levels.update({r.visit_id: str(r.level) for r in triage_frame(df, explain=False)})
    return levels


def _simulate(cfg: Settings, day: str) -> SimulationResponse:
    path = cfg.data_path("arrival_log")
    if not path.is_file():
        raise HTTPException(status_code=503, detail="simulation needs the data pack in FULL_CODE/data/")
    log = pd.read_csv(path, dtype={"visit_id": str, "opd_date": str})
    log = log[log["opd_date"] == day].reset_index(drop=True)
    if log.empty:
        raise HTTPException(status_code=404, detail=f"no arrivals on {day}")
    levels = _levels(cfg, set(log["visit_id"]))
    results = {
        policy: sim.simulate(log, levels, cfg.model_copy(update={"sim": {**cfg.sim, "policy": policy}}))
        for policy in ("fcfs", "nexus")
    }
    return SimulationResponse(date=day, fcfs=results["fcfs"], nexus=results["nexus"])


@router.get(
    "/simulation",
    response_model=SimulationResponse,
    summary="FCFS vs Nexus waits for one OPD day",
    responses={404: {"description": "no arrivals that day"}, 503: {"description": "data pack missing"}},
)
def simulation(date: Annotated[dt.date, Query(examples=["2026-08-25"])] = DEFAULT_DATE) -> SimulationResponse:
    cfg = get_settings()
    key = (date.isoformat(), cfg.config_hash, str(cfg.resolved_data_dir))
    if key not in _cache:
        _cache[key] = _simulate(cfg, date.isoformat())
    return _cache[key]
