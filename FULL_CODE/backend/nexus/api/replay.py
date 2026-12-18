"""``POST/GET/DELETE /api/queue/replay``: stream one OPD day of ``arrival_log.csv`` into the live queue.

Each arrival goes through ``pipeline.triage`` and into the queue (audited, pushed to WebSocket clients)
at its historical time, compressed ``speed`` times (60 = one OPD hour per wall minute). A background
asyncio task does the work; starting a new replay cancels the running one. While replaying, the queue
clock follows the replayed day (``deps.QueueClock``) so waits and overdue flags are that day's; when the
replay ends (done, stopped or failed) the clock freezes there, so the replayed queue keeps that day's waits.

Records come from Part C's ``nexus.sim.replay.replay_day(date, cfg)`` when it exists; until then
``read_day`` below, with the same signature, reads the CSVs directly: it yields ``(sim_minute,
IntakeRecord)`` in arrival order, ``sim_minute`` counted from 08:00 of that day.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime as dt
import importlib
import logging
from collections.abc import Callable, Iterator
from typing import Annotated, Literal

import pandas as pd
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from nexus.api import deps, events
from nexus.config import Settings, get_settings
from nexus.contracts import IntakeRecord
from nexus.db.queue import clear_queue, record_triage, to_item
from nexus.pipeline import read_intake_csv, records_from_frame, triage

log = logging.getLogger(__name__)
router = APIRouter(tags=["queue"])

OPD_START_HOUR = 8
ReplaySource = Callable[[str, Settings], Iterator[tuple[float, IntakeRecord]]]


class ReplayRequest(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [{"date": "2026-08-25", "speed": 60}]})

    date: dt.date
    speed: Annotated[float, Field(ge=1, le=3600, description="time compression; 60 = 1 h per minute")] = 60
    clear: bool = Field(default=True, description="empty the queue first")
    limit: Annotated[int | None, Field(ge=1, description="replay only the first N arrivals")] = None


class ReplayStatus(BaseModel):
    status: Literal["idle", "running", "done", "cancelled", "failed"]
    date: dt.date | None = None
    speed: float | None = None
    n_total: int = 0
    n_done: int = 0
    queue_time: dt.datetime | None = None
    error: str = ""


def read_day(date: str, cfg: Settings) -> Iterator[tuple[float, IntakeRecord]]:
    """Arrivals of one day in arrival order as ``(minutes since 08:00, IntakeRecord)``."""
    arrivals = pd.read_csv(cfg.data_path("arrival_log"), dtype={"visit_id": str, "opd_date": str})
    arrivals = arrivals[arrivals["opd_date"] == date].sort_values(["arrival_ts", "token_no"])
    wanted = set(arrivals["visit_id"])
    records: dict[str, IntakeRecord] = {}
    for key in ("intake_train", "intake_test"):
        path = cfg.data_path(key)
        if path.is_file():
            df = read_intake_csv(path)
            records.update({r.visit_id: r for r in records_from_frame(df[df["visit_id"].isin(wanted)])})
    start = dt.datetime.fromisoformat(date).replace(hour=OPD_START_HOUR)
    for vid in arrivals["visit_id"]:
        rec = records.get(vid)
        if rec is not None:
            yield (rec.arrival_ts - start).total_seconds() / 60.0, rec


def replay_source() -> ReplaySource:
    """Part C's ``nexus.sim.replay.replay_day`` if present, else ``read_day``."""
    try:
        module = importlib.import_module("nexus.sim.replay")
    except ImportError:
        return read_day
    source: ReplaySource = getattr(module, "replay_day", read_day)
    return source


class Replayer:
    """Owns the single background replay task of an app."""

    def __init__(self, app: FastAPI) -> None:
        self.app = app
        self.state = ReplayStatus(status="idle")
        self._task: asyncio.Task[None] | None = None

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def cancel(self) -> None:
        if self._task is not None and not self._task.done():
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def start(self, req: ReplayRequest, items: list[tuple[float, IntakeRecord]]) -> None:
        await self.cancel()
        self.state = ReplayStatus(status="running", date=req.date, speed=req.speed, n_total=len(items))
        # Anchor the queue clock and the schedule at the same instant, before the response is built.
        self.app.state.clock.follow(dt.datetime.combine(req.date, dt.time(OPD_START_HOUR)), req.speed)
        t0 = asyncio.get_running_loop().time()
        self._task = asyncio.create_task(self._run(req, items, t0), name=f"replay-{req.date}")

    async def _run(self, req: ReplayRequest, items: list[tuple[float, IntakeRecord]], t0: float) -> None:
        app, loop = self.app, asyncio.get_running_loop()
        db, hub, clock = app.state.db, app.state.hub, app.state.clock
        policy = get_settings().policy
        try:
            for sim_min, rec in items:
                delay = t0 + sim_min * 60.0 / req.speed - loop.time()
                if delay > 0:
                    await asyncio.sleep(delay)
                actor = deps.actor_for_app(app, "replay")
                result = await run_in_threadpool(triage, rec, explain=True)
                row = await run_in_threadpool(record_triage, db, result, rec.arrival_ts, actor)
                hub.publish(
                    {"type": "upsert", "item": to_item(row, policy, clock.now()).model_dump(mode="json")}
                )
                await events.emit_triaged(app, rec, result, row, "replay")
                self.state.n_done += 1
            self.state.status = "done"
        except asyncio.CancelledError:
            self.state.status = "cancelled"
            raise
        except Exception as exc:  # a broken record must not kill the server; report it on GET
            log.exception("replay of %s failed", req.date)
            self.state.status, self.state.error = "failed", str(exc)
        finally:
            clock.freeze()  # a new replay re-anchors it; until then waits stay on the replayed day


def _replayer(request: Request) -> Replayer:
    r: Replayer = request.app.state.replayer
    return r


def _status(request: Request) -> ReplayStatus:
    clock = deps.clock(request)
    state = _replayer(request).state
    return state.model_copy(update={"queue_time": clock.now() if clock.replaying else None})


def _load_day(cfg: Settings, req: ReplayRequest) -> list[tuple[float, IntakeRecord]]:
    if not cfg.data_path("arrival_log").is_file():
        raise HTTPException(status_code=503, detail="replay needs the data pack in FULL_CODE/data/")
    items = list(replay_source()(req.date.isoformat(), cfg))
    if not items:
        raise HTTPException(status_code=404, detail=f"no arrivals on {req.date}")
    return items[: req.limit] if req.limit else items


@router.post(
    "/queue/replay",
    response_model=ReplayStatus,
    status_code=202,
    summary="Replay one day of arrivals into the live queue (background)",
    description="Each arrival is triaged, queued and audited at its historical time divided by `speed`. "
    "Starting a replay cancels a running one. With `clear` (default) the queue is emptied first and "
    "WebSocket clients get one `remove` event per item.",
    responses={404: {"description": "no arrivals that day"}, 503: {"description": "data pack missing"}},
)
async def start_replay(req: ReplayRequest, request: Request) -> ReplayStatus:
    items = await run_in_threadpool(_load_day, get_settings(), req)
    replayer = _replayer(request)
    await replayer.cancel()
    if req.clear:
        removed = await run_in_threadpool(
            clear_queue, deps.database(request), get_settings().policy, deps.now(request),
            deps.actor(request, "system"), f"replay of {req.date} at {req.speed:g}x",
        )  # fmt: skip
        for item in removed:
            deps.hub(request).publish({"type": "remove", "item": item.model_dump(mode="json")})
    await replayer.start(req, items)
    return _status(request)


@router.get("/queue/replay", response_model=ReplayStatus, summary="Progress of the current replay")
def replay_status(request: Request) -> ReplayStatus:
    return _status(request)


@router.delete(
    "/queue/replay",
    response_model=ReplayStatus,
    summary="Stop the replay; the queue clock stays frozen at the replayed time it reached",
)
async def stop_replay(request: Request) -> ReplayStatus:
    await _replayer(request).cancel()
    deps.clock(request).freeze()  # also when the task was cancelled before it ever ran
    return _status(request)
