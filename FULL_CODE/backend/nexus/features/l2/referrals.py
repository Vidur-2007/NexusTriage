"""Internal referral board (F32): referrals between the 13 departments, with a transfer checklist.

A referral is ``feature_records(kind=referral)`` with status ``sent -> acknowledged -> completed`` or
``rejected`` (from sent or acknowledged, with a reason). "Patient sent" is ``completed`` and needs every
item of the transfer checklist (``referrals.yaml``). Every change is audited (``referral_<status>``). The
note starts from L1's handover summary (falling back to the stored triage reasons while L1's endpoint is
not merged) plus "Reason for referral". In a demo the receiving department is a teammate: simulated.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta
from typing import Any, Literal

from pydantic import BaseModel, Field

from nexus.audit import append_entry
from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import QueueItemRow
from nexus.db.queue import Actor, QueueError
from nexus.db.records import FeatureRecord, add_record, get_record, list_records, update_record
from nexus.features.l2._config import feature_config

KIND = "referral"
Status = Literal["sent", "acknowledged", "completed", "rejected"]
NEXT: dict[str, tuple[str, ...]] = {
    "sent": ("acknowledged", "rejected"),
    "acknowledged": ("completed", "rejected"),
    "completed": (),
    "rejected": (),
}
_lock = threading.Lock()


class ReferralsConfig(BaseModel):
    enabled: bool = True
    ack_warn_min: float = 15
    urgencies: list[str] = Field(default_factory=lambda: ["routine", "urgent", "immediate"])
    checklist: list[str] = Field(
        default_factory=lambda: ["identity_checked", "handover_given", "escort_arranged"]
    )
    receiving_simulated: bool = True
    handover_fallback_reasons: int = 3


class ReferralIn(BaseModel):
    visit_id: str
    to_department: str
    urgency: str = "routine"
    reason: str = Field(min_length=1, max_length=300)
    note: str | None = Field(default=None, max_length=2000, description="edited note; prefilled when omitted")
    role: Literal["nurse", "doctor"] | None = None


class StatusIn(BaseModel):
    status: Status
    reason: str = Field(default="", max_length=300, description="required for rejected")
    checklist: dict[str, bool] = Field(default_factory=dict, description="required (all true) for completed")
    role: Literal["nurse", "doctor"] | None = None


class HistoryEntry(BaseModel):
    status: str
    at: datetime
    role: str
    reason: str = ""


class Referral(BaseModel):
    id: int
    visit_id: str
    token: int | None
    from_department: str
    to_department: str
    urgency: str
    reason: str
    note: str
    status: str
    created_at: datetime
    updated_at: datetime
    age_min: float = Field(description="minutes since it was sent (wall clock)")
    ack_overdue: bool = Field(description="still sent after ack_warn_min")
    checklist: dict[str, bool]
    history: list[HistoryEntry]
    simulated: bool = Field(description="the receiving department is a teammate in the demo")


def referrals_config(cfg: Settings) -> ReferralsConfig:
    """``config/features/referrals.yaml``."""
    return ReferralsConfig.model_validate(feature_config(cfg, "referrals", {}))


def departments(cfg: Settings) -> list[str]:
    """The 13 departments (``config/departments.yaml``, the pack's departments.csv)."""
    return list(cfg.departments.departments)


def prefill_note(handover_lines: list[str] | None, fallback: list[str], reason: str) -> str:
    """Handover lines (or the stored reasons), then "Reason for referral: ..."."""
    body = handover_lines if handover_lines else fallback
    return "\n".join([*body, f"Reason for referral: {reason.strip()}"]).strip()


def _audit(db: Database, actor: Actor, action: str, visit_id: str, reason: str) -> None:
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action=action, actor_role=actor.role, visit_id=visit_id, reason=reason,
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip


def _out(rec: FeatureRecord, cfg: Settings, now: datetime) -> Referral:
    p, rc = rec.payload, referrals_config(cfg)
    age = max((now - rec.created_at).total_seconds() / 60, 0.0)
    ticks = {k: bool(p.get("checklist", {}).get(k)) for k in rc.checklist}
    return Referral(
        id=rec.id, visit_id=rec.visit_id, token=p.get("token"), from_department=str(p.get("from_department", "")),
        to_department=str(p["to_department"]), urgency=str(p["urgency"]), reason=str(p["reason"]),
        note=str(p.get("note", "")), status=rec.status, created_at=rec.created_at, updated_at=rec.updated_at,
        age_min=round(age, 1), ack_overdue=rec.status == "sent" and age > rc.ack_warn_min, checklist=ticks,
        history=[HistoryEntry.model_validate(h) for h in p.get("history", [])], simulated=rc.receiving_simulated,
    )  # fmt: skip


def create_referral(
    db: Database, body: ReferralIn, note: str, token: int | None, actor: Actor, cfg: Settings
) -> Referral:
    """Store a referral (status ``sent``), audited. 404 unknown visit, 422 unknown department or urgency."""
    rc = referrals_config(cfg)
    if body.to_department not in departments(cfg):
        raise QueueError(422, f"unknown department {body.to_department!r}")
    if body.urgency not in rc.urgencies:
        raise QueueError(422, f"urgency must be one of {', '.join(rc.urgencies)}")
    with db.sessions() as s:
        row = s.get(QueueItemRow, body.visit_id)
        if row is None:
            raise QueueError(404, f"{body.visit_id} is not in the queue")
        from_dept = row.department
    now = datetime.now()
    payload: dict[str, Any] = {
        "to_department": body.to_department, "from_department": from_dept, "urgency": body.urgency,
        "reason": body.reason.strip(), "note": note, "token": token, "checklist": {},
        "history": [{"status": "sent", "at": now.isoformat(), "role": actor.role}],
    }  # fmt: skip
    rec = add_record(db, KIND, payload, visit_id=body.visit_id, status="sent")
    _audit(db, actor, "referral_sent", body.visit_id,
           f"{from_dept or '-'} -> {body.to_department} ({body.urgency}): {body.reason.strip()}")  # fmt: skip
    return _out(rec, cfg, now)


def change_status(db: Database, referral_id: int, body: StatusIn, actor: Actor, cfg: Settings) -> Referral:
    """Move a referral on (audited ``referral_<status>``).

    404 unknown id; 409 a transition the board does not allow; 422 a rejection without a reason or
    "Patient sent" (completed) before every checklist item is ticked.
    """
    rc = referrals_config(cfg)
    with _lock:
        rec = get_record(db, referral_id)
        if rec is None or rec.kind != KIND:
            raise QueueError(404, f"no referral {referral_id}")
        if body.status not in NEXT.get(rec.status, ()):
            raise QueueError(409, f"a {rec.status} referral cannot become {body.status}")
        if body.status == "rejected" and not body.reason.strip():
            raise QueueError(422, "a rejection needs a reason")
        missing = [k for k in rc.checklist if not body.checklist.get(k)]
        if body.status == "completed" and missing:
            raise QueueError(422, f"tick the transfer checklist first: {', '.join(missing)}")
        now = datetime.now()
        p = dict(rec.payload)
        entry = {
            "status": body.status,
            "at": now.isoformat(),
            "role": actor.role,
            "reason": body.reason.strip(),
        }
        p["history"] = [*p.get("history", []), entry]
        if body.status == "completed":
            p["checklist"] = dict.fromkeys(rc.checklist, True)
        done = update_record(db, referral_id, status=body.status, payload=p)
    if done is None:
        raise QueueError(404, f"no referral {referral_id}")
    extra = f": {body.reason.strip()}" if body.reason.strip() else ""
    _audit(
        db, actor, f"referral_{body.status}", rec.visit_id, f"#{referral_id} to {p['to_department']}{extra}"
    )
    return _out(done, cfg, now)


def list_referrals(
    db: Database,
    cfg: Settings,
    now: datetime,
    department: str | None = None,
    open_only: bool = False,
    since: datetime | None = None,
) -> list[Referral]:
    """Referrals, newest first, optionally for one receiving department or only sent/acknowledged."""
    out = [_out(r, cfg, now) for r in list_records(db, KIND, since=since)]
    if department:
        out = [r for r in out if r.to_department == department]
    if open_only:
        out = [r for r in out if r.status in ("sent", "acknowledged")]
    return sorted(out, key=lambda r: r.created_at, reverse=True)


def today_start(now: datetime) -> datetime:
    return now - timedelta(
        hours=now.hour, minutes=now.minute, seconds=now.second, microseconds=now.microsecond
    )


__all__ = [
    "KIND",
    "NEXT",
    "Referral",
    "ReferralIn",
    "ReferralsConfig",
    "StatusIn",
    "change_status",
    "create_referral",
    "departments",
    "list_referrals",
    "prefill_note",
    "referrals_config",
    "today_start",
]
