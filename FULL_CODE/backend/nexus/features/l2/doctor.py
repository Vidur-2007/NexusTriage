"""Doctor view (F17): the patient called to a room, the room's consults today, consult notes.

The doctor sees what the nurse saw: the stored triage result's reasons, rule hits (primer Section 3 floors)
and cleaned vitals (primer Section 7), plus the complaint from the stored intake form. Consult minutes are
measured from real clicks (call -> seen, wall clock), never simulated. The roster (doctor names per room)
and breaks are simulated: the brief gives two doctors, not names or rooms.

A consult note is stored as ``feature_records(kind=consult_note)``; the audit entry carries only its
length ("consult note saved, 214 chars"), never the text.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.audit import append_entry
from nexus.config import Settings
from nexus.contracts import IntakeRecord, RuleHit, TriageResult
from nexus.db import Database
from nexus.db.models import QueueItemRow, TokenRow
from nexus.db.queue import Actor, QueueError, QueueItem, get_result, to_item
from nexus.db.records import FeatureRecord, add_record, list_records
from nexus.features.l2._config import feature_config
from nexus.features.l2.tokens import CONSULT_KIND, open_consults, tokens_config

NOTE_KIND = "consult_note"
NOTE_ACTION = "doctor_note"


class RosterEntry(BaseModel):
    room: str
    name: str


class DoctorConfig(BaseModel):
    enabled: bool = True
    roster: list[RosterEntry] = Field(default_factory=list)
    breaks: list[dict[str, Any]] = Field(default_factory=list)
    note_max_chars: int = 4000
    note_required: list[str] = Field(default_factory=lambda: ["complaint", "findings", "plan"])
    required_checks: list[str] = Field(default_factory=lambda: ["identity_checked"])


class NoteTemplate(BaseModel):
    """F49 SOAP-style consult note."""

    complaint: str = Field(default="", max_length=1000)
    findings: str = Field(default="", max_length=1500)
    plan: str = Field(default="", max_length=1500)
    follow_up: str = Field(default="", max_length=500)


class ConsultChecks(BaseModel):
    identity_checked: bool = Field(default=False, description="Identity checked (token and age)")
    handover_read: bool = False


def template_text(t: NoteTemplate) -> str:
    """The template as one note text (what the consult note stores and shows)."""
    parts = [
        ("Complaint", t.complaint),
        ("Findings", t.findings),
        ("Plan", t.plan),
        ("Follow-up", t.follow_up),
    ]
    return "\n".join(f"{label}: {value.strip()}" for label, value in parts if value.strip())


def check_template(t: NoteTemplate, checks: ConsultChecks, cfg: Settings) -> None:
    """Raise ``QueueError`` 422 naming the missing required fields and ticks (``doctor.yaml``)."""
    dc = doctor_config(cfg)
    missing = [f for f in dc.note_required if not str(getattr(t, f, "")).strip()]
    unticked = [c for c in dc.required_checks if not getattr(checks, c, False)]
    if missing or unticked:
        raise QueueError(
            422,
            "before Seen: " + ", ".join([*(f"fill {m}" for m in missing), *(f"tick {u}" for u in unticked)]),
        )


class VitalLine(BaseModel):
    name: str
    value: float | None
    state: str
    note: str = ""


class ConsultNote(BaseModel):
    id: int
    created_at: datetime
    role: str
    text: str


class CurrentPatient(BaseModel):
    """The patient in a room's consult: queue item, token and what the nurse's triage recorded."""

    item: QueueItem
    token: int
    called_at: datetime | None = Field(description="queue clock time of the call")
    called_wall: datetime = Field(description="wall-clock time of the call (consult minutes start here)")
    complaint: str = Field(description="from the stored intake form; empty when none was stored")
    age: int | None = None
    sex: str = ""
    reasons: list[str] = Field(description="the stored result's reasons (handover fallback)")
    rule_hits: list[RuleHit]
    vitals: list[VitalLine]
    notes: list[ConsultNote]


class ConsultEntry(BaseModel):
    """One consult of the room today: call -> seen, measured on the wall clock (real clicks)."""

    visit_id: str
    token: int
    level: str = Field(description="level now (after any override); empty if the visit left the queue table")
    called_wall: datetime
    seen_wall: datetime | None
    minutes: float | None = Field(description="call -> seen; None while the consult is open")
    status: str = Field(description="open | done | missed (not present, F31)")


def doctor_config(cfg: Settings) -> DoctorConfig:
    """``config/features/doctor.yaml`` (simulated roster)."""
    return DoctorConfig.model_validate(feature_config(cfg, "doctor", {}))


def doctor_for(room: str, cfg: Settings) -> str:
    """The simulated doctor name for a room (empty when the roster has none)."""
    return next((d.name for d in doctor_config(cfg).roster if d.room == room), "")


def check_room(room: str, cfg: Settings) -> None:
    """Raise ``QueueError`` 422 unless ``room`` is one of ``tokens.yaml`` rooms."""
    rooms = tokens_config(cfg).rooms
    if room not in rooms:
        raise QueueError(422, f"unknown room {room!r}; rooms are {', '.join(rooms)}")


def _vitals(result: TriageResult | None) -> list[VitalLine]:
    if result is None:
        return []
    return [
        VitalLine(name=name, value=r.value, state=str(r.state), note=r.note)
        for name, r in result.vitals.readings.items()
    ]


def _reasons(result: TriageResult | None) -> list[str]:
    if result is None:
        return []
    if result.explanation is not None and result.explanation.reasons:
        return list(result.explanation.reasons)
    return [h.reason for h in result.rule_floor.hits] + [result.decision.reason]


def notes_for(db: Database, visit_id: str) -> list[ConsultNote]:
    """Consult notes of a visit, oldest first."""
    return [
        ConsultNote(id=r.id, created_at=r.created_at, role=str(r.payload.get("role", "")),
                    text=str(r.payload.get("text", "")))
        for r in list_records(db, NOTE_KIND, visit_id=visit_id)
    ]  # fmt: skip


def current_patient(
    db: Database,
    room: str,
    now: datetime,
    cfg: Settings,
    intake_for: Callable[[str], IntakeRecord | None] = lambda _vid: None,
) -> CurrentPatient | None:
    """The latest open consult in ``room`` (called there, not yet seen), or None.

    ``intake_for`` reads the stored intake form (``nexus.api.events.get_intake``) for the complaint.
    """
    check_room(room, cfg)
    here = [r for r in open_consults(db).values() if r.payload.get("room") == room]
    if not here:
        return None
    rec = max(here, key=lambda r: r.id)
    intake = intake_for(rec.visit_id)
    with db.sessions() as s:
        row = s.get(QueueItemRow, rec.visit_id)
        token = s.get(TokenRow, rec.visit_id)
        if row is None or token is None:
            return None
        item = to_item(row, cfg.policy, now)
        called_at = token.called_at
        number = token.token_no
    result = get_result(db, rec.visit_id)
    return CurrentPatient(
        item=item, token=number, called_at=called_at,
        called_wall=datetime.fromisoformat(str(rec.payload["called_wall"])),
        complaint=(intake.chief_complaint or "") if intake else "",
        age=intake.age_years if intake else None, sex=str(intake.sex) if intake else "",
        reasons=_reasons(result), rule_hits=list(result.rule_floor.hits) if result else [],
        vitals=_vitals(result), notes=notes_for(db, rec.visit_id),
    )  # fmt: skip


def consults_today(db: Database, room: str, cfg: Settings, today: datetime) -> list[ConsultEntry]:
    """The room's consults started since midnight (wall clock), newest first."""
    check_room(room, cfg)
    midnight = today.replace(hour=0, minute=0, second=0, microsecond=0)
    records = [r for r in list_records(db, CONSULT_KIND, since=midnight) if r.payload.get("room") == room]
    with db.sessions() as s:
        levels = dict(
            s.execute(
                select(QueueItemRow.visit_id, QueueItemRow.level).where(
                    QueueItemRow.visit_id.in_([r.visit_id for r in records])
                )
            ).all()
        )
    return [_entry(r, levels) for r in reversed(records)]


def _entry(r: FeatureRecord, levels: dict[str, str]) -> ConsultEntry:
    seen, minutes = r.payload.get("seen_wall"), r.payload.get("minutes")
    return ConsultEntry(
        visit_id=r.visit_id, token=int(r.payload.get("token", 0)), level=str(levels.get(r.visit_id, "")),
        called_wall=datetime.fromisoformat(str(r.payload["called_wall"])),
        seen_wall=datetime.fromisoformat(str(seen)) if seen else None,
        minutes=float(minutes) if minutes is not None else None,
        status=r.status if r.status in ("done", "missed") else "open",
    )  # fmt: skip


def save_note(
    db: Database, visit_id: str, text: str, actor: Actor, cfg: Settings, extra: dict[str, Any] | None = None
) -> ConsultNote:
    """Store a consult note and audit it as ``doctor_note`` with its length only (never the text).

    Raises ``QueueError`` 404 for a visit never queued here and 422 for an empty or too long note.
    """
    text = text.strip()
    limit = doctor_config(cfg).note_max_chars
    if not text:
        raise QueueError(422, "the note is empty")
    if len(text) > limit:
        raise QueueError(422, f"the note is {len(text)} characters; the limit is {limit}")
    with db.sessions() as s:
        if s.get(QueueItemRow, visit_id) is None:
            raise QueueError(404, f"{visit_id} is not in the queue")
    rec = add_record(
        db,
        NOTE_KIND,
        {"text": text, "role": actor.role, "chars": len(text), **(extra or {})},
        visit_id=visit_id,
    )
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action=NOTE_ACTION, actor_role=actor.role, visit_id=visit_id,
            reason=f"consult note saved, {len(text)} chars",
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip
    return ConsultNote(id=rec.id, created_at=rec.created_at, role=actor.role, text=text)


__all__ = [
    "NOTE_ACTION",
    "NOTE_KIND",
    "ConsultChecks",
    "ConsultEntry",
    "ConsultNote",
    "CurrentPatient",
    "DoctorConfig",
    "NoteTemplate",
    "RosterEntry",
    "VitalLine",
    "audit_checks",
    "check_room",
    "check_template",
    "consults_today",
    "current_patient",
    "doctor_config",
    "doctor_for",
    "notes_for",
    "save_note",
    "template_text",
]


def _yes(value: bool) -> str:
    return "yes" if value else "no"


def audit_checks(db: Database, visit_id: str, checks: ConsultChecks, actor: Actor) -> None:
    """F49: audit the identity and handover ticks (``consult_checks``)."""
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action="consult_checks", actor_role=actor.role, visit_id=visit_id,
            reason=f"identity checked: {_yes(checks.identity_checked)}; handover read: {_yes(checks.handover_read)}",
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip
