"""F1 emergency alerts: raise, acknowledge, escalate (docs/specs/features/01-LAPTOP-1-SPEC.md F1).

A Level 1, Level 2 or ABSTAIN triage raises an alert. Staff acknowledge it; one left unacknowledged past
its ``ack_timeout_s`` (queue-clock seconds, team-chosen, ``config/features/alerts.yaml``) escalates to the
doctor on duty or senior nurse. During a replay a simulated responder acknowledges after a seeded random
delay (``simulated=True``, ``acked_role="simulated"``). Every time is the queue clock, so a 60x replay
behaves like the replayed day. Alerts never change a triage level.

Status: ``open`` -> ``escalated`` -> ``acked``; ``open`` -> ``acked``; any -> ``closed`` (seen, or replaced
by a more urgent alert for the same visit).
"""

from __future__ import annotations

import random
from collections.abc import Sequence
from datetime import datetime, timedelta
from statistics import median
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel
from sqlalchemy import select

from nexus.audit import append_entry
from nexus.db import Database
from nexus.db.models import AlertRow, QueueItemRow
from nexus.db.queue import Actor
from nexus.decide import URGENCY_ORDER

OPEN_STATES = ("open", "escalated")
AlertStatus = Literal["open", "escalated", "acked", "closed"]


class AlertError(Exception):
    """A rejected alert operation; ``status`` is the HTTP status."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status, self.detail = status, detail


class Alert(BaseModel):
    id: int
    visit_id: str
    level: str
    severity: str
    status: AlertStatus
    raised_at: datetime
    deadline: datetime
    timeout_s: float
    escalate_to: str
    acked_at: datetime | None
    acked_role: str
    ack_s: float | None
    escalated_at: datetime | None
    simulated: bool
    red_flags: list[str]
    department: str


class StatBlock(BaseModel):
    n: int
    n_acked: int
    n_escalated: int
    ack_median_s: float | None
    ack_p90_s: float | None


class AlertStats(BaseModel):
    n: int
    n_acked: int
    n_escalated: int
    ack_median_s: float | None
    ack_p90_s: float | None
    by_severity: dict[str, StatBlock]
    simulated_share: float
    real: StatBlock
    simulated: StatBlock


def _urgency(level: str) -> int:
    return URGENCY_ORDER.index(level)


def severity_of(level: str, cfg: dict[str, Any]) -> str | None:
    """The alert severity of a level (None: no alert)."""
    sev: dict[str, str] = cfg.get("severities", {})
    return sev.get(str(level))


def to_alert(row: AlertRow, cfg: dict[str, Any], queue: QueueItemRow | None = None) -> Alert:
    timeout = float(cfg["ack_timeout_s"][row.severity])
    ack_s = (row.acked_at - row.raised_at).total_seconds() if row.acked_at else None
    return Alert(
        id=row.id, visit_id=row.visit_id, level=row.level, severity=row.severity, status=row.status,
        raised_at=row.raised_at, deadline=row.raised_at + timedelta(seconds=timeout), timeout_s=timeout,
        escalate_to=str(cfg["escalate_to"][row.severity]), acked_at=row.acked_at, acked_role=row.acked_role,
        ack_s=ack_s, escalated_at=row.escalated_at, simulated=row.simulated,
        red_flags=[f for f in (queue.red_flags.split(";") if queue else []) if f],
        department=queue.department if queue else "",
    )  # fmt: skip


def _audit(s: Any, action: str, row: AlertRow, actor: Actor, role: str, reason: str) -> None:
    append_entry(
        s, action=action, actor_role=role, visit_id=row.visit_id, before_level=row.level, after_level=row.level,
        reason=reason, config_hash=actor.config_hash, manifest_version=actor.manifest_version,
    )  # fmt: skip


def time_for(raised_at: datetime, now: datetime, wall: datetime | None) -> datetime:
    """The "now" an alert is timed against: the queue clock, unless the alert was raised on another day
    than the clock shows (a live patient typed in while a replay runs) and a wall-clock time is given."""
    return now if wall is None or raised_at.date() == now.date() else wall


def raise_alert(
    db: Database, visit_id: str, level: str, now: datetime, cfg: dict[str, Any]
) -> tuple[Alert | None, list[Alert]]:
    """Raise an alert for a Level 1/2/ABSTAIN visit unless one at least as urgent was already raised.

    Returns ``(new alert or None, alerts closed because the new one is more urgent)``. A re-triage that
    keeps the level raises nothing; one that makes it more urgent replaces the open alert.
    """
    severity = severity_of(level, cfg)
    if severity is None:
        return None, []
    with db.write_lock, db.sessions() as s, s.begin():
        latest = s.scalars(
            select(AlertRow).where(AlertRow.visit_id == visit_id).order_by(AlertRow.id.desc()).limit(1)
        ).first()
        if latest is not None and latest.status != "closed" and _urgency(level) >= _urgency(latest.level):
            return None, []
        closed: list[AlertRow] = []
        if latest is not None and latest.status in OPEN_STATES:
            latest.status = "closed"
            closed.append(latest)
        row = AlertRow(visit_id=visit_id, level=level, severity=severity, raised_at=now, status="open")
        s.add(row)
        s.flush()
        queue = s.get(QueueItemRow, visit_id)
        return to_alert(row, cfg, queue), [to_alert(r, cfg, queue) for r in closed]


def ack_alert(
    db: Database,
    alert_id: int,
    role: str,
    now: datetime,
    actor: Actor,
    cfg: dict[str, Any],
    wall: datetime | None = None,
) -> Alert:
    """Acknowledge an open or escalated alert (audited ``alert_ack``); ``wall`` as in ``time_for``."""
    with db.write_lock, db.sessions() as s, s.begin():
        row = s.get(AlertRow, alert_id)
        if row is None:
            raise AlertError(404, f"alert {alert_id} not found")
        if row.status not in OPEN_STATES:
            raise AlertError(409, f"alert {alert_id} is already {row.status}")
        at = time_for(row.raised_at, now, wall)
        row.acked_at, row.acked_role, row.status = max(at, row.raised_at), role, "acked"
        secs = (row.acked_at - row.raised_at).total_seconds()
        _audit(s, "alert_ack", row, actor, role, f"{row.severity} alert acknowledged after {secs:.0f} s")
        return to_alert(row, cfg, s.get(QueueItemRow, row.visit_id))


def escalate_due(
    db: Database, cfg: dict[str, Any], now: datetime, actor: Actor, wall: datetime | None = None
) -> list[Alert]:
    """Escalate every open alert past its timeout (audited ``alert_escalate``); ``wall`` as in ``time_for``.

    ``escalated_at`` is the moment the timeout ran out (not when this check ran), so a coarse check
    interval during a fast replay does not inflate the times.
    """
    out: list[Alert] = []
    with db.write_lock, db.sessions() as s, s.begin():
        for row in s.scalars(select(AlertRow).where(AlertRow.status == "open")):
            due = row.raised_at + timedelta(seconds=float(cfg["ack_timeout_s"][row.severity]))
            if time_for(row.raised_at, now, wall) >= due:
                row.status, row.escalated_at = "escalated", due
                to = cfg["escalate_to"][row.severity]
                _audit(
                    s, "alert_escalate", row, actor, "system", f"not acknowledged in time; escalated to {to}"
                )
                out.append(to_alert(row, cfg, s.get(QueueItemRow, row.visit_id)))
    return out


def simulated_ack_delay(alert_id: int, cfg: dict[str, Any]) -> float:
    """The simulated responder's delay for one alert (seeded per alert, so reruns agree)."""
    auto = cfg.get("replay_auto_ack", {})
    lo, hi = auto.get("delay_s", [20, 150])
    return random.Random(f"{auto.get('seed', 7)}:{alert_id}").uniform(float(lo), float(hi))


def auto_ack_due(db: Database, cfg: dict[str, Any], now: datetime, actor: Actor) -> list[Alert]:
    """During a replay: acknowledge alerts whose simulated delay has passed (``simulated=True``).

    Only alerts raised on the replayed day: a live patient typed in during the replay is left to staff.
    """
    out: list[Alert] = []
    with db.write_lock, db.sessions() as s, s.begin():
        for row in s.scalars(select(AlertRow).where(AlertRow.status.in_(OPEN_STATES))):
            if row.raised_at.date() != now.date():
                continue
            at = row.raised_at + timedelta(seconds=simulated_ack_delay(row.id, cfg))
            if now >= at:
                row.acked_at, row.acked_role, row.status, row.simulated = at, "simulated", "acked", True
                secs = (at - row.raised_at).total_seconds()
                _audit(
                    s,
                    "alert_ack",
                    row,
                    actor,
                    "simulated",
                    f"simulated responder (replay) after {secs:.0f} s",
                )
                out.append(to_alert(row, cfg, s.get(QueueItemRow, row.visit_id)))
    return out


def close_alerts(
    db: Database, visit_ids: Sequence[str], cfg: dict[str, Any], include_acked: bool = False
) -> list[Alert]:
    """Close the visits' open alerts (patient seen). ``include_acked`` also closes acknowledged ones, for
    visits that left the queue: a later replay of the same visit then raises a fresh alert."""
    states = (*OPEN_STATES, "acked") if include_acked else OPEN_STATES
    if not visit_ids:
        return []
    with db.write_lock, db.sessions() as s, s.begin():
        rows = list(
            s.scalars(
                select(AlertRow).where(AlertRow.visit_id.in_(list(visit_ids)), AlertRow.status.in_(states))
            )
        )
        changed = [r for r in rows if r.status in OPEN_STATES]
        for row in rows:
            row.status = "closed"
        return [to_alert(r, cfg, s.get(QueueItemRow, r.visit_id)) for r in changed]


def list_alerts(
    db: Database, cfg: dict[str, Any], status: str = "open", visit_id: str | None = None
) -> list[Alert]:
    """Alerts newest first: ``open`` (open + escalated) or ``all``; optionally one visit's."""
    query = select(AlertRow)
    if status == "open":
        query = query.where(AlertRow.status.in_(OPEN_STATES))
    if visit_id:
        query = query.where(AlertRow.visit_id == visit_id)
    with db.sessions() as s:
        rows = list(s.scalars(query.order_by(AlertRow.id.desc())))
        return [to_alert(r, cfg, s.get(QueueItemRow, r.visit_id)) for r in rows]


def _block(rows: Sequence[AlertRow]) -> StatBlock:
    acks = [(r.acked_at - r.raised_at).total_seconds() for r in rows if r.acked_at]
    return StatBlock(
        n=len(rows), n_acked=len(acks), n_escalated=sum(r.escalated_at is not None for r in rows),
        ack_median_s=round(median(acks), 1) if acks else None,
        ack_p90_s=round(float(np.percentile(acks, 90)), 1) if acks else None,
    )  # fmt: skip


def alert_stats(db: Database, since: datetime | None = None) -> AlertStats:
    """Counts and time-to-acknowledge, overall, per severity, and real vs simulated acknowledgements."""
    query = select(AlertRow)
    if since is not None:
        query = query.where(AlertRow.raised_at >= since)
    with db.sessions() as s:
        rows = list(s.scalars(query))
    real = [r for r in rows if not r.simulated]
    sim = [r for r in rows if r.simulated]
    total = _block(rows)
    by_sev = {
        sev: _block([r for r in rows if r.severity == sev]) for sev in sorted({r.severity for r in rows})
    }
    return AlertStats(
        **total.model_dump(), by_severity=by_sev, simulated_share=round(len(sim) / len(rows), 3) if rows else 0.0,
        real=_block(real), simulated=_block(sim),
    )  # fmt: skip
