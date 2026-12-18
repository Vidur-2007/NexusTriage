"""SQLAlchemy 2 tables: ``queue_items``, ``actions``, ``audit_log`` (Part A spec, "DB and audit") and
``triage_results`` (the full latest ``TriageResult`` per queued visit, for the printable slip).

Feature-pack tables (docs/specs/features/00-OVERALL-SPEC.md Section 4.1): ``intake_records``,
``triage_history``, ``alerts``, ``tokens`` and the generic ``feature_records``. They are new tables only;
``create_all`` adds them to an existing ``nexus.db`` without altering the tables above.
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, Integer, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class QueueItemRow(Base):
    """One patient in the live OPD queue."""

    __tablename__ = "queue_items"

    visit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    level: Mapped[str] = mapped_column(String(8))  # "1".."5" or "ABSTAIN" (current, after nurse actions)
    triaged_level: Mapped[str] = mapped_column(String(8))  # what the pipeline said
    department: Mapped[str] = mapped_column(String(64), default="")
    red_flags: Mapped[str] = mapped_column(String(512), default="")  # ";"-joined
    arrival_ts: Mapped[datetime]
    status: Mapped[str] = mapped_column(String(16), default="waiting")
    updated_at: Mapped[datetime]


class ActionRow(Base):
    """A nurse/doctor action on a queue item (accept, escalate, override, remeasure)."""

    __tablename__ = "actions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    visit_id: Mapped[str] = mapped_column(String(64), index=True)
    action: Mapped[str] = mapped_column(String(16))
    actor_role: Mapped[str] = mapped_column(String(16))
    before_level: Mapped[str] = mapped_column(String(8))
    after_level: Mapped[str] = mapped_column(String(8))
    reason: Mapped[str] = mapped_column(String(1000), default="")
    ts: Mapped[datetime]


class AuditRow(Base):
    """Tamper-evident audit entry: ``hash = sha256(prev_hash + canonical_json(entry))``."""

    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ts: Mapped[str] = mapped_column(String(40))  # ISO-8601 UTC, stored as text so the hash is stable
    visit_id: Mapped[str] = mapped_column(String(64), default="")
    actor_role: Mapped[str] = mapped_column(String(16))
    action: Mapped[str] = mapped_column(String(32))
    before_level: Mapped[str] = mapped_column(String(8), default="")
    after_level: Mapped[str] = mapped_column(String(8), default="")
    reason: Mapped[str] = mapped_column(String(1000), default="")
    config_hash: Mapped[str] = mapped_column(String(32))
    manifest_version: Mapped[str] = mapped_column(String(64))
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)


class TriageResultRow(Base):
    """The latest full ``TriageResult`` (JSON) of a queued visit."""

    __tablename__ = "triage_results"

    visit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    result_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]


class IntakeRecordRow(Base):
    """The full ``IntakeRecord`` (JSON) of every triaged visit; latest form wins (upsert)."""

    __tablename__ = "intake_records"

    visit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    record_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]


class TriageHistoryRow(Base):
    """Every triage of a visit, not just the latest (``source``: console, replay, recheck, followup, batch)."""

    __tablename__ = "triage_history"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    visit_id: Mapped[str] = mapped_column(String(64), index=True)
    result_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime]
    source: Mapped[str] = mapped_column(String(16), default="console")


class AlertRow(Base):
    """An emergency alert (F1): raised on triage, acknowledged by staff or escalated when overdue."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    visit_id: Mapped[str] = mapped_column(String(64), index=True)
    level: Mapped[str] = mapped_column(String(8))
    severity: Mapped[str] = mapped_column(String(16))
    raised_at: Mapped[datetime]
    acked_at: Mapped[datetime | None] = mapped_column(default=None)
    acked_role: Mapped[str] = mapped_column(String(16), default="")
    escalated_at: Mapped[datetime | None] = mapped_column(default=None)
    status: Mapped[str] = mapped_column(String(16), default="open")
    simulated: Mapped[bool] = mapped_column(Boolean, default=False)


class TokenRow(Base):
    """A visit's OPD token (F6): number for the day, room it was called to, missed calls."""

    __tablename__ = "tokens"

    visit_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    opd_date: Mapped[str] = mapped_column(String(10), index=True)  # YYYY-MM-DD
    token_no: Mapped[int] = mapped_column(Integer)
    room: Mapped[str] = mapped_column(String(32), default="")
    called_at: Mapped[datetime | None] = mapped_column(default=None)
    missed_count: Mapped[int] = mapped_column(Integer, default=0)


class FeatureRecordRow(Base):
    """One generic row for light features (kiosk drafts, notes, referrals, tasks, feedback, ...) by ``kind``."""

    __tablename__ = "feature_records"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(32), index=True)
    visit_id: Mapped[str] = mapped_column(String(64), index=True, default="")
    status: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[datetime]
    updated_at: Mapped[datetime]
    payload_json: Mapped[str] = mapped_column(Text, default="{}")
