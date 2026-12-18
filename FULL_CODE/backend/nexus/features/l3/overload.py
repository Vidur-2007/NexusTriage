"""Department load and overload alerts (L3 spec F9; catalogue 110, 142, 145, 152).

The live queue is the first-contact desk; departments are where patients go next. A department is
``busy`` or ``overloaded`` when more patients were routed to it in the last ``window_min`` of queue time
(``intake_records`` arrival time, department from the latest ``triage_history`` entry, so patients already
seen and gone from the queue still count) than a share of its capacity (``config/features/overload.yaml``). Capacities are not in the pack, so they
are team-chosen and every response says ``capacity_simulated: true``. Nothing here acts on its own: the
UI shows a banner and a suggestion line.

``department_load`` is the pure calculation. ``OverloadWatcher.check`` compares it with the last
statuses, publishes ``{"type": "overload.changed", ...}`` on the queue hub and audits each change
(``overload_changed``); ``OverloadWatcher.run`` repeats that every ``check_every_s`` (a startup task).
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
from datetime import datetime, timedelta
from typing import Any, Literal

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.audit import append_entry
from nexus.config import PolicyConfig, Settings, get_settings
from nexus.db.models import FeatureRecordRow, IntakeRecordRow, QueueItemRow, TriageHistoryRow
from nexus.db.queue import to_item
from nexus.features.l3.config import feature_cfg

log = logging.getLogger(__name__)
Status = Literal["ok", "busy", "overloaded"]
RANK: dict[Status, int] = {"ok": 0, "busy": 1, "overloaded": 2}
EPISODE_KIND = "overload_episode"  # feature_records kind: one row per status change, payload has queue_time


class DepartmentLoad(BaseModel):
    department: str
    in_window: int = Field(description="patients routed here in the last window_min of queue time")
    capacity: float = Field(description="team-chosen capacity for the window (simulated)")
    load: float = Field(description="in_window / capacity")
    status: Status
    waiting: int = Field(description="routed here and still waiting in the queue")
    overdue: int = Field(description="waiting past their level's target time")
    oldest_wait_min: float | None
    suggestion: str | None = Field(description="shown when busy or overloaded; never acted on automatically")
    suggestion_key: str | None = Field(
        description="which suggestions entry was used ('default' or a department), so the UI can translate it"
    )


class LiveLoad(BaseModel):
    now: datetime = Field(description="queue time (wall clock, or the replayed day)")
    window_min: int
    capacity_simulated: bool = True
    departments: list[DepartmentLoad] = Field(description="all configured departments, most loaded first")


class StatusChange(BaseModel):
    department: str
    before: Status
    after: Status
    in_window: int
    capacity: float


def _status(load: float, ocfg: dict[str, Any]) -> Status:
    if load >= float(ocfg["overloaded_at"]):
        return "overloaded"
    if load >= float(ocfg["busy_at"]):
        return "busy"
    return "ok"


def _suggestion(department: str, ocfg: dict[str, Any]) -> tuple[str, str]:
    lines: dict[str, str] = ocfg.get("suggestions") or {}
    key = department if department in lines else "default"
    return key, str(lines.get(key, "")).format(department=department)


def department_load(
    rows: list[QueueItemRow],
    now: datetime,
    policy: PolicyConfig,
    ocfg: dict[str, Any],
    routed: dict[str, tuple[str, datetime]] | None = None,
) -> LiveLoad:
    """Per-department load over the window ending at ``now``.

    ``routed`` maps visit_id -> (department, arrival) for every triaged visit (the history); queue rows
    are added to it, with the queue's department winning. Waiting/overdue come from the queue rows.
    """
    window = int(ocfg["window_min"])
    since = now - timedelta(minutes=window)
    visits = dict(routed or {})
    visits.update({r.visit_id: (r.department, r.arrival_ts) for r in rows})
    out: list[DepartmentLoad] = []
    for dept, per_hour in (ocfg.get("capacity_per_hour") or {}).items():
        mine = [r for r in rows if r.department == dept]
        in_window = sum(1 for d, ts in visits.values() if d == dept and since < ts <= now)
        waiting = [to_item(r, policy, now) for r in mine if r.status == "waiting" and r.arrival_ts <= now]
        capacity = float(per_hour) * window / 60.0
        load = in_window / capacity if capacity > 0 else 0.0
        status = _status(load, ocfg)
        key, line = _suggestion(str(dept), ocfg) if status != "ok" else (None, None)
        out.append(
            DepartmentLoad(
                department=str(dept),
                in_window=in_window,
                capacity=round(capacity, 1),
                load=round(load, 3),
                status=status,
                waiting=len(waiting),
                overdue=sum(1 for w in waiting if w.overdue),
                oldest_wait_min=max((w.waited_min for w in waiting), default=None),
                suggestion=line,
                suggestion_key=key,
            )
        )
    out.sort(key=lambda d: (-RANK[d.status], -d.load, d.department))
    return LiveLoad(now=now, window_min=window, departments=out)


def _history(session: Any) -> dict[str, tuple[str, datetime]]:
    """visit_id -> (department of its latest triage, arrival time of its intake record)."""
    arrivals: dict[str, datetime] = {}
    for rec in session.scalars(select(IntakeRecordRow)):
        try:
            arrivals[rec.visit_id] = datetime.fromisoformat(str(json.loads(rec.record_json)["arrival_ts"]))
        except (KeyError, ValueError, TypeError):
            continue
    latest: dict[str, str] = {}
    for h in session.scalars(select(TriageHistoryRow).order_by(TriageHistoryRow.id)):
        try:
            latest[h.visit_id] = str(json.loads(h.result_json).get("department") or "")
        except ValueError:
            continue
    return {v: (d, arrivals[v]) for v, d in latest.items() if d and v in arrivals}


def live_load(app: FastAPI, cfg: Settings | None = None) -> LiveLoad:
    """``department_load`` over the app's triage history and queue at its queue clock."""
    cfg = cfg or get_settings()
    db = app.state.db
    with db.sessions() as s:
        rows = list(s.scalars(select(QueueItemRow)))
        routed = _history(s)
    now: datetime = app.state.clock.now()
    return department_load(rows, now, cfg.policy, feature_cfg(cfg, "overload"), routed)


class OverloadWatcher:
    """Remembers each department's last status; publishes and audits changes."""

    def __init__(self) -> None:
        self.last: dict[str, Status] = {}

    def check(self, app: FastAPI) -> list[StatusChange]:
        """Evaluate, audit and publish (call on the event loop: the hub is not thread-safe)."""
        changes, current = self.evaluate(app)
        self.publish(app, changes, current)
        return changes

    def evaluate(self, app: FastAPI) -> tuple[list[StatusChange], LiveLoad]:
        """Compute the load and audit status changes (blocking DB work; safe in a worker thread)."""
        cfg = get_settings()
        current = live_load(app, cfg)
        changes = [
            StatusChange(
                department=d.department,
                before=self.last.get(d.department, "ok"),
                after=d.status,
                in_window=d.in_window,
                capacity=d.capacity,
            )
            for d in current.departments
            if d.status != self.last.get(d.department, "ok")
        ]
        self.last = {d.department: d.status for d in current.departments}
        if changes:
            from nexus.api import deps  # late: nexus.api imports the feature routers, which import this

            actor = deps.actor_for_app(app, "system")
            wall = datetime.now()
            db = app.state.db
            with db.write_lock, db.sessions() as s, s.begin():
                for c in changes:
                    append_entry(
                        s,
                        action="overload_changed",
                        actor_role=actor.role,
                        config_hash=actor.config_hash,
                        manifest_version=actor.manifest_version,
                        reason=f"{c.department}: {c.before} -> {c.after} ({c.in_window} in {current.window_min} min, capacity {c.capacity:g}, simulated)",
                    )
                    s.add(  # queue time, so the daily briefing can find a replayed day's episodes
                        FeatureRecordRow(
                            kind=EPISODE_KIND,
                            visit_id="",
                            status=c.after,
                            created_at=wall,
                            updated_at=wall,
                            payload_json=json.dumps(
                                {**c.model_dump(), "queue_time": current.now.isoformat()}
                            ),
                        )
                    )
        return changes, current

    @staticmethod
    def publish(app: FastAPI, changes: list[StatusChange], current: LiveLoad) -> None:
        """Send ``overload.changed`` on the queue hub when anything changed."""
        if changes:
            app.state.hub.publish(
                {
                    "type": "overload.changed",
                    "changes": [c.model_dump() for c in changes],
                    "load": current.model_dump(mode="json"),
                }
            )

    async def run(self, app: FastAPI, stop: asyncio.Event) -> None:
        """Re-check every ``check_every_s`` until ``stop`` is set (the scaffold's startup hook starts it)."""
        every = float(feature_cfg(get_settings(), "overload").get("check_every_s", 15))
        while not stop.is_set():
            try:
                changes, current = await run_in_threadpool(self.evaluate, app)
                self.publish(app, changes, current)
            except Exception:  # a failing check must never take the server down
                log.exception("overload check failed")
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(stop.wait(), timeout=every)


__all__ = [
    "EPISODE_KIND",
    "DepartmentLoad",
    "LiveLoad",
    "OverloadWatcher",
    "StatusChange",
    "department_load",
    "live_load",
]
