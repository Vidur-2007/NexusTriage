"""F5 reassessment reminders (L2 spec "F5"; primer Section 2 target times to doctor).

A waiting patient is due for a vitals re-check once they have waited their level's target time
(``policy.yaml: queue_target_minutes``: Level 2 15 min, Level 3 60, Level 4 120, ABSTAIN 5 (ours)).
Level 5 has no target, so it gets a courtesy check after ``level5_courtesy_min``. After a re-check the
next one is due ``repeat_min`` later (team-chosen). A re-check is a ``triage_history`` row with
``source = "recheck"`` (scaffold) or a ``remeasure`` action. A patient is *unattended* when they have
waited more than ``unattended_factor`` x their first due time with no staff action of any kind.

Times: re-checks and actions are stored on the wall clock, while the queue clock follows a replayed
day. ``to_queue_time`` maps a stored timestamp onto the queue clock (identity outside a replay).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import OperationalError

from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import ActionRow, QueueItemRow
from nexus.db.queue import QueueItem, to_item
from nexus.features.l2._config import feature_config

log = logging.getLogger(__name__)

_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "first_due": "from_policy",
    "repeat_min": {"ABSTAIN": 5, "2": 10, "3": 30, "4": 60},
    "level5_courtesy_min": 180,
    "unattended_factor": 2.0,
    "skip_levels": ["1"],
    "exclude_status": ["called", "seen"],
}

DueKind = Literal["first", "repeat", "courtesy"]
TimeMap = Callable[[datetime], datetime]


class ReassessConfig(BaseModel):
    """The ``config/features/reassess.yaml`` settings."""

    enabled: bool = True
    first_due: Literal["from_policy"] = "from_policy"
    repeat_min: dict[str, float] = Field(default_factory=dict)
    level5_courtesy_min: float = 180.0
    unattended_factor: float = 2.0
    skip_levels: list[str] = Field(default_factory=lambda: ["1"])
    exclude_status: list[str] = Field(default_factory=lambda: ["called", "seen"])


class DueRecheck(BaseModel):
    """One patient due for a vitals re-check."""

    visit_id: str
    level: str
    waited_min: float
    due_since_min: float = Field(description="minutes since the re-check fell due")
    kind: DueKind = Field(description="first (primer target), repeat (team-chosen) or courtesy (Level 5)")
    interval_min: float = Field(description="the target, repeat or courtesy interval that fell due")
    reason: str
    unattended: bool = Field(description="waited > unattended_factor x first due with no staff action")


class LevelCompliance(BaseModel):
    due: int
    done_in_time: int


class Compliance(BaseModel):
    """Share of due re-checks done within the level's ``repeat_min`` (courtesy window for Level 5)."""

    date: date
    due: int
    done_in_time: int
    share: float | None = Field(description="done_in_time / due; null when nothing fell due")
    by_level: dict[str, LevelCompliance]


@dataclass
class Checks:
    """Per visit, on the queue clock: re-check times, and times of any staff action."""

    rechecks: dict[str, list[datetime]] = field(default_factory=lambda: defaultdict(list))
    actions: dict[str, list[datetime]] = field(default_factory=lambda: defaultdict(list))
    ended: dict[str, datetime] = field(default_factory=dict)  # called/seen time: no re-checks after it


def reassess_config(cfg: Settings) -> ReassessConfig:
    """``config/features/reassess.yaml`` (spec defaults until the file is loaded)."""
    return ReassessConfig.model_validate(feature_config(cfg, "reassess", _DEFAULTS))


def _intervals(level: str, cfg: Settings, rc: ReassessConfig) -> tuple[float, float | None, DueKind] | None:
    """(first due min, repeat min, kind of the first) for a level, or None when it gets no re-checks."""
    if level in rc.skip_levels:
        return None
    target = cfg.policy.queue_target_minutes.get(level)
    if target is None:
        return rc.level5_courtesy_min, rc.repeat_min.get(level, rc.level5_courtesy_min), "courtesy"
    return float(target), rc.repeat_min.get(level), "first"


def _episodes(
    arrival: datetime, checks: Sequence[datetime], first: float, repeat: float | None, end: datetime
) -> Iterator[tuple[datetime, datetime | None]]:
    """Each due time up to ``end`` with the re-check that met it (None while still open)."""
    due = arrival + timedelta(minutes=first)
    for c in sorted(t for t in checks if t >= arrival):
        if c > end:
            break
        if c < due:  # an early re-check pushes the next one back
            if repeat is not None:
                due = max(due, c + timedelta(minutes=repeat))
            continue
        yield due, c
        if repeat is None:
            return
        due = c + timedelta(minutes=repeat)
    if due <= end:
        yield due, None


def _name(level: str) -> str:
    return "nurse-now (ABSTAIN)" if level == "ABSTAIN" else f"Level {level}"


def _reason(level: str, waited: float, kind: DueKind, interval: float, since_check: float | None) -> str:
    if kind == "courtesy" and since_check is None:
        return f"Waited {waited:.0f} min; Level 5 courtesy check after {interval:.0f} min (team-chosen)"
    if since_check is not None:
        return (
            f"Last re-check {since_check:.0f} min ago; {_name(level)} re-checks every "
            f"{interval:.0f} min (team-chosen)"
        )
    if level == "ABSTAIN":
        return f"Waited {waited:.0f} min, nurse-now (ABSTAIN) target is {interval:.0f} min (team-chosen)"
    return f"Waited {waited:.0f} min, Level {level} target is {interval:.0f} min (primer Section 2)"


def due_from_checks(
    items: Sequence[QueueItem], now: datetime, cfg: Settings, checks: Checks
) -> list[DueRecheck]:
    """Patients due for a re-check, most overdue first (pure: ``checks`` already on the queue clock)."""
    rc = reassess_config(cfg)
    if not rc.enabled:
        return []
    out: list[DueRecheck] = []
    for it in items:
        level = str(it.level)
        spec = _intervals(level, cfg, rc)
        if spec is None or it.status in rc.exclude_status:
            continue
        first, repeat, first_kind = spec
        rechecks = checks.rechecks.get(it.visit_id, [])
        episodes = list(_episodes(it.arrival_ts, rechecks, first, repeat, now))
        if not episodes or episodes[-1][1] is not None:
            continue
        due_at = episodes[-1][0]
        done = [t for t in rechecks if it.arrival_ts <= t <= now]
        last = max(done) if done else None
        kind: DueKind = first_kind if last is None else "repeat"
        interval = first if last is None else float(repeat or first)
        since_check = (now - last).total_seconds() / 60.0 if last else None
        attended = bool(rechecks) or bool(checks.actions.get(it.visit_id))
        out.append(
            DueRecheck(
                visit_id=it.visit_id,
                level=level,
                waited_min=it.waited_min,
                due_since_min=round((now - due_at).total_seconds() / 60.0, 1),
                kind=kind,
                interval_min=interval,
                reason=_reason(level, it.waited_min, kind, interval, since_check),
                unattended=not attended and it.waited_min > rc.unattended_factor * first,
            )
        )
    return sorted(out, key=lambda d: -d.due_since_min)


def compliance_from_checks(
    items: Sequence[QueueItem], day: date, now: datetime, cfg: Settings, checks: Checks
) -> Compliance:
    """Due re-checks of ``day``'s arrivals and how many were done within the window (pure)."""
    rc = reassess_config(cfg)
    by_level: dict[str, LevelCompliance] = {}
    for it in items:
        level = str(it.level)
        spec = _intervals(level, cfg, rc)
        if spec is None or it.arrival_ts.date() != day:
            continue
        first, repeat, _ = spec
        window = timedelta(minutes=repeat if repeat is not None else first)
        end = min(now, checks.ended.get(it.visit_id, now))
        for due_at, met in _episodes(it.arrival_ts, checks.rechecks.get(it.visit_id, []), first, repeat, end):
            if met is None and end - due_at < window:
                continue  # still inside its window: not yet a miss
            lc = by_level.setdefault(level, LevelCompliance(due=0, done_in_time=0))
            lc.due += 1
            lc.done_in_time += int(met is not None and met - due_at <= window)
    due = sum(v.due for v in by_level.values())
    done = sum(v.done_in_time for v in by_level.values())
    return Compliance(
        date=day, due=due, done_in_time=done, share=round(done / due, 3) if due else None, by_level=by_level
    )


def load_checks(db: Database, to_queue_time: TimeMap | None = None) -> Checks:
    """Re-checks (``triage_history`` source=recheck, ``remeasure`` actions), staff actions, call/seen times."""
    conv: TimeMap = to_queue_time or (lambda t: t)
    checks = Checks()
    with db.sessions() as s:
        for a in s.scalars(select(ActionRow)):
            ts = conv(a.ts)
            checks.actions[a.visit_id].append(ts)
            if a.action == "remeasure":
                checks.rechecks[a.visit_id].append(ts)
            if a.action in ("call", "seen"):
                checks.ended[a.visit_id] = min(ts, checks.ended.get(a.visit_id, ts))
        try:
            rows = s.execute(text("SELECT visit_id, created_at FROM triage_history WHERE source = 'recheck'"))
            for vid, created in rows:
                ts = created if isinstance(created, datetime) else datetime.fromisoformat(str(created))
                checks.rechecks[str(vid)].append(conv(ts))
        except OperationalError:  # triage_history arrives with the scaffold
            log.debug("triage_history not present; only remeasure actions count as re-checks")
    return checks


def due_rechecks(
    db: Database,
    items: Sequence[QueueItem],
    now: datetime,
    cfg: Settings,
    to_queue_time: TimeMap | None = None,
) -> list[DueRecheck]:
    """Waiting patients due for a vitals re-check (``items`` from ``list_queue``; ``now`` = queue clock)."""
    return due_from_checks(items, now, cfg, load_checks(db, to_queue_time))


def compliance(
    db: Database, day: date, now: datetime, cfg: Settings, to_queue_time: TimeMap | None = None
) -> Compliance:
    """Re-check compliance for ``day`` over every queued visit of that day, seen ones included."""
    with db.sessions() as s:
        items = [to_item(r, cfg.policy, now) for r in s.scalars(select(QueueItemRow))]
    return compliance_from_checks(items, day, now, cfg, load_checks(db, to_queue_time))


__all__ = [
    "Compliance",
    "DueRecheck",
    "compliance",
    "due_from_checks",
    "due_rechecks",
    "load_checks",
    "reassess_config",
]
