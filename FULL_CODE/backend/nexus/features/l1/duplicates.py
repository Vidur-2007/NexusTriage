"""F22 duplicate-registration detection (docs/specs/features/01-LAPTOP-1-SPEC.md F22).

The pack has no patient identity, so this is a heuristic and says so. ``find_duplicates(db, record, cfg)``
compares a newly triaged form with the forms of the visits still in the queue that arrived the same day
inside ``window_min``: same sex (``require_same_sex``), age within ``age_tolerance`` years and a
``difflib.SequenceMatcher`` ratio of the normalised complaints of at least ``min_text_similarity``. A match
is stored as a ``feature_records`` row (``kind=duplicate``, status ``open``) with both ids, the score and
the reasons. ``decide(...)`` records a nurse's or doctor's decision: "same patient" keeps the more urgent of
the two visits (the earlier one on a tie) and marks the other seen with the reason "duplicate of …";
"different" only closes the suspicion. Both are audited as ``duplicates_decide``.
"""

from __future__ import annotations

import unicodedata
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.audit import append_entry
from nexus.config import Settings
from nexus.contracts import IntakeRecord
from nexus.db import Database
from nexus.db.models import IntakeRecordRow, QueueItemRow
from nexus.db.queue import SEEN, Actor, apply_action
from nexus.db.records import FeatureRecord, add_record, get_record, list_records, update_record
from nexus.decide import URGENCY_ORDER

KIND = "duplicate"
Decision = Literal["same_patient", "different"]
Status = Literal["open", "same_patient", "different"]


class Duplicate(BaseModel):
    id: int
    visit_id: str = Field(description="the later registration")
    other_id: str = Field(description="the earlier registration it looks like")
    score: float = Field(description="complaint similarity, 0-1 (difflib ratio of the normalised text)")
    reasons: list[str]
    minutes_apart: float
    status: Status
    created_at: datetime
    decided_at: datetime | None = None
    decided_role: str = ""
    kept: str | None = Field(default=None, description="'same patient': the visit left in the queue")
    heuristic: bool = Field(default=True, description="no patient identity in the pack: a suggestion only")


class DuplicateError(Exception):
    """A rejected decision; ``status`` is the HTTP status the API returns."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


def normalise(text: str | None) -> str:
    """Lower case, punctuation removed, spaces collapsed; Devanagari/Telugu letters and vowel signs kept."""
    folded = unicodedata.normalize("NFKC", text or "").lower()
    kept = (c if unicodedata.category(c)[0] in "LNM" else " " for c in folded)  # letters, digits, vowel signs
    return " ".join("".join(kept).split())


def similarity(a: str | None, b: str | None) -> float:
    """``difflib.SequenceMatcher`` ratio of the two normalised complaints."""
    x, y = normalise(a), normalise(b)
    return SequenceMatcher(None, x, y, autojunk=False).ratio() if x and y else 0.0


def match(new: IntakeRecord, other: IntakeRecord, cfg: dict[str, Any]) -> tuple[float, list[str]] | None:
    """The score and reasons when ``other`` looks like the same patient as ``new``, else None."""
    if new.visit_id == other.visit_id or new.arrival_ts.date() != other.arrival_ts.date():
        return None
    minutes = abs((new.arrival_ts - other.arrival_ts).total_seconds()) / 60
    if minutes > float(cfg.get("window_min", 120)):
        return None
    if bool(cfg.get("require_same_sex", True)) and new.sex != other.sex:
        return None
    gap = abs(new.age - other.age)
    if gap > float(cfg.get("age_tolerance", 1)):
        return None
    shortest = min(len(normalise(new.chief_complaint)), len(normalise(other.chief_complaint)))
    if shortest < int(cfg.get("min_complaint_chars", 6)):
        return None
    score = round(similarity(new.chief_complaint, other.chief_complaint), 3)
    if score < float(cfg.get("min_text_similarity", 0.75)):
        return None
    reasons = [
        f"same sex ({new.sex})" if new.sex == other.sex else f"sex differs ({new.sex} / {other.sex})",
        f"age {other.age:g} and {new.age:g}" + (" (same)" if gap == 0 else f" (within {gap:g} y)"),
        f"complaint similarity {score:.2f}",
        f"arrived {minutes:.0f} min apart",
    ]
    return score, reasons


def _out(rec: FeatureRecord) -> Duplicate:
    p = rec.payload
    return Duplicate(
        id=rec.id, visit_id=rec.visit_id, other_id=p["other_id"], score=p["score"], reasons=p["reasons"],
        minutes_apart=p["minutes_apart"], status=rec.status, created_at=rec.created_at,
        decided_at=p.get("decided_at"), decided_role=p.get("decided_role", ""), kept=p.get("kept"),
    )  # fmt: skip


def list_duplicates(db: Database, status: str | None = None) -> list[Duplicate]:
    """Stored suspicions, newest first, optionally of one status."""
    return [_out(r) for r in reversed(list_records(db, KIND, status=status))]


def find_duplicates(db: Database, record: IntakeRecord, cfg: dict[str, Any]) -> list[Duplicate]:
    """Store and return the new suspicions for ``record`` (a pair is stored once, whichever comes first)."""
    with db.sessions() as s:
        rows = s.execute(
            select(IntakeRecordRow.record_json)
            .join(QueueItemRow, QueueItemRow.visit_id == IntakeRecordRow.visit_id)
            .where(QueueItemRow.status != SEEN, IntakeRecordRow.visit_id != record.visit_id)
        ).scalars().all()  # fmt: skip
    known = {frozenset((d.visit_id, d.other_id)) for d in list_duplicates(db)}
    found = []
    for raw in rows:
        other = IntakeRecord.model_validate_json(raw)
        if frozenset((record.visit_id, other.visit_id)) in known:
            continue
        hit = match(record, other, cfg)
        if hit is None:
            continue
        later, earlier = (record, other) if record.arrival_ts >= other.arrival_ts else (other, record)
        minutes = round(abs((record.arrival_ts - other.arrival_ts).total_seconds()) / 60, 1)
        payload = {"other_id": earlier.visit_id, "score": hit[0], "reasons": hit[1], "minutes_apart": minutes,
                   "heuristic": True}  # fmt: skip
        found.append(_out(add_record(db, KIND, payload, visit_id=later.visit_id, status="open")))
    return found


def _urgency(row: QueueItemRow) -> tuple[int, datetime]:
    return URGENCY_ORDER.index(row.level), row.arrival_ts


def decide(
    db: Database, dup_id: int, decision: Decision, actor: Actor, settings: Settings
) -> tuple[Duplicate, QueueItemRow | None]:
    """Record the decision; for "same patient" also return the queue row marked seen."""
    rec = get_record(db, dup_id)
    if rec is None or rec.kind != KIND:
        raise DuplicateError(404, f"no duplicate suspicion {dup_id}")
    if rec.status != "open":
        raise DuplicateError(409, f"duplicate suspicion {dup_id} was already decided ({rec.status})")
    dup = _out(rec)
    with db.sessions() as s:
        rows = {r.visit_id: r for r in s.scalars(select(QueueItemRow).where(
            QueueItemRow.visit_id.in_([dup.visit_id, dup.other_id])))}  # fmt: skip
    seen_row = None
    kept = None
    if decision == "same_patient":
        live = [r for r in rows.values() if r.status != SEEN]
        if not live:
            raise DuplicateError(409, f"neither {dup.visit_id} nor {dup.other_id} is still in the queue")
        keep = min(live, key=_urgency)
        kept = keep.visit_id
        drop = dup.other_id if kept == dup.visit_id else dup.visit_id
        if drop in rows and rows[drop].status != SEEN:
            seen_row = apply_action(db, drop, "seen", None, f"duplicate of {kept}", actor, settings)
        reason = f"same patient: kept {kept}, {drop} marked seen as a duplicate"
    else:
        reason = f"different patients: {dup.visit_id} and {dup.other_id}"
    now = datetime.now()
    payload = {**rec.payload, "decided_at": now.isoformat(), "decided_role": actor.role, "kept": kept}
    updated = update_record(db, dup_id, status=decision, payload=payload)
    level = rows[dup.visit_id].level if dup.visit_id in rows else ""
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action="duplicates_decide", actor_role=actor.role, visit_id=dup.visit_id, before_level=level,
            after_level=level, reason=reason, config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip
    if updated is None:  # pragma: no cover - the row was read above
        raise DuplicateError(404, f"no duplicate suspicion {dup_id}")
    return _out(updated), seen_row
