"""Retention: delete queue and feature records older than N days (L3 spec F39; catalogue 398).

Never deletes audit rows: the audit log is append-only and hash-chained (each entry's hash covers the
previous one), so removing old entries would break ``verify_chain`` for every later entry. The purge
itself is appended to the audit log (action ``purge``) with the counts it removed.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select

from nexus.audit import append_entry
from nexus.db import Database
from nexus.db.models import (
    ActionRow,
    AlertRow,
    FeatureRecordRow,
    IntakeRecordRow,
    QueueItemRow,
    TokenRow,
    TriageHistoryRow,
)

# (table name, model, timestamp column) — every table that holds patient or feature data, never audit_log
TABLES: list[tuple[str, Any, Any]] = [
    ("queue_items", QueueItemRow, QueueItemRow.updated_at),
    ("actions", ActionRow, ActionRow.ts),
    ("triage_history", TriageHistoryRow, TriageHistoryRow.created_at),
    ("intake_records", IntakeRecordRow, IntakeRecordRow.created_at),
    ("alerts", AlertRow, AlertRow.raised_at),
    ("feature_records", FeatureRecordRow, FeatureRecordRow.updated_at),
]


def purge(db: Database, older_than_days: int, *, now: datetime | None = None, dry_run: bool = False,
          config_hash: str = "", manifest_version: str = "") -> dict[str, int]:  # fmt: skip
    """Delete rows older than the cutoff from every non-audit table; return the count per table."""
    if older_than_days < 1:
        raise ValueError("older_than_days must be at least 1")
    cutoff = (now or datetime.now()) - timedelta(days=older_than_days)
    counts: dict[str, int] = {}
    with db.write_lock, db.sessions() as s, s.begin():
        for name, model, col in TABLES:
            counts[name] = int(s.scalar(select(func.count()).select_from(model).where(col < cutoff)) or 0)
            if not dry_run and counts[name]:
                s.execute(delete(model).where(col < cutoff))
        day = cutoff.date().isoformat()
        counts["tokens"] = int(
            s.scalar(select(func.count()).select_from(TokenRow).where(TokenRow.opd_date < day)) or 0
        )
        if not dry_run and counts["tokens"]:
            s.execute(delete(TokenRow).where(TokenRow.opd_date < day))
        if not dry_run:
            summary = ", ".join(f"{k} {v}" for k, v in counts.items() if v) or "nothing"
            append_entry(s, action="purge", actor_role="system", config_hash=config_hash, manifest_version=manifest_version,
                         reason=f"older than {older_than_days} days (before {cutoff:%Y-%m-%d %H:%M}): {summary}")  # fmt: skip
    return counts


__all__ = ["TABLES", "purge"]
