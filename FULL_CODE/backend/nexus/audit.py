"""Tamper-evident audit log: a SHA-256 hash chain over every triage, nurse action and config reload.

Each entry is ``{ts, visit_id, actor_role, action, before_level, after_level, reason, config_hash,
manifest_version, prev_hash}`` and ``hash = sha256(prev_hash + canonical_json(entry))``; the first
entry's ``prev_hash`` is 64 zeros. Changing, inserting or deleting any stored row breaks
``verify_chain`` from that row on. Callers hold ``Database.write_lock`` while appending.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from nexus.db.models import AuditRow

GENESIS_HASH = "0" * 64
HASHED_FIELDS = (
    "ts", "visit_id", "actor_role", "action", "before_level", "after_level", "reason",
    "config_hash", "manifest_version", "prev_hash",
)  # fmt: skip


def canonical_json(entry: dict[str, str]) -> str:
    """Sorted keys, no whitespace, UTF-8 kept: the same entry always serialises identically."""
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_hash(entry: dict[str, str]) -> str:
    return hashlib.sha256((entry["prev_hash"] + canonical_json(entry)).encode("utf-8")).hexdigest()


def entry_of(row: AuditRow) -> dict[str, str]:
    """The hashed fields of a stored row."""
    return {name: str(getattr(row, name)) for name in HASHED_FIELDS}


def append_entry(
    session: Session,
    *,
    action: str,
    actor_role: str,
    config_hash: str,
    manifest_version: str,
    visit_id: str = "",
    before_level: str = "",
    after_level: str = "",
    reason: str = "",
) -> AuditRow:
    """Add one entry at the end of the chain (inside the caller's transaction)."""
    last = session.scalars(select(AuditRow).order_by(AuditRow.id.desc()).limit(1)).first()
    entry = {
        "ts": datetime.now(UTC).isoformat(timespec="microseconds"),
        "visit_id": visit_id,
        "actor_role": actor_role,
        "action": action,
        "before_level": before_level,
        "after_level": after_level,
        "reason": reason,
        "config_hash": config_hash,
        "manifest_version": manifest_version,
        "prev_hash": last.hash if last else GENESIS_HASH,
    }
    row = AuditRow(**entry, hash=compute_hash(entry))
    session.add(row)
    session.flush()
    return row


def verify_chain(rows: Sequence[AuditRow]) -> bool:
    """True when every row links to the previous one and its hash matches its content."""
    prev = GENESIS_HASH
    for row in sorted(rows, key=lambda r: r.id):
        entry = entry_of(row)
        if row.prev_hash != prev or compute_hash(entry) != row.hash:
            return False
        prev = row.hash
    return True
