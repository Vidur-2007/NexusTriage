"""Missed tokens, room moves and the call-next room suggestion (F31).

- "Not present" on a called patient: ``tokens.missed_count += 1``, the call is cleared and the patient
  goes back to waiting, skipped by call next for ``recall_after_min`` (queue clock). The display shows
  "Token 47 missed, please come to the desk". The ``max_missed``-th miss ends the visit: queue action
  ``seen`` with reason "left without being seen" (L3 counts it as abandonment).
- "Move to Room 2": a called patient's room changes (token, display, open consult); audited.
- Suggestion: the free room idle longest, then the one with the fewest consults in the last hour.
Rooms and their doctors are simulated; consult times are wall-clock times from real clicks.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.audit import append_entry
from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import QueueItemRow, TokenRow
from nexus.db.queue import Actor, QueueError, apply_action
from nexus.db.records import add_record, list_records, update_record
from nexus.features.l2.tokens import (
    CONSULT_KIND,
    MISSED_KIND,
    TokenInfo,
    _call_lock,
    open_consults,
    tokens_config,
)

LEFT_REASON = "left without being seen"


class MissResult(BaseModel):
    visit_id: str
    token: int
    missed_count: int
    max_missed: int
    left: bool = Field(description="true when this miss ended the visit (seen, left without being seen)")
    recall_after_min: float


class RoomLoad(BaseModel):
    room: str
    busy: bool = Field(description="a patient is called to this room and not yet seen")
    idle_since: datetime | None = Field(description="wall clock of the room's last seen; None if never used")
    consults_last_hour: int


def _audit(db: Database, actor: Actor, action: str, visit_id: str, reason: str) -> None:
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action=action, actor_role=actor.role, visit_id=visit_id, reason=reason,
            config_hash=actor.config_hash, manifest_version=actor.manifest_version,
        )  # fmt: skip


def _close_open_consult(db: Database, visit_id: str, status: str) -> None:
    for rec in list_records(db, CONSULT_KIND, visit_id=visit_id, status="open"):
        update_record(
            db, rec.id, status=status, payload={**rec.payload, "ended_wall": datetime.now().isoformat()}
        )


def not_present(db: Database, visit_id: str, actor: Actor, cfg: Settings, now: datetime) -> MissResult:
    """Mark a called patient not present (audited). Raises ``QueueError`` 404 / 409 (not called)."""
    tc = tokens_config(cfg)
    with _call_lock:
        with db.write_lock, db.sessions() as s, s.begin():
            row, token = s.get(QueueItemRow, visit_id), s.get(TokenRow, visit_id)
            if row is None or token is None:
                raise QueueError(404, f"{visit_id} is not in the queue")
            if token.called_at is None or row.status == "seen":
                raise QueueError(409, f"token {token.token_no} is not called to a room")
            token.missed_count += 1
            count, number, room = token.missed_count, token.token_no, token.room
            token.room, token.called_at = "", None
            left = count >= tc.max_missed
            if not left:
                row.status, row.updated_at = "waiting", datetime.now()
        _close_open_consult(db, visit_id, "missed")
        add_record(
            db, MISSED_KIND, {"token": number, "count": count, "room": room, "at_queue": now.isoformat(),
                              "at_wall": datetime.now().isoformat(), "final": left},
            visit_id=visit_id,
        )  # fmt: skip
    if left:
        apply_action(db, visit_id, "seen", None, LEFT_REASON, actor, cfg)  # audited by the queue
    else:
        _audit(db, actor, "token_missed", visit_id,
               f"Token {number} not present in {room} ({count} of {tc.max_missed}); recall after {tc.recall_after_min:g} min")  # fmt: skip
    return MissResult(
        visit_id=visit_id, token=number, missed_count=count, max_missed=tc.max_missed, left=left,
        recall_after_min=tc.recall_after_min,
    )  # fmt: skip


def move_room(db: Database, visit_id: str, room: str, actor: Actor, cfg: Settings) -> TokenInfo:
    """Move a called patient to another room (audited ``token_move``). 404 / 409 not called / 422 room."""
    rooms = tokens_config(cfg).rooms
    if room not in rooms:
        raise QueueError(422, f"unknown room {room!r}; rooms are {', '.join(rooms)}")
    with db.write_lock, db.sessions() as s, s.begin():
        token = s.get(TokenRow, visit_id)
        row = s.get(QueueItemRow, visit_id)
        if token is None or row is None:
            raise QueueError(404, f"{visit_id} is not in the queue")
        if token.called_at is None or row.status == "seen":
            raise QueueError(409, f"token {token.token_no} is not called to a room")
        if token.room == room:
            raise QueueError(422, f"token {token.token_no} is already in {room}")
        old, token.room = token.room, room
        info = TokenInfo(visit_id=visit_id, token=token.token_no, room=room, called_at=token.called_at)
    for rec in list_records(db, CONSULT_KIND, visit_id=visit_id, status="open"):
        update_record(db, rec.id, payload={**rec.payload, "room": room, "moved_from": old})
    _audit(db, actor, "token_move", visit_id, f"Token {info.token}: {old or 'no room'} -> {room}")
    return info


def missed_tokens(db: Database) -> list[int]:
    """Tokens marked not present and not called again or seen since, newest miss first (the display)."""
    latest: dict[str, tuple[str, int]] = {}
    for r in list_records(db, MISSED_KIND):
        if not r.payload.get("final"):
            latest[r.visit_id] = (str(r.payload["at_queue"]), int(r.payload["token"]))
    if not latest:
        return []
    with db.sessions() as s:
        still = set(
            s.scalars(
                select(TokenRow.visit_id)
                .join(QueueItemRow, QueueItemRow.visit_id == TokenRow.visit_id)
                .where(
                    TokenRow.visit_id.in_(latest), TokenRow.called_at.is_(None), QueueItemRow.status != "seen"
                )
            ).all()
        )
    return [t for _, t in sorted((latest[v] for v in still), reverse=True)]


def room_loads(db: Database, cfg: Settings, now_wall: datetime) -> tuple[list[RoomLoad], str | None]:
    """Each room's load and the suggested room for the next call (None when there are no rooms)."""
    rooms = tokens_config(cfg).rooms
    busy = {str(r.payload.get("room")) for r in open_consults(db).values()}
    hour_ago = now_wall - timedelta(hours=1)
    last_seen: dict[str, datetime] = {}
    recent: dict[str, int] = dict.fromkeys(rooms, 0)
    for r in list_records(db, CONSULT_KIND, since=now_wall - timedelta(days=1)):
        room = str(r.payload.get("room"))
        if room not in recent:
            continue
        if r.created_at >= hour_ago:
            recent[room] += 1
        seen = r.payload.get("seen_wall") or r.payload.get("ended_wall")
        if seen:
            at = datetime.fromisoformat(str(seen))
            last_seen[room] = max(last_seen.get(room, at), at)
    loads = [
        RoomLoad(room=rm, busy=rm in busy, idle_since=last_seen.get(rm), consults_last_hour=recent[rm])
        for rm in rooms
    ]
    free = [x for x in loads if not x.busy] or loads
    best = min(free, key=lambda x: (x.idle_since or datetime.min, x.consults_last_hour), default=None)
    return loads, best.room if best else None


__all__ = ["LEFT_REASON", "MissResult", "RoomLoad", "missed_tokens", "move_room", "not_present", "room_loads"]
