"""Live OPD queue and the override policy (Part A spec, "DB and audit"; primer Section 2 target times).

Every triage enters (or refreshes) the queue; every nurse/doctor action is stored and audited in the same
transaction. Override policy (``policy.yaml``): anyone may make a case MORE urgent; making it less urgent
needs ``role == deescalation_requires_role`` (doctor) and a reason; overrides need a reason when
``override_requires_reason``. Queue order: lane rank (1, ABSTAIN "nurse now" = 1.5, 2, 3, 4, 5), then
overdue items first within a level, then arrival time.

Feature packs (docs/specs/features/00-OVERALL-SPEC.md Section 4.1): ``call`` (called to a room) and
``seen`` (consult done) change the status only, never the level; seen items leave ``list_queue``. A
re-triage of a visit already queued keeps the more urgent of the new pipeline level and the current
level, so a re-check can make a case more urgent but never quietly less urgent (that stays a doctor
override).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Literal, cast

from pydantic import BaseModel
from sqlalchemy import delete, func, select

from nexus.audit import append_entry
from nexus.config import PolicyConfig, Settings
from nexus.contracts import LevelOrAbstain, TriageResult
from nexus.db import Database
from nexus.db.models import ActionRow, QueueItemRow, TriageResultRow
from nexus.decide import ABSTAIN, URGENCY_ORDER

ActionName = Literal["accept", "escalate", "override", "remeasure", "call", "seen"]
Role = Literal["nurse", "doctor"]
LANE_RANK = {"1": 1.0, ABSTAIN: 1.5, "2": 2.0, "3": 3.0, "4": 4.0, "5": 5.0}
_STATUS = {
    "accept": "accepted", "escalate": "escalated", "override": "overridden", "remeasure": "remeasure",
    "call": "called", "seen": "seen",
}  # fmt: skip
SEEN = "seen"


class QueueError(Exception):
    """A rejected queue operation; ``status`` is the HTTP status the API returns."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass(frozen=True)
class Actor:
    role: str
    config_hash: str
    manifest_version: str


class QueueItem(BaseModel):
    visit_id: str
    level: LevelOrAbstain
    triaged_level: LevelOrAbstain
    department: str
    red_flags: list[str]
    arrival_ts: datetime
    waited_min: float
    status: str
    overdue: bool
    lane: Literal["nurse_now", "main"]


def _as_level(value: str) -> LevelOrAbstain:
    return ABSTAIN if value == ABSTAIN else cast(LevelOrAbstain, int(value))


def to_item(row: QueueItemRow, policy: PolicyConfig, now: datetime) -> QueueItem:
    waited = max((now - row.arrival_ts).total_seconds() / 60.0, 0.0)
    target = policy.queue_target_minutes.get(row.level)
    return QueueItem(
        visit_id=row.visit_id,
        level=_as_level(row.level),
        triaged_level=_as_level(row.triaged_level),
        department=row.department,
        red_flags=[f for f in row.red_flags.split(";") if f],
        arrival_ts=row.arrival_ts,
        waited_min=round(waited, 1),
        status=row.status,
        overdue=target is not None and waited > target,
        lane="nurse_now" if row.level == ABSTAIN else "main",
    )


def list_queue(db: Database, policy: PolicyConfig, now: datetime) -> list[QueueItem]:
    """Queue items still waiting for a doctor (not ``seen``), in priority order."""
    with db.sessions() as s:
        rows = s.scalars(select(QueueItemRow).where(QueueItemRow.status != SEEN))
        items = [to_item(r, policy, now) for r in rows]
    return sorted(items, key=lambda i: (LANE_RANK[str(i.level)], not i.overdue, i.arrival_ts))


def record_triage(db: Database, result: TriageResult, arrival_ts: datetime, actor: Actor) -> QueueItemRow:
    """Insert or refresh the queue item for a triaged visit and audit it.

    A re-triage of a queued visit keeps the more urgent of the new pipeline level and the current level
    (which may come from a nurse escalation) and says which in the audit reason.
    """
    level, now = str(result.level), datetime.now()
    flags = list(result.red_flags)
    reason = result.decision.reason
    with db.write_lock, db.sessions() as s, s.begin():
        row = s.get(QueueItemRow, result.visit_id)
        before = row.level if row else ""
        kept = level
        if row is None:
            row = QueueItemRow(visit_id=result.visit_id, arrival_ts=arrival_ts)
            s.add(row)
            row.department = result.department
        elif _urgency(before) < _urgency(level):
            kept = before  # the current level is more urgent: keep it (and its department)
            flags += [f for f in row.red_flags.split(";") if f and f not in flags]
            reason = f"re-triage: pipeline says {level}, kept current {before} (more urgent). {reason}"
        else:
            row.department = result.department
            reason = f"re-triage: pipeline says {level}, current was {before}; using {level}. {reason}"
        row.level, row.triaged_level, row.status, row.updated_at = kept, level, "waiting", now
        row.red_flags = ";".join(flags)
        s.merge(
            TriageResultRow(visit_id=result.visit_id, result_json=result.model_dump_json(), created_at=now)
        )
        append_entry(
            s, action="triage", actor_role=actor.role, visit_id=result.visit_id, before_level=before,
            after_level=kept, reason=reason[:1000], config_hash=actor.config_hash,
            manifest_version=actor.manifest_version,
        )  # fmt: skip
    return row


def _urgency(level: str) -> int:
    return URGENCY_ORDER.index(level)


def _escalated(current: str) -> str:
    if current == ABSTAIN:
        return "1"
    return str(max(int(current) - 1, 1))


def check_level_change(
    before: str, after: str, action: ActionName, role: str, reason: str, policy: PolicyConfig
) -> None:
    """Raise ``QueueError`` unless the override policy allows ``before`` -> ``after``."""
    if after == before:
        raise QueueError(422, f"level is already {after}")
    if _urgency(after) > _urgency(before):  # less urgent
        if action == "escalate":
            raise QueueError(422, "escalate must make the case more urgent")
        if role != policy.deescalation_requires_role:
            raise QueueError(403, f"only a {policy.deescalation_requires_role} can make a case less urgent")
        if not reason.strip():
            raise QueueError(403, "making a case less urgent needs a reason")
    if action == "override" and policy.override_requires_reason and not reason.strip():
        raise QueueError(422, "an override needs a reason")


def _department_for(level: str, row: QueueItemRow, cfg: Settings) -> str:
    dc = cfg.departments
    if level == ABSTAIN:
        return ""
    if level in ("1", "2"):
        return dc.emergency_department
    keep = row.department and row.department != dc.emergency_department
    return row.department if keep else dc.default_department


def apply_action(
    db: Database,
    visit_id: str,
    action: ActionName,
    new_level: LevelOrAbstain | None,
    reason: str,
    actor: Actor,
    cfg: Settings,
) -> QueueItemRow:
    """Apply a nurse/doctor action under the override policy; store it and audit it."""
    with db.write_lock, db.sessions() as s, s.begin():
        row = s.get(QueueItemRow, visit_id)
        if row is None:
            raise QueueError(404, f"{visit_id} is not in the queue")
        before = row.level
        after = before
        if action in ("escalate", "override"):
            if action == "override" and new_level is None:
                raise QueueError(422, "override needs new_level")
            after = str(new_level) if new_level is not None else _escalated(before)
            check_level_change(before, after, action, actor.role, reason, cfg.policy)
            row.department = _department_for(after, row, cfg)
        row.level, row.status, row.updated_at = after, _STATUS[action], datetime.now()
        s.add(ActionRow(visit_id=visit_id, action=action, actor_role=actor.role, before_level=before,
                        after_level=after, reason=reason, ts=row.updated_at))  # fmt: skip
        append_entry(
            s, action=action, actor_role=actor.role, visit_id=visit_id, before_level=before, after_level=after,
            reason=reason, config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip
    return row


def get_result(db: Database, visit_id: str) -> TriageResult | None:
    """The stored ``TriageResult`` of a queued visit (None when it was never triaged here)."""
    with db.sessions() as s:
        row = s.get(TriageResultRow, visit_id)
    return TriageResult.model_validate_json(row.result_json) if row else None


def clear_queue(
    db: Database, policy: PolicyConfig, now: datetime, actor: Actor, reason: str
) -> list[QueueItem]:
    """Empty the queue (e.g. before a replay); returns the removed items. Audited as one entry."""
    with db.write_lock, db.sessions() as s, s.begin():
        removed = [to_item(r, policy, now) for r in s.scalars(select(QueueItemRow))]
        s.execute(delete(QueueItemRow))
        s.execute(delete(TriageResultRow))
        append_entry(
            s, action="queue_clear", actor_role=actor.role, reason=f"{reason} ({len(removed)} items removed)",
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip
    return removed


def latest_arrival(db: Database) -> datetime | None:
    """Arrival time of the newest queued visit, or None for an empty queue."""
    with db.sessions() as s:
        latest: datetime | None = s.scalar(select(func.max(QueueItemRow.arrival_ts)))
        return latest


def get_item(db: Database, visit_id: str, policy: PolicyConfig, now: datetime) -> QueueItem | None:
    """One queue item, or None."""
    with db.sessions() as s:
        row = s.get(QueueItemRow, visit_id)
        return to_item(row, policy, now) if row else None
