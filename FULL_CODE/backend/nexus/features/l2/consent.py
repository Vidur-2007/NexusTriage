"""F43 consent: "Patient agreed to digital triage support", ticked on the kiosk or the console.

Stored as ``feature_records(kind=consent)`` and audited (``consent``). Recorded, not enforced: a patient who
does not agree is still triaged, on paper if need be. The latest record for a visit is the one that counts.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from nexus.audit import append_entry
from nexus.db import Database
from nexus.db.queue import Actor
from nexus.db.records import add_record, list_records

KIND = "consent"
Source = Literal["console", "kiosk"]


class ConsentRecord(BaseModel):
    visit_id: str
    given: bool
    source: str
    role: str
    at: datetime
    kiosk_code: str = ""


def record_consent(
    db: Database, visit_id: str, given: bool, source: Source, actor: Actor, kiosk_code: str = ""
) -> ConsentRecord:
    """Store and audit a consent answer (``visit_id`` is empty for a kiosk draft not yet triaged)."""
    rec = add_record(
        db,
        KIND,
        {"given": given, "source": source, "role": actor.role, "kiosk_code": kiosk_code},
        visit_id=visit_id,
    )
    where = f"{kiosk_code} (kiosk)" if source == "kiosk" else "console"
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action="consent", actor_role=actor.role, visit_id=visit_id,
            reason=f"{where}: digital triage support {'agreed' if given else 'not agreed'}",
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip
    return ConsentRecord(
        visit_id=visit_id,
        given=given,
        source=source,
        role=actor.role,
        at=rec.created_at,
        kiosk_code=kiosk_code,
    )


def latest_consent(db: Database, visit_id: str) -> ConsentRecord | None:
    """The visit's latest consent answer, or None."""
    recs = list_records(db, KIND, visit_id=visit_id)
    if not recs:
        return None
    r = recs[-1]
    return ConsentRecord(visit_id=visit_id, given=bool(r.payload["given"]), source=str(r.payload["source"]),
                         role=str(r.payload.get("role", "")), at=r.created_at, kiosk_code=str(r.payload.get("kiosk_code", "")))  # fmt: skip


__all__ = ["KIND", "ConsentRecord", "latest_consent", "record_consent"]
