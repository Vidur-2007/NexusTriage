"""``GET /api/simulation?date=&doctors=``: FCFS vs Nexus queue waits for one OPD day (Part C's
``sim.simulate``), and ``GET /api/simulation/staffing?date=``: the same day under 1-5 doctors (L3 F7).

Levels come from our pipeline over that day's intake forms. The policy and the doctor count are passed
to the simulator through ``cfg.sim`` ("policy": "fcfs" / "nexus", "doctors": 1-5) because the contract
has no such arguments. The brief staffs 2 doctors; any other count is a simulated what-if. Results are
cached per (date, doctors, config hash, data dir); without the data pack the endpoints return 503.
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any, Literal

import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from nexus import sim
from nexus.api.schemas import SimulationResponse
from nexus.config import Settings, get_settings
from nexus.pipeline import read_intake_csv, triage_frame
from nexus.sim.staffing import BRIEF_DOCTORS, staffing_table

router = APIRouter(tags=["simulation"])
_cache: dict[tuple[str, int, bool, str, str], SimulationResponse] = {}
_day_cache: dict[tuple[str, str, str], tuple[pd.DataFrame, dict[str, str]]] = {}
_staffing_cache: dict[tuple[str, str, str], StaffingResponse] = {}
DEFAULT_DATE = dt.date(2026, 8, 25)  # a holdout weekday
_404_503: dict[int | str, dict[str, Any]] = {
    404: {"description": "no arrivals that day"},
    503: {"description": "data pack missing"},
}


class StaffingRow(BaseModel):
    doctors: int
    policy: Literal["fcfs", "nexus"]
    emergency_median: float = Field(description="median wait of Level 1-2 patients, minutes")
    emergency_p90: float = Field(description="90th percentile wait of Level 1-2 patients, minutes")
    all_p90: float = Field(description="90th percentile wait of all patients, minutes")
    level5_median: float | None = Field(description="median wait of Level 5 patients, minutes; null if none")
    utilisation: float = Field(description="busy / available doctor minutes, opd_start to the last consult")
    simulated: bool = Field(description="true for any staffing other than the brief's 2 doctors")


class StaffingResponse(BaseModel):
    date: str
    brief_doctors: int = BRIEF_DOCTORS
    rows: list[StaffingRow] = Field(description="Nexus policy, 1-5 doctors")
    reference: StaffingRow = Field(description="FCFS at the brief's 2 doctors")
    source: str = (
        "Arrivals and consult minutes: pack arrival_log. Levels: our pipeline. "
        "Order and start times: simulation; staffing other than 2 doctors is a what-if."
    )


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


def _day(cfg: Settings, day: str) -> tuple[pd.DataFrame, dict[str, str]]:
    """That day's arrivals and our pipeline's levels (triaged once per day and config)."""
    key = (day, cfg.config_hash, str(cfg.resolved_data_dir))
    if key not in _day_cache:
        path = cfg.data_path("arrival_log")
        if not path.is_file():
            raise HTTPException(status_code=503, detail="simulation needs the data pack in FULL_CODE/data/")
        log = pd.read_csv(path, dtype={"visit_id": str, "opd_date": str})
        log = log[log["opd_date"] == day].reset_index(drop=True)
        if log.empty:
            raise HTTPException(status_code=404, detail=f"no arrivals on {day}")
        _day_cache[key] = (log, _levels(cfg, set(log["visit_id"])))
    return _day_cache[key]


def _simulate(cfg: Settings, day: str, doctors: int, include_end: bool = False) -> SimulationResponse:
    log, levels = _day(cfg, day)
    timeline = {**(cfg.sim.get("timeline") or {}), "include_end": include_end}
    results = {
        policy: sim.simulate(
            log,
            levels,
            cfg.model_copy(
                update={"sim": {**cfg.sim, "policy": policy, "doctors": doctors, "timeline": timeline}}
            ),
        )
        for policy in ("fcfs", "nexus")
    }
    return SimulationResponse(date=day, fcfs=results["fcfs"], nexus=results["nexus"])


@router.get(
    "/simulation",
    response_model=SimulationResponse,
    summary="FCFS vs Nexus waits for one OPD day",
    responses=_404_503,
)
def simulation(
    date: Annotated[dt.date, Query(examples=["2026-08-25"])] = DEFAULT_DATE,
    doctors: Annotated[
        int, Query(ge=1, le=5, description="2 is the brief; other counts are a simulated what-if")
    ] = BRIEF_DOCTORS,
    include_end: Annotated[
        bool, Query(description="add end_min (consult end, minutes from opd_start) to each timeline row")
    ] = False,
) -> SimulationResponse:
    cfg = get_settings()
    key = (date.isoformat(), doctors, include_end, cfg.config_hash, str(cfg.resolved_data_dir))
    if key not in _cache:
        _cache[key] = _simulate(cfg, date.isoformat(), doctors, include_end)
    return _cache[key]


@router.get(
    "/simulation/staffing",
    response_model=StaffingResponse,
    summary="Staffing what-if: Nexus waits for 1-5 doctors (simulated), FCFS at 2 as reference",
    responses=_404_503,
)
def staffing(date: Annotated[dt.date, Query(examples=["2026-08-25"])] = DEFAULT_DATE) -> StaffingResponse:
    cfg = get_settings()
    key = (date.isoformat(), cfg.config_hash, str(cfg.resolved_data_dir))
    if key not in _staffing_cache:
        log, levels = _day(cfg, date.isoformat())
        table = staffing_table(log, levels, cfg)
        _staffing_cache[key] = StaffingResponse(
            date=date.isoformat(),
            rows=[StaffingRow(**r) for r in table["rows"]],
            reference=StaffingRow(**table["reference"]),
        )
    return _staffing_cache[key]
