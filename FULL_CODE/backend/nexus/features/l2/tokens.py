"""F6 tokens, "call next" and the waiting-area display (L2 spec "F6"; primer Section 2 for the queue order).

- Token numbers: a pack visit keeps its ``token_no`` from ``arrival_log.csv``; any other visit gets the
  next number for its OPD date, above both the pack's numbers for that date and every token already
  issued, so a live visit added during a replay never collides with a pack token still to arrive.
- Call next: the first item in ``list_queue`` order whose status is not called or seen.
- Display: tokens and rooms only. ``DisplayPayload`` has no field for a complaint, level, department or
  flag, so the public screen cannot show one. Rooms are simulated (the brief gives two doctors).
"""

from __future__ import annotations

import threading
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Any

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import QueueItemRow, TokenRow
from nexus.db.queue import Actor, QueueError, QueueItem, apply_action, list_queue
from nexus.db.records import FeatureRecord, add_record, list_records, update_record
from nexus.features.l2._config import feature_config

_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "rooms": ["Room 1", "Room 2"],
    "display_next": 10,
    "rotate_languages_s": 8,
    "announce": True,
    "recall_after_min": 10,
    "max_missed": 3,
    "missed_on_display": 5,
}
_DONE = ("called", "seen")


class TokensConfig(BaseModel):
    """The ``config/features/tokens.yaml`` settings."""

    enabled: bool = True
    rooms: list[str] = Field(default_factory=lambda: ["Room 1", "Room 2"], min_length=1)
    display_next: int = Field(default=10, ge=1)
    rotate_languages_s: float = Field(default=8, gt=0)
    announce: bool = True
    recall_after_min: float = Field(
        default=10, ge=0, description="F31: a missed patient is skipped this long"
    )
    max_missed: int = Field(default=3, ge=1, description="F31: this many misses end the visit")
    missed_on_display: int = Field(default=5, ge=0)


class NowCalling(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: int
    room: str = Field(description="simulated room name")
    called_at: datetime


class DisplayPayload(BaseModel):
    """What the waiting-area screen may show: tokens, rooms, counts. Never clinical data."""

    model_config = ConfigDict(extra="forbid")

    now_calling: list[NowCalling]
    next_tokens: list[int]
    waiting: int
    typical_wait_min: float | None = Field(description="median expected wait of the waiting patients (F4)")
    missed: list[int] = Field(
        default_factory=list, description="F31: tokens called but not present, newest first"
    )
    rotate_languages_s: float
    announce: bool
    updated_at: datetime


@dataclass(frozen=True)
class Call:
    """A called patient as the tokens table stores it."""

    token: int
    room: str
    called_at: datetime


def tokens_config(cfg: Settings) -> TokensConfig:
    """``config/features/tokens.yaml`` (spec defaults until the file is loaded)."""
    return TokensConfig.model_validate(feature_config(cfg, "tokens", _DEFAULTS))


def pack_tokens(cfg: Settings) -> dict[str, tuple[date, int]]:
    """``visit_id -> (opd_date, token_no)`` from ``arrival_log.csv`` (empty without the pack); cached."""
    path = cfg.data_path("arrival_log")
    if not path.is_file():
        return {}
    return _read_tokens(str(path), path.stat().st_mtime_ns)


@lru_cache(maxsize=2)
def _read_tokens(path: str, _mtime: int) -> dict[str, tuple[date, int]]:
    log = pd.read_csv(Path(path), usecols=["visit_id", "opd_date", "token_no"], dtype={"visit_id": str})
    days = pd.to_datetime(log["opd_date"]).dt.date
    return {
        str(v): (d, int(t))
        for v, d, t in zip(log["visit_id"], days, log["token_no"], strict=True)
        if pd.notna(t)
    }


def _pack_max(cfg: Settings, opd_date: date) -> int:
    return max((t for d, t in pack_tokens(cfg).values() if d == opd_date), default=0)


def token_for(visit_id: str, opd_date: date, cfg: Settings, issued: Iterable[int]) -> int:
    """The token of a visit: the pack's ``token_no``, else one above everything used that date."""
    pack = pack_tokens(cfg).get(visit_id)
    if pack is not None and pack[0] == opd_date:
        return pack[1]
    return max(_pack_max(cfg, opd_date), max(issued, default=0)) + 1


def pick_next(items: Sequence[QueueItem]) -> QueueItem | None:
    """The next patient to call: first in ``list_queue`` order that is not already called or seen."""
    return next((it for it in items if it.status not in _DONE), None)


def build_display(
    items: Sequence[QueueItem],
    tokens: dict[str, int],
    calls: Sequence[Call],
    waits_p50: dict[str, float],
    now: datetime,
    cfg: Settings,
    missed: Sequence[int] = (),
) -> DisplayPayload:
    """The display payload: latest call per room, the next tokens in call order, the typical wait, and
    the missed tokens (F31) for "Token 47 missed, please come to the desk"."""
    tc = tokens_config(cfg)
    latest: dict[str, Call] = {}
    for c in calls:
        if c.room not in latest or c.called_at > latest[c.room].called_at:
            latest[c.room] = c
    waiting = [it for it in items if it.status not in _DONE and it.visit_id in tokens]
    p50 = [waits_p50[it.visit_id] for it in waiting if it.visit_id in waits_p50]
    gone = set(missed)
    return DisplayPayload(
        now_calling=[
            NowCalling(token=c.token, room=c.room, called_at=c.called_at)
            for c in sorted(latest.values(), key=lambda c: c.called_at, reverse=True)
        ],
        # a missed token is on its own line ("please come to the desk"), not also in the next row
        next_tokens=[n for n in (tokens[it.visit_id] for it in waiting) if n not in gone][: tc.display_next],
        waiting=len(waiting),
        typical_wait_min=round(median(p50), 1) if p50 else None,
        missed=list(missed)[: tc.missed_on_display],
        rotate_languages_s=tc.rotate_languages_s,
        announce=tc.announce,
        updated_at=now,
    )


# --- database ---------------------------------------------------------------------------------------

CONSULT_KIND = "consult"  # feature_records: one per call, closed at seen (wall-clock minutes, real clicks)
MISSED_KIND = "token_missed"  # F31: one per "not present" (queue time, count, final)
_call_lock = threading.Lock()  # two "call next" clicks at once must not call the same patient


class TokenInfo(BaseModel):
    """A visit's token as the queue page shows it (room and called time only once called)."""

    visit_id: str
    token: int
    room: str = Field(description="simulated room name; empty until called")
    called_at: datetime | None = Field(description="queue clock time of the call")


def assign_token(
    db: Database, visit_id: str, opd_date: date, cfg: Settings, *, reset_call: bool = False
) -> int:
    """The visit's token, creating it if needed. ``reset_call`` clears an old call (a replay re-runs a day)."""
    day = opd_date.isoformat()
    with db.write_lock, db.sessions() as s, s.begin():
        row = s.get(TokenRow, visit_id)
        if row is not None:
            if reset_call:
                row.room, row.called_at, row.missed_count = "", None, 0
            return row.token_no
        issued = s.scalars(select(TokenRow.token_no).where(TokenRow.opd_date == day)).all()
        number = token_for(visit_id, opd_date, cfg, issued)
        s.add(TokenRow(visit_id=visit_id, opd_date=day, token_no=number, room="", missed_count=0))
        return number


def token_map(db: Database) -> dict[str, TokenInfo]:
    """Tokens of every visit still in ``queue_items`` (seen included), by visit_id."""
    with db.sessions() as s:
        rows = s.execute(
            select(TokenRow).join(QueueItemRow, QueueItemRow.visit_id == TokenRow.visit_id)
        ).scalars()
        return {
            r.visit_id: TokenInfo(visit_id=r.visit_id, token=r.token_no, room=r.room, called_at=r.called_at)
            for r in rows
        }


def recent_calls(db: Database) -> list[Call]:
    """Calls of visits still in ``queue_items`` that are called or seen (the display's "now calling")."""
    query = (
        select(TokenRow)
        .join(QueueItemRow, QueueItemRow.visit_id == TokenRow.visit_id)
        .where(QueueItemRow.status.in_(_DONE), TokenRow.called_at.is_not(None))
    )
    with db.sessions() as s:
        return [
            Call(token=r.token_no, room=r.room, called_at=r.called_at)
            for r in s.scalars(query)
            if r.called_at
        ]


def _mark_called(db: Database, visit_id: str, room: str, now: datetime) -> None:
    with db.write_lock, db.sessions() as s, s.begin():
        row = s.get(TokenRow, visit_id)
        if row is not None:
            row.room, row.called_at = room, now


def call_next(
    db: Database, room: str, actor: Actor, cfg: Settings, now: datetime
) -> tuple[QueueItemRow, TokenInfo]:
    """Call the next patient in priority order to ``room``: queue action ``call`` (audited), token updated.

    Raises ``QueueError`` 422 for a room not in ``tokens.yaml`` and 404 when nobody is waiting.
    """
    rooms = tokens_config(cfg).rooms
    if room not in rooms:
        raise QueueError(422, f"unknown room {room!r}; rooms are {', '.join(rooms)}")
    with _call_lock:
        # A doctor override on a called patient changes its status, not the call; a patient marked not
        # present is skipped for recall_after_min (F31).
        skip = set(open_consults(db)) | recently_missed(db, now, cfg)
        nxt = pick_next([it for it in list_queue(db, cfg.policy, now) if it.visit_id not in skip])
        if nxt is None:
            raise QueueError(404, "nobody is waiting")
        row = apply_action(db, nxt.visit_id, "call", None, room, actor, cfg)
        number = assign_token(db, nxt.visit_id, nxt.arrival_ts.date(), cfg)
        _mark_called(db, nxt.visit_id, room, now)
    _open_consult(db, nxt.visit_id, room, number, actor.role, now)
    return row, TokenInfo(visit_id=nxt.visit_id, token=number, room=room, called_at=now)


def _open_consult(db: Database, visit_id: str, room: str, token: int, role: str, now: datetime) -> None:
    add_record(
        db, CONSULT_KIND, {"room": room, "token": token, "called_wall": datetime.now().isoformat(),
                           "called_queue": now.isoformat(), "role": role},
        visit_id=visit_id, status="open",
    )  # fmt: skip


def recently_missed(db: Database, now: datetime, cfg: Settings) -> set[str]:
    """Visits marked not present less than ``recall_after_min`` ago (queue clock) and not called since."""
    window = timedelta(minutes=tokens_config(cfg).recall_after_min)
    recent = {
        r.visit_id
        for r in list_records(db, MISSED_KIND)
        if now - datetime.fromisoformat(str(r.payload["at_queue"])) < window
    }
    if not recent:
        return set()
    with db.sessions() as s:
        uncalled = s.scalars(
            select(TokenRow.visit_id).where(TokenRow.visit_id.in_(recent), TokenRow.called_at.is_(None))
        ).all()
    return set(uncalled)


def open_consults(db: Database) -> dict[str, FeatureRecord]:
    """Open consults by visit_id: called (token still stamped) and not yet seen.

    A replay re-running a day clears the token's call, which ends a stale consult here too.
    """
    with db.sessions() as s:
        live = {
            r.visit_id
            for r in s.execute(
                select(TokenRow)
                .join(QueueItemRow, QueueItemRow.visit_id == TokenRow.visit_id)
                .where(QueueItemRow.status != "seen", TokenRow.called_at.is_not(None))
            ).scalars()
        }
    return {r.visit_id: r for r in list_records(db, CONSULT_KIND, status="open") if r.visit_id in live}


def mark_called(
    db: Database, visit_id: str, room: str, cfg: Settings, now: datetime, role: str = "nurse"
) -> None:
    """Record a call made through the plain queue action (``reason`` = room) on the visit's token."""
    with db.sessions() as s:
        row = s.get(QueueItemRow, visit_id)
        arrival = row.arrival_ts if row else now
    number = assign_token(db, visit_id, arrival.date(), cfg)
    room = room if room in tokens_config(cfg).rooms else ""
    _mark_called(db, visit_id, room, now)
    if room and not list_records(db, CONSULT_KIND, visit_id=visit_id, status="open"):
        _open_consult(db, visit_id, room, number, role, now)


def mark_seen(db: Database, visit_id: str, actor: Actor, cfg: Settings) -> QueueItemRow:
    """Consult done: queue action ``seen`` (audited; the item leaves the queue); closes the consult timing."""
    row = apply_action(db, visit_id, "seen", None, "", actor, cfg)
    close_consult(db, visit_id)
    return row


def close_consult(db: Database, visit_id: str) -> None:
    """Close the visit's open consult record with the wall-clock minutes from call to seen."""
    open_ = list_records(db, CONSULT_KIND, visit_id=visit_id, status="open")
    if not open_:
        return
    rec = open_[-1]
    seen = datetime.now()
    called = datetime.fromisoformat(str(rec.payload["called_wall"]))
    minutes = round(max((seen - called).total_seconds() / 60.0, 0.0), 2)
    update_record(
        db, rec.id, status="done", payload={**rec.payload, "seen_wall": seen.isoformat(), "minutes": minutes}
    )


__all__ = [
    "CONSULT_KIND",
    "MISSED_KIND",
    "Call",
    "DisplayPayload",
    "NowCalling",
    "TokenInfo",
    "TokensConfig",
    "assign_token",
    "build_display",
    "call_next",
    "close_consult",
    "mark_called",
    "mark_seen",
    "open_consults",
    "pack_tokens",
    "pick_next",
    "recent_calls",
    "recently_missed",
    "token_for",
    "token_map",
    "tokens_config",
]
