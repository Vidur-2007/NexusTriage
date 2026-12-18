"""F3 emergency board and case timeline API. Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F3).

``GET /api/emergency/cases?date=`` lists the day's Level 1/2 (and nurse-now) visits; ``GET
/api/emergency/{visit_id}/timeline`` gives one visit's journey plus, for a visit of the data pack, its
real FCFS start against its simulated Nexus start. Event handlers record each triage and staff action as
a journey event in queue-clock time (``nexus.features.l1.emergency.record_journey``).
"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nexus.api import deps, events
from nexus.api import sim as sim_api
from nexus.config import get_settings
from nexus.contracts import IntakeRecord, TriageResult
from nexus.db.models import QueueItemRow
from nexus.db.queue import Actor
from nexus.features.l1.deterioration import VisitHistory, history_with_findings
from nexus.features.l1.emergency import (
    ACTION_LABELS,
    BoardCase,
    CaseTimeline,
    FcfsComparison,
    NoComparisonError,
    case_timeline,
    emergency_cases,
    fcfs_comparison,
    record_journey,
)

router = APIRouter(tags=["emergency"])


class EmergencyBoard(BaseModel):
    date: dt.date
    now: dt.datetime = Field(description="queue clock now (the replayed day's time during a replay)")
    levels: list[str]
    cases: list[BoardCase]


class TimelineResponse(CaseTimeline):
    comparison: FcfsComparison | None = Field(
        description="real FCFS start vs simulated Nexus start; null for a live visit (see comparison_note)"
    )
    comparison_note: str


def _cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = get_settings().features.get("emergency", {})
    return cfg


@router.get(
    "/emergency/cases",
    response_model=EmergencyBoard,
    summary="Emergency board: the day's Level 1/2 and nurse-now visits with waits and alert state",
)
def cases(
    request: Request, date: Annotated[dt.date | None, Query(examples=["2026-08-25"])] = None
) -> EmergencyBoard:
    now = deps.now(request)
    day = date or now.date()
    cfg = _cfg()
    levels = [str(x) for x in cfg.get("levels", ["1", "2"])] + (
        ["ABSTAIN"] if cfg.get("show_abstain") else []
    )
    return EmergencyBoard(
        date=day, now=now, levels=levels, cases=emergency_cases(deps.database(request), day, now, cfg)
    )


@router.get(
    "/emergency/{visit_id}/timeline",
    response_model=TimelineResponse,
    summary="One visit's journey and minutes saved vs first-come-first-served (Nexus start simulated)",
    responses={404: {"description": "visit neither queued here nor in the data pack"}},
)
def timeline(visit_id: str, request: Request) -> TimelineResponse:
    settings = get_settings()
    tl = case_timeline(deps.database(request), visit_id, settings.features.get("alerts", {}))
    comparison: FcfsComparison | None = None
    try:
        arrival = tl.arrival_ts if tl is not None else None
        comparison = fcfs_comparison(visit_id, settings, sim_api.simulation, arrival)
        note = comparison.source
    except NoComparisonError as exc:
        note = str(exc)
    if tl is None:
        if comparison is None:
            raise HTTPException(status_code=404, detail=f"{visit_id} was never queued here: {note}")
        tl = CaseTimeline(
            visit_id=visit_id, arrival_ts=comparison.arrival_ts, level="", triaged_level="", department="",
            status="", events=[],
        )  # fmt: skip
    return TimelineResponse(**tl.model_dump(), comparison=comparison, comparison_note=note)


# --- journey events from the scaffold's event bus --------------------------------------------------------


def _when(app: FastAPI, row: QueueItemRow) -> dt.datetime:
    """Queue-clock time, unless the visit lives on another day than the clock (a live patient typed in
    while a replay runs gets a wall-clock arrival): then wall time, so its journey stays in one time base."""
    now: dt.datetime = app.state.clock.now()
    return now if row.arrival_ts.date() == now.date() else dt.datetime.now()


@events.on_triaged
async def _on_triaged(
    app: FastAPI, record: IntakeRecord, result: TriageResult, row: QueueItemRow, source: str
) -> None:
    if not _cfg().get("enabled", True):
        return
    dept = f" · {result.department}" if result.department else ""
    flags = f" ({', '.join(result.red_flags)})" if result.red_flags else ""
    kept = f"; kept Level {row.level}" if row.level != str(result.level) else ""
    await run_in_threadpool(
        record_journey, app.state.db, row.visit_id, "triaged", _when(app, row),
        label=f"Triaged: Level {result.level}{dept}{flags}{kept}", actor=source,
        arrival_ts=row.arrival_ts.isoformat(), level=str(result.level), source=source,
    )  # fmt: skip


@events.on_action
async def _on_action(app: FastAPI, row: QueueItemRow, action: str, actor: Actor) -> None:
    if action not in ACTION_LABELS or not _cfg().get("enabled", True):
        return
    kind = "called" if action == "call" else action
    label = ACTION_LABELS[action].format(role=actor.role, before=row.triaged_level, after=row.level)
    if action == "escalate":
        label = f"Escalated by {actor.role} to Level {row.level}"
    elif action == "override":
        label = f"Level changed by {actor.role} to {row.level}"
    await run_in_threadpool(
        record_journey, app.state.db, row.visit_id, kind, _when(app, row), label=label, actor=actor.role,
        level=row.level,
    )  # fmt: skip


@router.get(
    "/visits/{visit_id}/history",
    response_model=VisitHistory,
    summary="Every triage of a visit (time, source, level, vitals) and what got worse since the first (F28)",
    responses={404: {"description": "visit never triaged"}},
)
def visit_history(visit_id: str, request: Request) -> VisitHistory:
    out = history_with_findings(deps.database(request), visit_id, _cfg())
    if not out.entries:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no triage history")
    return out
