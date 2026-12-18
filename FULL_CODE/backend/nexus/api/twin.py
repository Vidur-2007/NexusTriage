"""Digital-twin scenario lab (L3 spec F35): run a what-if OPD day, save and compare scenarios, optimise the roster.

Every number here is simulated: arrivals and consult minutes come from the pack's ``arrival_log`` for
the chosen day, levels from our pipeline, everything else from the scenario. The default scenario
reproduces ``GET /api/simulation`` exactly. Saved scenarios are ``feature_records(kind="scenario")``;
saving and deleting are audited (``twin_save``, ``twin_delete``).
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Path, Request
from pydantic import BaseModel, Field

from nexus.api import deps
from nexus.api.sim import _day
from nexus.audit import append_entry
from nexus.config import get_settings
from nexus.db.records import add_record, get_record, list_records, update_record
from nexus.features.l3.config import feature_cfg
from nexus.sim.twin import Candidate, Scenario, TwinResult, optimise, run_scenario

router = APIRouter(tags=["twin"])
KIND = "scenario"
_RESPONSES: dict[int | str, dict[str, Any]] = {
    404: {"description": "no arrivals that day"},
    422: {"description": "invalid scenario (e.g. no doctor on duty at the end of the day)"},
    503: {"description": "data pack missing"},
}


class TwinConfig(BaseModel):
    default_date: str
    opd_start: str
    opd_close: str
    nurse_minutes: float
    emergency_p90_max: float
    all_p90_max: float
    brief_doctors: int = 2


class Summary(BaseModel):
    n_patients: int
    emergency_median: float
    emergency_p90: float
    all_p90: float
    level5_median: float | None
    doctor_hours: float
    last_consult_end: str
    bottleneck: str
    synthetic_patients: int
    surge_wait_median: float | None


class SavedScenario(BaseModel):
    id: int
    created_at: datetime
    scenario: Scenario
    summary: Summary
    simulated: bool = True


class SaveRequest(BaseModel):
    scenario: Scenario
    role: Literal["nurse", "doctor", "admin"] = "nurse"


class DeleteRequest(BaseModel):
    role: Literal["nurse", "doctor", "admin"] = "nurse"


class OptimiseRequest(BaseModel):
    scenario: Scenario = Field(default_factory=Scenario)
    all_p90_max: float | None = Field(None, ge=5, le=600, description="all-patient p90 limit, minutes")


class OptimiseResponse(BaseModel):
    emergency_p90_max: float
    all_p90_max: float
    best: Candidate | None = Field(description="fewest doctor-hours meeting both targets; null if none does")
    brief: Candidate = Field(description="the brief's 2 doctors all day, for comparison")
    candidates: list[Candidate]
    simulated: bool = True


def _tcfg() -> dict[str, Any]:
    return feature_cfg(get_settings(), "twin")


def _run(s: Scenario) -> TwinResult:
    cfg = get_settings()
    log, levels = _day(cfg, s.date)
    try:
        twin, _ = run_scenario(log, levels, s, cfg, _tcfg())
    except ValueError as e:
        raise HTTPException(status_code=422, detail=str(e)) from e
    return twin


def _summary(t: TwinResult) -> Summary:
    r = t.result
    return Summary(
        n_patients=r.n_patients, emergency_median=r.emergency_wait_median_min, emergency_p90=r.emergency_wait_p90_min,
        all_p90=r.all_wait_p90_min, level5_median=t.level5_median, doctor_hours=t.doctor_hours,
        last_consult_end=t.last_consult_end, bottleneck=t.stages.bottleneck, synthetic_patients=t.synthetic_patients,
        surge_wait_median=t.surge_wait_median,
    )  # fmt: skip


def _audit(request: Request, role: str, action: str, reason: str) -> None:
    db = deps.database(request)
    actor = deps.actor(request, role)
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action=action, actor_role=actor.role, config_hash=actor.config_hash,
            manifest_version=actor.manifest_version, reason=reason,
        )  # fmt: skip


@router.get(
    "/twin/config", response_model=TwinConfig, summary="Twin defaults and targets (config/features/twin.yaml)"
)
def twin_config() -> TwinConfig:
    cfg, t = get_settings(), _tcfg()
    o = t.get("optimise") or {}
    return TwinConfig(
        default_date=str(t.get("default_date", "2026-08-25")), opd_start=str(cfg.sim.get("opd_start", "08:00")),
        opd_close=str(t.get("opd_close", "14:00")), nurse_minutes=float(t.get("nurse_minutes", 0.5)),
        emergency_p90_max=float(o.get("emergency_p90_max", 15)), all_p90_max=float(o.get("all_p90_max", 60)),
    )  # fmt: skip


@router.post(
    "/twin/run",
    response_model=TwinResult,
    summary="Run one scenario over a pack day (simulated)",
    responses=_RESPONSES,
)
def twin_run(scenario: Scenario) -> TwinResult:
    return _run(scenario)


@router.get("/twin/scenarios", response_model=list[SavedScenario], summary="Saved scenarios, newest first")
def twin_scenarios(request: Request) -> list[SavedScenario]:
    rows = [r for r in list_records(deps.database(request), KIND) if r.status != "deleted"]
    keep = int(_tcfg().get("max_saved", 50))
    return [
        SavedScenario(
            id=r.id,
            created_at=r.created_at,
            scenario=Scenario(**r.payload["scenario"]),
            summary=Summary(**r.payload["summary"]),
        )
        for r in reversed(rows[-keep:])
    ]


@router.post(
    "/twin/scenarios",
    response_model=SavedScenario,
    summary="Run and save a scenario (audited twin_save)",
    responses=_RESPONSES,
)
def twin_save(req: SaveRequest, request: Request) -> SavedScenario:
    twin = _run(req.scenario)
    summary = _summary(twin)
    rec = add_record(
        deps.database(request),
        KIND,
        {"scenario": req.scenario.model_dump(), "summary": summary.model_dump()},
        status="saved",
    )
    _audit(
        request,
        req.role,
        "twin_save",
        f"scenario {rec.id} '{req.scenario.name}' {req.scenario.date} (simulated)",
    )
    return SavedScenario(id=rec.id, created_at=rec.created_at, scenario=req.scenario, summary=summary)


@router.post(
    "/twin/scenarios/{scenario_id}/delete",
    response_model=SavedScenario,
    summary="Remove a saved scenario from the list (audited twin_delete; the record is kept)",
    responses={404: {"description": "no such scenario"}},
)
def twin_delete(
    scenario_id: Annotated[int, Path(ge=1)], req: DeleteRequest, request: Request
) -> SavedScenario:
    db = deps.database(request)
    rec = get_record(db, scenario_id)
    if rec is None or rec.kind != KIND or rec.status == "deleted":
        raise HTTPException(status_code=404, detail="no such scenario")
    update_record(db, scenario_id, status="deleted")
    _audit(request, req.role, "twin_delete", f"scenario {scenario_id}")
    return SavedScenario(
        id=rec.id,
        created_at=rec.created_at,
        scenario=Scenario(**rec.payload["scenario"]),
        summary=Summary(**rec.payload["summary"]),
    )


@router.post(
    "/twin/optimise",
    response_model=OptimiseResponse,
    summary="Fewest doctor-hours keeping emergency p90 <= target and all-patient p90 <= limit (grid search, simulated)",
    responses=_RESPONSES,
)
def twin_optimise(req: OptimiseRequest) -> OptimiseResponse:
    cfg, t = get_settings(), _tcfg()
    o = t.get("optimise") or {}
    limit = float(req.all_p90_max if req.all_p90_max is not None else o.get("all_p90_max", 60))
    log, levels = _day(cfg, req.scenario.date)
    base = req.scenario.model_copy(update={"roster": []})
    candidates, best = optimise(log, levels, base, cfg, t, limit)
    brief = next(c for c in candidates if c.doctors == 2 and not c.roster)
    return OptimiseResponse(
        emergency_p90_max=float(o.get("emergency_p90_max", 15)),
        all_p90_max=limit,
        best=best,
        brief=brief,
        candidates=candidates,
    )
