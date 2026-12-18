"""Predicted wait (F4) and re-check reminders (F5). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

- ``GET /api/waits``: every waiting patient's expected wait (p10/p50/p90 minutes from the queue clock),
  the average, and the backtest's accuracy (``reports/wait_backtest.json``, a simulated day).
- ``GET /api/waits/{visit_id}``: one patient's estimate.
- ``GET /api/reassess``: patients due for a vitals re-check (primer Section 2 targets, team-chosen repeats).
- ``GET /api/reassess/compliance?date=``: share of due re-checks done in time (L3's safety board reads it).
- Slip section (order 40): "Expected wait about 12 min (8-17), estimate".

Re-checks and actions are stored on the wall clock; during a replay the queue clock runs ``speed`` times
faster, so stored times are mapped onto the queue clock before they are compared with waits.
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Callable
from functools import lru_cache
from html import escape
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nexus.api import deps, events, slip_extras
from nexus.config import BACKEND_DIR, get_settings
from nexus.contracts import IntakeRecord, TriageResult
from nexus.db.models import QueueItemRow
from nexus.db.queue import Actor, QueueItem, list_queue
from nexus.features.l2.delays import DelayReason, delay_reasons
from nexus.features.l2.reassess import Compliance, DueRecheck, compliance, due_rechecks
from nexus.features.l2.wait_checks import LiveAccuracy, close_on_call, live_accuracy, record_estimate
from nexus.features.l2.wait_model import ModelStatus, model_status
from nexus.features.l2.waits import ASSUMES, WaitEstimate, predict_waits, wait_config

router = APIRouter(tags=["waits"])
BACKTEST_REPORT = BACKEND_DIR / "reports" / "wait_backtest.json"


class BacktestSummary(BaseModel):
    """Accuracy of the wait estimate on replayed holdout days (``tools/wait_backtest.py``)."""

    label: str = Field(description='always "simulated day": the starts come from the queue simulator')
    dates: list[str]
    mae_by_level: dict[str, float] = Field(description="mean |p50 - simulated wait| in minutes, per level")
    coverage_by_level: dict[str, float] = Field(description="share of simulated waits inside p10-p90")


class WaitsResponse(BaseModel):
    queue_time: dt.datetime
    enabled: bool
    average_p50_min: float | None = Field(description="mean expected wait of everyone waiting now")
    estimates: list[WaitEstimate] = Field(description="in queue order")
    assumes: str
    backtest: BacktestSummary | None = Field(description="null until tools/wait_backtest.py has run")
    model: ModelStatus = Field(description="F34: v1 (Monte Carlo) or v2 (LightGBM quantiles), and why")


class ReassessResponse(BaseModel):
    queue_time: dt.datetime
    due: list[DueRecheck] = Field(description="most overdue first")
    unattended: int


def queue_time_map(request: Request) -> Callable[[dt.datetime], dt.datetime] | None:
    """Maps a wall-clock timestamp onto the queue clock while a replay drives it; None otherwise."""
    clock = deps.clock(request)
    if not clock.replaying:
        return None
    replayer = getattr(request.app.state, "replayer", None)
    speed = float(getattr(getattr(replayer, "state", None), "speed", None) or 1.0)
    wall, queue_now = dt.datetime.now(), clock.now()
    return lambda ts: queue_now - (wall - ts) * speed


@lru_cache(maxsize=2)
def _read_backtest(path: str, _mtime: int) -> BacktestSummary | None:
    raw: dict[str, Any] = json.loads(Path(path).read_text(encoding="utf-8"))
    overall: dict[str, dict[str, float]] = raw.get("overall") or {}
    return BacktestSummary(
        label=str(raw.get("label", "simulated day")),
        dates=[str(d) for d in raw.get("dates", [])],
        mae_by_level={k: float(v["mae_min"]) for k, v in overall.items()},
        coverage_by_level={k: float(v["coverage_p10_p90"]) for k, v in overall.items()},
    )


def backtest_summary(path: Path = BACKTEST_REPORT) -> BacktestSummary | None:
    """The backtest report, or None when it has not been generated."""
    if not path.is_file():
        return None
    return _read_backtest(str(path), path.stat().st_mtime_ns)


def _waits(request: Request) -> tuple[dt.datetime, list[QueueItem], dict[str, WaitEstimate]]:
    cfg, now = get_settings(), deps.now(request)
    items = list_queue(deps.database(request), cfg.policy, now)
    return now, items, predict_waits(items, now, cfg)


@router.get("/waits", response_model=WaitsResponse, summary="Expected wait of every waiting patient (F4)")
async def waits(request: Request) -> WaitsResponse:
    now, items, est = await run_in_threadpool(_waits, request)
    ordered = [est[i.visit_id] for i in items if i.visit_id in est]
    p50 = [e.minutes_p50 for e in ordered]
    return WaitsResponse(
        queue_time=now,
        enabled=wait_config(get_settings()).enabled,
        average_p50_min=round(sum(p50) / len(p50), 1) if p50 else None,
        estimates=ordered,
        assumes=ASSUMES,
        backtest=backtest_summary(),
        model=model_status(get_settings()),
    )


@router.get(
    "/waits/accuracy",
    response_model=LiveAccuracy,
    summary="Live accuracy: estimate at triage vs the real wait to the call, per level (F34)",
)
async def accuracy(request: Request) -> LiveAccuracy:
    return await run_in_threadpool(live_accuracy, deps.database(request))


@router.get(
    "/waits/{visit_id}/reasons",
    response_model=list[DelayReason],
    summary="Why the wait is what it is: emergencies ahead, busier than usual, room on break (F34)",
)
async def reasons(visit_id: str, request: Request) -> list[DelayReason]:
    cfg, now, db = get_settings(), deps.now(request), deps.database(request)
    items = await run_in_threadpool(list_queue, db, cfg.policy, now)
    return await run_in_threadpool(delay_reasons, visit_id, items, now, cfg, db)


@router.get(
    "/waits/{visit_id}",
    response_model=WaitEstimate,
    summary="Expected wait of one waiting patient (F4)",
    responses={404: {"description": "not waiting (unknown, called or seen)"}},
)
async def wait_one(visit_id: str, request: Request) -> WaitEstimate:
    _, _, est = await run_in_threadpool(_waits, request)
    if visit_id not in est:
        raise HTTPException(status_code=404, detail=f"{visit_id} is not waiting")
    return est[visit_id]


@router.get("/reassess", response_model=ReassessResponse, summary="Patients due for a vitals re-check (F5)")
async def reassess(request: Request) -> ReassessResponse:
    cfg, now, db = get_settings(), deps.now(request), deps.database(request)
    items = await run_in_threadpool(list_queue, db, cfg.policy, now)
    due = await run_in_threadpool(due_rechecks, db, items, now, cfg, queue_time_map(request))
    return ReassessResponse(queue_time=now, due=due, unattended=sum(d.unattended for d in due))


@router.get(
    "/reassess/compliance",
    response_model=Compliance,
    summary="Share of due re-checks done within the repeat interval, for one OPD day (F5)",
)
async def reassess_compliance(
    request: Request,
    date: Annotated[dt.date | None, Query(description="default: the queue clock's day")] = None,
) -> Compliance:
    cfg, now, db = get_settings(), deps.now(request), deps.database(request)
    day = date or now.date()
    return await run_in_threadpool(compliance, db, day, now, cfg, queue_time_map(request))


def _slip_wait(result: TriageResult, item: QueueItem | None, request: Request) -> str:
    """Slip section: the expected wait of a waiting patient (nothing once called or seen)."""
    if item is None:
        return ""
    _, _, est = _waits(request)
    e = est.get(item.visit_id)
    if e is None:
        return ""
    return (
        f"<h2>Expected wait</h2><p>About {escape(f'{e.minutes_p50:.0f}')} min "
        f"({escape(f'{e.minutes_p10:.0f}')}&ndash;{escape(f'{e.minutes_p90:.0f}')}), estimate &middot; "
        f'position {escape(str(e.position))}</p><p class="muted">{escape(e.assumes)}</p>'
    )


slip_extras.register(40, _slip_wait)


def _estimate_at_triage(app: FastAPI, visit_id: str, level: str, reset: bool) -> None:
    cfg, db = get_settings(), app.state.db
    now = app.state.clock.now()
    est = predict_waits(list_queue(db, cfg.policy, now), now, cfg).get(visit_id)
    if est is not None:
        record_estimate(db, visit_id, level, est, model_status(cfg).version, now, reset=reset)


@events.on_triaged
async def _store_estimate(
    app: FastAPI, record: IntakeRecord, result: TriageResult, row: QueueItemRow, source: str
) -> None:
    """F34: keep the estimate given at triage (a re-check keeps the first; a replay re-run resets it)."""
    if source == "batch":
        return
    await run_in_threadpool(_estimate_at_triage, app, record.visit_id, str(row.level), source == "replay")


@events.on_action
async def _score_on_call(app: FastAPI, row: QueueItemRow, action: str, actor: Actor) -> None:
    """F34: a call closes the visit's estimate with the real wait (queue clock)."""
    if action == "call":
        await run_in_threadpool(close_on_call, app.state.db, row.visit_id, app.state.clock.now())
