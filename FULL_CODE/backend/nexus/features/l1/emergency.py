"""F3 emergency board, case timeline and minutes saved against first-come-first-served (01-LAPTOP-1-SPEC.md F3).

- ``emergency_cases(db, day, now, cfg)``: the visits of one queue day whose triaged or current level is 1 or
  2 (``config/features/emergency.yaml``), with how long they waited and their alert state.
- ``case_timeline(db, visit_id, now)``: the visit's journey in queue-clock time, oldest first: arrived,
  triaged, alert raised / acknowledged / escalated, staff actions, called (room), seen.
- ``fcfs_comparison(visit_id, cfg, simulation)``: for a visit of the data pack, its real FCFS consult start
  (``arrival_log.fcfs_consult_start_ts``) against its *simulated* start under the Nexus priority queue for
  that day (``nexus.sim`` via ``api/sim.py``'s cached simulation, 2 doctors). ``None`` for a live visit.

Journey events are kept as ``feature_records`` of kind ``journey`` with the queue clock's time, because the
audit log and the actions table store wall-clock time, which a 60x replay of an August day cannot be
compared with. ``record_journey`` writes them (from the scaffold's event bus); the audit log stays the
record of truth, and visits triaged before this feature existed fall back to it. A visit replayed again
starts a new episode (its arrival differs, or queue time went backwards); only the latest is shown.
"""

from __future__ import annotations

import datetime as dt
import functools
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from nexus.api.schemas import SimulationResponse
from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import AlertRow, AuditRow, FeatureRecordRow, QueueItemRow, TokenRow
from nexus.db.records import add_record
from nexus.decide import URGENCY_ORDER

JOURNEY = "journey"
ACTION_LABELS = {
    "accept": "Accepted by {role}",
    "escalate": "Escalated by {role}: Level {before} → {after}",
    "override": "Level changed by {role}: {before} → {after}",
    "remeasure": "Re-measure asked by {role}",
    "call": "Called by {role}",
    "seen": "Seen by the doctor",
}
EventKind = Literal[
    "arrived", "triaged", "retriaged", "alert_raised", "alert_acked", "alert_escalated", "alert_closed",
    "accept", "escalate", "override", "remeasure", "called", "seen",
]  # fmt: skip


class TimelineEvent(BaseModel):
    ts: dt.datetime = Field(description="queue-clock time (the replayed day's time during a replay)")
    kind: EventKind
    label: str
    minutes_from_arrival: float
    simulated: bool = Field(description="true for events made up by a simulated responder (replay alerts)")
    actor: str = ""


class FcfsComparison(BaseModel):
    """Real FCFS start from the data pack against the simulated Nexus start for the same visit."""

    visit_id: str
    opd_date: str
    arrival_ts: dt.datetime = Field(description="from arrival_log.csv (real)")
    fcfs_start: dt.datetime = Field(
        description="arrival_log.fcfs_consult_start_ts (real, the pack's FCFS model)"
    )
    fcfs_wait_min: float
    nexus_start_simulated: dt.datetime = Field(description="nexus.sim, policy nexus (simulated)")
    nexus_wait_min_simulated: float
    minutes_saved: float = Field(description="fcfs_start - nexus_start_simulated; negative means seen later")
    nexus_level_simulated: str = Field(description="the level the simulation queued the visit at")
    doctors: int = Field(description="consulting doctors in both models (sim.yaml), the brief's 2")
    simulated: list[str] = ["nexus_start_simulated", "nexus_wait_min_simulated", "minutes_saved"]
    source: str


class BoardCase(BaseModel):
    visit_id: str
    level: str
    triaged_level: str
    department: str
    red_flags: list[str]
    arrival_ts: dt.datetime
    status: str
    waited_min: float = Field(description="arrival to seen, or to now while still waiting")
    called_at: dt.datetime | None
    seen_at: dt.datetime | None
    alert_status: str = Field(description="latest alert: open, escalated, acked, closed, or '' when none")
    alert_simulated: bool


class CaseTimeline(BaseModel):
    visit_id: str
    arrival_ts: dt.datetime | None
    level: str
    triaged_level: str
    department: str
    status: str
    events: list[TimelineEvent]


# --- journey events --------------------------------------------------------------------------------------


def record_journey(
    db: Database, visit_id: str, kind: str, ts: dt.datetime, *, label: str, actor: str = "", **extra: Any
) -> None:
    """Store one journey event in queue-clock time (``feature_records``, kind ``journey``)."""
    payload = {"ts": ts.isoformat(), "kind": kind, "label": label, "actor": actor, **extra}
    add_record(db, JOURNEY, payload, visit_id=visit_id, status=kind)


def _episode(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The latest episode: a triage with another arrival, or time going backwards, starts a new one."""
    start, last_ts, arrival = 0, "", None
    for i, e in enumerate(events):
        new_arrival = e["kind"] == "triaged" and arrival is not None and e.get("arrival_ts") != arrival
        if i and (e["ts"] < last_ts or new_arrival):
            start = i
        if e["kind"] == "triaged":
            arrival = e.get("arrival_ts")
        last_ts = e["ts"]
    return events[start:]


def _journey(db: Database, visit_id: str) -> list[dict[str, Any]]:
    query = (
        select(FeatureRecordRow.payload_json)
        .where(FeatureRecordRow.kind == JOURNEY, FeatureRecordRow.visit_id == visit_id)
        .order_by(FeatureRecordRow.id)
    )
    with db.sessions() as s:
        events = [json.loads(p) for p in s.scalars(query)]
    out: list[dict[str, Any]] = []
    seen_triage = False
    for e in _episode(events):  # later triages of the same episode are re-triages
        if e["kind"] == "triaged":
            e["kind"], seen_triage = ("retriaged" if seen_triage else "triaged"), True
        out.append(e)
    return out


def _audit_fallback(db: Database, visit_id: str) -> list[dict[str, Any]]:
    """Journey from the audit log (wall-clock times) for visits triaged before journeys were recorded."""
    with db.sessions() as s:
        rows = list(s.scalars(select(AuditRow).where(AuditRow.visit_id == visit_id).order_by(AuditRow.id)))
    out: list[dict[str, Any]] = []
    for r in rows:
        ts = dt.datetime.fromisoformat(r.ts)
        local = ts.astimezone().replace(tzinfo=None) if ts.tzinfo else ts
        if r.action == "triage":
            kind = "retriaged" if any(e["kind"] == "triaged" for e in out) else "triaged"
            label = f"Triaged: Level {r.after_level}"
        elif r.action in ACTION_LABELS:
            kind = {"call": "called"}.get(r.action, r.action)
            label = ACTION_LABELS[r.action].format(
                role=r.actor_role, before=r.before_level, after=r.after_level
            )
        else:
            continue  # alerts come from the alerts table; other audit rows are not journey steps
        out.append({"ts": local.isoformat(), "kind": kind, "label": label, "actor": r.actor_role})
    return out


def _alerts(db: Database, visit_id: str, since: dt.datetime | None) -> list[AlertRow]:
    with db.sessions() as s:
        rows = list(s.scalars(select(AlertRow).where(AlertRow.visit_id == visit_id).order_by(AlertRow.id)))
    # Within one episode a visit gets a second alert only when its level becomes more urgent. An alert that
    # is not more urgent than the one before it, or raised earlier, belongs to a later replay of the visit.
    start = 0
    for i in range(1, len(rows)):
        prev, cur = rows[i - 1], rows[i]
        more_urgent = URGENCY_ORDER.index(cur.level) < URGENCY_ORDER.index(prev.level)
        if cur.raised_at < prev.raised_at or not more_urgent:
            start = i
    rows = rows[start:]
    return [a for a in rows if since is None or a.raised_at >= since]


def _alert_events(alerts: Sequence[AlertRow], cfg_alerts: dict[str, Any]) -> list[dict[str, Any]]:
    escalate_to = cfg_alerts.get("escalate_to", {})
    out: list[dict[str, Any]] = []
    for a in alerts:
        out.append({"ts": a.raised_at.isoformat(), "kind": "alert_raised",
                    "label": f"Alert raised ({a.severity})", "actor": "system"})  # fmt: skip
        if a.escalated_at is not None:
            to = escalate_to.get(a.severity, "")
            out.append({"ts": a.escalated_at.isoformat(), "kind": "alert_escalated",
                        "label": f"Alert escalated to {to}, not acknowledged in time", "actor": "system"})  # fmt: skip
        if a.acked_at is not None:
            secs = round((a.acked_at - a.raised_at).total_seconds())
            who = "simulated responder" if a.simulated else a.acked_role
            out.append({"ts": a.acked_at.isoformat(), "kind": "alert_acked", "simulated": a.simulated,
                        "label": f"Alert acknowledged by {who} after {secs} s", "actor": a.acked_role})  # fmt: skip
    return out


def _minutes(ts: dt.datetime, base: dt.datetime | None) -> float:
    return round((ts - base).total_seconds() / 60, 1) if base is not None else 0.0


def case_timeline(
    db: Database, visit_id: str, cfg_alerts: dict[str, Any] | None = None
) -> CaseTimeline | None:
    """The visit's journey, oldest first; None when the visit was never queued here."""
    with db.sessions() as s:
        row = s.get(QueueItemRow, visit_id)
        token = s.get(TokenRow, visit_id)
    journey = _journey(db, visit_id) or _audit_fallback(db, visit_id)
    if row is None and not journey:
        return None
    arrival = row.arrival_ts if row is not None else None
    if arrival is None:
        triaged = next((e for e in journey if e.get("arrival_ts")), None)
        arrival = dt.datetime.fromisoformat(triaged["arrival_ts"]) if triaged else None
    raw = list(journey) + _alert_events(_alerts(db, visit_id, arrival), cfg_alerts or {})
    if arrival is not None:
        raw.append({"ts": arrival.isoformat(), "kind": "arrived", "label": "Arrived", "actor": ""})
    called = token.called_at if token is not None else None
    after_arrival = called is not None and (arrival is None or called >= arrival)
    if token is not None and called is not None and after_arrival and all(e["kind"] != "called" for e in raw):
        room = f" to {token.room}" if token.room else ""
        raw.append({"ts": called.isoformat(), "kind": "called",
                    "label": f"Token {token.token_no} called{room}", "actor": ""})  # fmt: skip
    order = {"arrived": 0, "triaged": 1, "retriaged": 1, "alert_raised": 2}
    # Same second: arrived, then triaged, then the alert it raised (stamped microseconds apart).
    raw.sort(
        key=lambda e: (dt.datetime.fromisoformat(e["ts"]).replace(microsecond=0), order.get(e["kind"], 3))
    )
    base = arrival or (dt.datetime.fromisoformat(raw[0]["ts"]) if raw else None)
    events = [
        TimelineEvent(
            ts=dt.datetime.fromisoformat(e["ts"]),
            kind=e["kind"],
            label=e["label"],
            actor=e.get("actor", ""),
            simulated=bool(e.get("simulated", False)),
            minutes_from_arrival=_minutes(dt.datetime.fromisoformat(e["ts"]), base),
        )
        for e in raw
    ]
    return CaseTimeline(
        visit_id=visit_id, arrival_ts=arrival, level=row.level if row else "",
        triaged_level=row.triaged_level if row else "", department=row.department if row else "",
        status=row.status if row else "", events=events,
    )  # fmt: skip


# --- board -----------------------------------------------------------------------------------------------


def _board_levels(cfg: dict[str, Any]) -> set[str]:
    levels = {str(x) for x in cfg.get("levels", ["1", "2"])}
    return levels | ({"ABSTAIN"} if cfg.get("show_abstain", True) else set())


def _journey_times(db: Database, visit_ids: list[str]) -> dict[str, dict[str, str]]:
    """Latest ``called`` and ``seen`` queue-clock times per visit (from journey records)."""
    if not visit_ids:
        return {}
    query = (
        select(FeatureRecordRow.visit_id, FeatureRecordRow.payload_json)
        .where(FeatureRecordRow.kind == JOURNEY, FeatureRecordRow.visit_id.in_(visit_ids))
        .order_by(FeatureRecordRow.id)
    )
    grouped: dict[str, list[dict[str, Any]]] = {}
    with db.sessions() as s:
        for vid, payload in s.execute(query):
            grouped.setdefault(vid, []).append(json.loads(payload))
    out: dict[str, dict[str, str]] = {}
    for vid, events in grouped.items():
        times = out.setdefault(vid, {})
        for e in _episode(events):
            if e["kind"] in ("called", "seen"):
                times[e["kind"]] = e["ts"]
    return out


def emergency_cases(db: Database, day: dt.date, now: dt.datetime, cfg: dict[str, Any]) -> list[BoardCase]:
    """Visits of ``day`` whose triaged or current level is on the board, most urgent and oldest first."""
    levels = _board_levels(cfg)
    start = dt.datetime.combine(day, dt.time())
    with db.sessions() as s:
        rows = list(
            s.scalars(
                select(QueueItemRow).where(
                    QueueItemRow.arrival_ts >= start,
                    QueueItemRow.arrival_ts < start + dt.timedelta(days=1),
                    (QueueItemRow.level.in_(levels)) | (QueueItemRow.triaged_level.in_(levels)),
                )
            )
        )
        ids = [r.visit_id for r in rows]
        latest = (
            select(AlertRow)
            .where(AlertRow.id.in_(select(func.max(AlertRow.id)).where(AlertRow.visit_id.in_(ids)).group_by(AlertRow.visit_id)))
        )  # fmt: skip
        alerts = {a.visit_id: a for a in s.scalars(latest)}
    times = _journey_times(db, ids)
    cases: list[BoardCase] = []
    for r in rows:
        t = times.get(r.visit_id, {})
        seen = dt.datetime.fromisoformat(t["seen"]) if "seen" in t else None
        called = dt.datetime.fromisoformat(t["called"]) if "called" in t else None
        end = seen or (r.updated_at if r.status == "seen" else now)  # updated_at: wall time, live visits only
        alert = alerts.get(r.visit_id)
        cases.append(
            BoardCase(
                visit_id=r.visit_id, level=r.level, triaged_level=r.triaged_level, department=r.department,
                red_flags=[f for f in r.red_flags.split(";") if f], arrival_ts=r.arrival_ts, status=r.status,
                waited_min=round(max((end - r.arrival_ts).total_seconds() / 60, 0.0), 1),
                called_at=called, seen_at=seen,
                alert_status=alert.status if alert is not None and alert.raised_at >= r.arrival_ts else "",
                alert_simulated=bool(alert.simulated) if alert is not None else False,
            )
        )  # fmt: skip
    rank = {"1": 0, "ABSTAIN": 1, "2": 2, "3": 3, "4": 4, "5": 5}
    return sorted(cases, key=lambda c: (rank.get(c.level, 9), c.arrival_ts))


# --- minutes saved ---------------------------------------------------------------------------------------


@functools.lru_cache(maxsize=2)
def _arrival_log(path: str, mtime: float) -> pd.DataFrame:
    log = pd.read_csv(path, dtype={"visit_id": str, "opd_date": str})
    return log.set_index("visit_id", drop=False)


class NoComparisonError(Exception):
    """Why a visit has no FCFS comparison (live visit, no data pack, not in the simulation)."""


def fcfs_comparison(
    visit_id: str,
    cfg: Settings,
    simulation: Callable[[dt.date], SimulationResponse],
    arrival_ts: dt.datetime | None = None,
) -> FcfsComparison:
    """The pack's FCFS start against the simulated Nexus start; raises ``NoComparisonError`` with the reason.

    ``simulation`` is ``nexus.api.sim.simulation`` (cached per day; read-only here). ``arrival_ts`` is the
    queue's arrival for the visit: a pack visit typed in live on another day has no comparison.
    """
    path = cfg.data_path("arrival_log")
    if not Path(path).is_file():
        raise NoComparisonError("the data pack (arrival_log.csv) is not installed")
    log = _arrival_log(str(path), Path(path).stat().st_mtime)
    if visit_id not in log.index:
        raise NoComparisonError(
            "live visit: not in the data pack, so there is no first-come-first-served time"
        )
    row = log.loc[visit_id]
    arrival = dt.datetime.fromisoformat(str(row["arrival_ts"]))
    if arrival_ts is not None and abs((arrival_ts - arrival).total_seconds()) > 60:
        raise NoComparisonError(
            f"live visit: triaged at {arrival_ts:%Y-%m-%d %H:%M}, not at its pack arrival "
            f"({arrival:%Y-%m-%d %H:%M}); the FCFS time only applies to the pack's day"
        )
    day = dt.date.fromisoformat(str(row["opd_date"]))
    try:
        sim = simulation(day)
    except Exception as exc:  # 503 without data, 404 without arrivals: both mean "no comparison"
        raise NoComparisonError(f"simulation of {day} unavailable: {getattr(exc, 'detail', exc)}") from exc
    sample = next((r for r in sim.nexus.timeline_sample if r.get("visit_id") == visit_id), None)
    if sample is None:
        raise NoComparisonError(
            f"{visit_id} is beyond the simulation's per-visit sample for {day} (sim.yaml timeline)"
        )
    day_start = dt.datetime.combine(day, dt.time.fromisoformat(str(cfg.sim.get("opd_start", "08:00"))))
    fcfs = dt.datetime.fromisoformat(str(row["fcfs_consult_start_ts"]))
    nexus = day_start + dt.timedelta(minutes=float(sample["start_min"]))
    doctors = int(cfg.sim.get("doctors", 2))
    return FcfsComparison(
        visit_id=visit_id, opd_date=day.isoformat(), arrival_ts=arrival, fcfs_start=fcfs,
        fcfs_wait_min=round((fcfs - arrival).total_seconds() / 60, 1),
        nexus_start_simulated=nexus.replace(microsecond=0),
        nexus_wait_min_simulated=round((nexus - arrival).total_seconds() / 60, 1),
        minutes_saved=round((fcfs - nexus).total_seconds() / 60, 1),
        nexus_level_simulated=str(sample.get("level", "")), doctors=doctors,
        source=(
            "FCFS start: arrival_log.fcfs_consult_start_ts (data pack). Nexus start: nexus.sim priority queue "
            f"for {day}, {doctors} doctors from {cfg.sim.get('opd_start', '08:00')}, levels from our pipeline "
            "(simulated)."
        ),
    )  # fmt: skip
