"""F1 emergency alerts API and event handlers. Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F1).

``GET /api/alerts``, ``POST /api/alerts/{id}/ack``, ``GET /api/alerts/stats``. Handlers registered on the
scaffold's event bus: a Level 1/2/ABSTAIN triage raises an alert; an escalate/override to Level 1/2 raises
one; ``seen`` closes it. A background task (started on API startup) escalates overdue alerts, runs the
simulated responder during replays, and closes the alerts of visits that leave the queue (seen, or the
queue cleared before a replay). Feed events: ``alerts.raised``, ``alerts.acked``, ``alerts.escalated``,
``alerts.closed``. Every time is the queue clock.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nexus.api import deps, events
from nexus.config import get_settings
from nexus.contracts import IntakeRecord, TriageResult
from nexus.db.models import QueueItemRow
from nexus.db.queue import Actor
from nexus.features.l1.alerts import (
    Alert,
    AlertError,
    AlertStats,
    ack_alert,
    alert_stats,
    auto_ack_due,
    close_alerts,
    escalate_due,
    list_alerts,
    raise_alert,
    time_for,
)

log = logging.getLogger(__name__)
router = APIRouter(tags=["alerts"])


class AlertView(Alert):
    remaining_s: float | None = Field(description="queue-clock seconds until escalation (open alerts only)")


class AlertList(BaseModel):
    now: datetime = Field(description="queue clock now (the replayed day's time during a replay)")
    alerts: list[AlertView]


class AckRequest(BaseModel):
    role: Literal["nurse", "doctor"] = "nurse"


def _cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = get_settings().features.get("alerts", {})
    return cfg


def _enabled() -> bool:
    return bool(_cfg().get("enabled", False))


def _view(alert: Alert, now: datetime) -> AlertView:
    at = time_for(alert.raised_at, now, datetime.now())
    remaining = (alert.deadline - at).total_seconds() if alert.status == "open" else None
    return AlertView(**alert.model_dump(), remaining_s=None if remaining is None else max(remaining, 0.0))


def _publish(app: FastAPI, verb: str, alerts: list[Alert]) -> None:
    for alert in alerts:
        app.state.hub.publish({"type": f"alerts.{verb}", "alert": alert.model_dump(mode="json")})


def _when(app: FastAPI, row: QueueItemRow) -> datetime:
    """Queue-clock time, or wall time for a visit that did not arrive on the clock's day (a live patient
    typed in while a replay runs), so its alert counts down in real seconds and staff acknowledge it."""
    now: datetime = app.state.clock.now()
    return now if row.arrival_ts.date() == now.date() else datetime.now()


def _raise(app: FastAPI, row: QueueItemRow) -> None:
    new, closed = raise_alert(app.state.db, row.visit_id, row.level, _when(app, row), _cfg())
    _publish(app, "closed", closed)
    if new is not None:
        _publish(app, "raised", [new])


@router.get(
    "/alerts",
    response_model=AlertList,
    summary="Emergency alerts, newest first (open = open or escalated)",
)
def get_alerts(
    request: Request, status: Literal["open", "all"] = "open", visit_id: str | None = None
) -> AlertList:
    now = deps.now(request)
    alerts = list_alerts(deps.database(request), _cfg(), status, visit_id)
    return AlertList(now=now, alerts=[_view(a, now) for a in alerts])


@router.post(
    "/alerts/{alert_id}/ack",
    response_model=Alert,
    summary="Acknowledge an alert (audited as alert_ack)",
    responses={404: {"description": "no such alert"}, 409: {"description": "already acknowledged or closed"}},
)
async def acknowledge(alert_id: int, req: AckRequest, request: Request) -> Alert:
    actor = deps.actor(request, req.role)
    try:
        alert = await run_in_threadpool(
            ack_alert,
            deps.database(request),
            alert_id,
            req.role,
            deps.now(request),
            actor,
            _cfg(),
            datetime.now(),
        )
    except AlertError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    _publish(request.app, "acked", [alert])
    return alert


@router.get(
    "/alerts/stats",
    response_model=AlertStats,
    summary="Alert counts and time to acknowledge; real and simulated acknowledgements counted apart",
)
def stats(request: Request, since: datetime | None = None) -> AlertStats:
    return alert_stats(deps.database(request), since)


# --- event handlers --------------------------------------------------------------------------------


@events.on_triaged
def _on_triaged(
    app: FastAPI, record: IntakeRecord, result: TriageResult, row: QueueItemRow, source: str
) -> None:
    if _enabled():
        _raise(app, row)  # the queue level (kept more urgent on re-triage)


@events.on_action
def _on_action(app: FastAPI, row: QueueItemRow, action: str, actor: Actor) -> None:
    if not _enabled():
        return
    if action in ("escalate", "override") and row.level in ("1", "2"):
        _raise(app, row)
    elif action == "seen":
        _publish(app, "closed", close_alerts(app.state.db, [row.visit_id], _cfg()))


def _tick(app: FastAPI) -> None:
    """Escalate overdue alerts; during a replay, run the simulated responder."""
    cfg, clock = _cfg(), app.state.clock
    actor = deps.actor_for_app(app, "system")
    now = clock.now()
    _publish(app, "escalated", escalate_due(app.state.db, cfg, now, actor, datetime.now()))
    if clock.replaying and cfg.get("replay_auto_ack", {}).get("enabled", False):
        _publish(app, "acked", auto_ack_due(app.state.db, cfg, now, actor))


async def _loop(app: FastAPI, queue: asyncio.Queue[dict[str, Any]]) -> None:
    every = float(_cfg().get("check_every_s", 2))
    loop = asyncio.get_running_loop()
    next_tick = loop.time()
    while True:
        try:
            event = await asyncio.wait_for(queue.get(), timeout=max(next_tick - loop.time(), 0.0))
        except TimeoutError:
            event = None
        try:
            pending = [event] if event is not None else []
            while not queue.empty():
                pending.append(queue.get_nowait())
            removed = [
                str(e.get("item", {}).get("visit_id", "")) for e in pending if e.get("type") == "remove"
            ]
            if removed and _enabled():
                # Visits that left the queue (seen, or cleared before a replay): their alerts are done. All in
                # one synchronous step on the event loop, before the replay's next triage can run, so a
                # replayed visit raises a fresh alert.
                _publish(app, "closed", close_alerts(app.state.db, removed, _cfg(), include_acked=True))
            if loop.time() >= next_tick:
                next_tick = loop.time() + every
                if _enabled():
                    _tick(app)
        except Exception:
            log.exception("alert loop step failed")


@events.on_startup
def _start(app: FastAPI) -> None:
    queue = app.state.hub.subscribe()
    app.state.alerts_feed = queue
    app.state.alerts_task = asyncio.get_running_loop().create_task(_loop(app, queue), name="alerts")


@events.on_shutdown
async def _stop(app: FastAPI) -> None:
    task: asyncio.Task[None] | None = getattr(app.state, "alerts_task", None)
    if task is not None:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    queue = getattr(app.state, "alerts_feed", None)
    if queue is not None:
        app.state.hub.unsubscribe(queue)
