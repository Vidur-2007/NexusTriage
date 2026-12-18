"""Tokens, call next and the waiting-area display (F6). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

- Every triaged visit gets a token (``on_triaged``): the pack's ``token_no`` for pack visits, otherwise the
  next number for that OPD date. A replay re-running a day clears the old calls of its visits.
- ``POST /api/tokens/call-next {room, role}``: the first waiting patient in priority order is called to
  ``room`` (queue action ``call``, audited); feed events ``upsert`` and ``tokens.called``.
- ``POST /api/tokens/{visit_id}/seen {role}``: consult done (queue action ``seen``, audited); the item
  leaves the queue (``remove``) and ``tokens.seen`` is published.
- ``GET /api/tokens``: rooms and the token of every queued visit (queue rows).
- ``GET /api/display``: tokens and rooms only, never a complaint, level, department or flag.
Room names are simulated: the brief gives two doctors, not rooms.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.api import deps, events
from nexus.config import get_settings
from nexus.contracts import IntakeRecord, TriageResult
from nexus.db import Database
from nexus.db.models import ActionRow, QueueItemRow
from nexus.db.queue import Actor, QueueError, QueueItem, list_queue, to_item
from nexus.features.l2.recall import MissResult, RoomLoad, missed_tokens, move_room, not_present, room_loads
from nexus.features.l2.tokens import (
    DisplayPayload,
    TokenInfo,
    assign_token,
    build_display,
    call_next,
    close_consult,
    mark_called,
    mark_seen,
    recent_calls,
    token_map,
    tokens_config,
)
from nexus.features.l2.waits import predict_waits

log = logging.getLogger(__name__)
router = APIRouter(tags=["tokens"])


class CallNextRequest(BaseModel):
    room: str = Field(examples=["Room 1"], description="one of tokens.yaml rooms (simulated names)")
    role: Literal["nurse", "doctor"] | None = Field(
        default=None, description="default nurse; from the session when signed in"
    )


class SeenRequest(BaseModel):
    role: Literal["nurse", "doctor"] | None = Field(
        default=None, description="default doctor; from the session when signed in"
    )


class CallNextResponse(BaseModel):
    item: QueueItem
    token: int
    room: str


class TokensResponse(BaseModel):
    rooms: list[str] = Field(description="simulated room names")
    tokens: list[TokenInfo]
    loads: list[RoomLoad] = Field(default_factory=list, description="F31: per-room load")
    suggested_room: str | None = Field(
        default=None, description="F31: free room idle longest, then fewest consults in the last hour"
    )


class MoveRequest(BaseModel):
    room: str = Field(examples=["Room 2"])
    role: Literal["nurse", "doctor"] | None = Field(
        default=None, description="default nurse; from the session when signed in"
    )


@events.on_triaged
async def _assign(
    app: FastAPI, record: IntakeRecord, result: TriageResult, row: QueueItemRow, source: str
) -> None:
    await run_in_threadpool(
        assign_token, app.state.db, record.visit_id, record.arrival_ts.date(), get_settings(),
        reset_call=source == "replay",
    )  # fmt: skip


@events.on_action
async def _called_elsewhere(app: FastAPI, row: QueueItemRow, action: str, actor: Actor) -> None:
    """A ``call`` made through the plain queue action still stamps the token (room from the reason).

    A ``seen`` made there closes the consult timing as ``/tokens/{visit_id}/seen`` does.
    """
    if action == "seen":
        await run_in_threadpool(close_consult, app.state.db, row.visit_id)
        return
    if action != "call":
        return
    tokens = await run_in_threadpool(token_map, app.state.db)
    info = tokens.get(row.visit_id)
    if info is None or info.called_at is None:
        reason = await run_in_threadpool(_last_reason, app, row.visit_id)
        await run_in_threadpool(
            mark_called,
            app.state.db,
            row.visit_id,
            reason,
            get_settings(),
            app.state.clock.now(),
            actor.role,
        )


def _last_reason(app: FastAPI, visit_id: str) -> str:
    with app.state.db.sessions() as s:
        reason = s.scalars(
            select(ActionRow.reason)
            .where(ActionRow.visit_id == visit_id)
            .order_by(ActionRow.id.desc())
            .limit(1)
        ).first()
    return str(reason or "")


def _error(exc: QueueError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.detail)


@router.post(
    "/tokens/call-next",
    response_model=CallNextResponse,
    summary="Call the next patient in priority order to a room (F6)",
    description="Takes the first queue item that is not called or seen (a Level 2 goes before an earlier "
    "Level 4). Written to the audit log as action call with the room as reason. Rooms are simulated.",
    responses={404: {"description": "nobody is waiting"}, 422: {"description": "unknown room"}},
)
async def call_next_endpoint(req: CallNextRequest, request: Request) -> CallNextResponse:
    cfg, now, actor = get_settings(), deps.now(request), deps.actor(request, req.role, default="nurse")
    try:
        row, info = await run_in_threadpool(call_next, deps.database(request), req.room, actor, cfg, now)
    except QueueError as exc:
        raise _error(exc) from exc
    item = to_item(row, cfg.policy, now)
    hub = deps.hub(request)
    hub.publish({"type": "upsert", "item": item.model_dump(mode="json")})
    hub.publish(
        {"type": "tokens.called", "token": info.token, "room": info.room, "called_at": now.isoformat()}
    )
    await events.emit_action(request.app, row, "call", actor)
    return CallNextResponse(item=item, token=info.token, room=info.room)


@router.post(
    "/tokens/{visit_id}/seen",
    response_model=QueueItem,
    summary="Mark a called patient as seen; the item leaves the queue (F6)",
    responses={404: {"description": "not in the queue"}},
)
async def seen(visit_id: str, req: SeenRequest, request: Request) -> QueueItem:
    cfg, actor = get_settings(), deps.actor(request, req.role, default="doctor")
    try:
        row = await run_in_threadpool(mark_seen, deps.database(request), visit_id, actor, cfg)
    except QueueError as exc:
        raise _error(exc) from exc
    item = to_item(row, cfg.policy, deps.now(request))
    hub = deps.hub(request)
    hub.publish({"type": "remove", "item": item.model_dump(mode="json")})
    hub.publish({"type": "tokens.seen", "visit_id": visit_id})
    await events.emit_action(request.app, row, "seen", actor)
    return item


@router.get(
    "/tokens", response_model=TokensResponse, summary="Rooms and the token of every queued visit (F6)"
)
async def tokens(request: Request) -> TokensResponse:
    db, cfg = deps.database(request), get_settings()
    found = await run_in_threadpool(token_map, db)
    loads, suggested = await run_in_threadpool(room_loads, db, cfg, datetime.now())
    return TokensResponse(
        rooms=tokens_config(cfg).rooms, tokens=list(found.values()), loads=loads, suggested_room=suggested
    )


@router.post(
    "/tokens/{visit_id}/not-present",
    response_model=MissResult,
    summary="A called patient did not come: back to waiting, recalled later; the last miss ends the visit (F31)",
    description="missed_count + 1; skipped by call next for recall_after_min; the display shows 'Token N missed, "
    "please come to the desk'. At max_missed the visit ends as seen, reason 'left without being seen'. Audited.",
    responses={404: {"description": "not in the queue"}, 409: {"description": "not called"}},
)
async def not_present_endpoint(visit_id: str, req: SeenRequest, request: Request) -> MissResult:
    cfg, now, actor = get_settings(), deps.now(request), deps.actor(request, req.role, default="nurse")
    try:
        result = await run_in_threadpool(not_present, deps.database(request), visit_id, actor, cfg, now)
    except QueueError as exc:
        raise _error(exc) from exc
    db = deps.database(request)
    row = await run_in_threadpool(_queue_row, db, visit_id)
    hub = deps.hub(request)
    if row is not None:
        item = to_item(row, cfg.policy, now)
        hub.publish({"type": "remove" if result.left else "upsert", "item": item.model_dump(mode="json")})
        if result.left:
            await events.emit_action(request.app, row, "seen", actor)
    hub.publish({"type": "tokens.missed", "token": result.token, "left": result.left})
    return result


@router.post(
    "/tokens/{visit_id}/move",
    response_model=TokenInfo,
    summary="Move a called patient to another room (F31, audited)",
    responses={
        404: {"description": "not in the queue"},
        409: {"description": "not called"},
        422: {"description": "unknown or same room"},
    },
)
async def move(visit_id: str, req: MoveRequest, request: Request) -> TokenInfo:
    actor = deps.actor(request, req.role, default="nurse")
    try:
        info = await run_in_threadpool(
            move_room, deps.database(request), visit_id, req.room, actor, get_settings()
        )
    except QueueError as exc:
        raise _error(exc) from exc
    deps.hub(request).publish({"type": "tokens.moved", "token": info.token, "room": info.room})
    return info


def _queue_row(db: Database, visit_id: str) -> QueueItemRow | None:
    with db.sessions() as s:
        row = s.get(QueueItemRow, visit_id)
        if row is not None:
            s.expunge(row)
        return row


def _display(request: Request) -> DisplayPayload:
    cfg, now, db = get_settings(), deps.now(request), deps.database(request)
    items = list_queue(db, cfg.policy, now)
    found = token_map(db)
    numbers = {vid: t.token for vid, t in found.items()}
    waits = {vid: e.minutes_p50 for vid, e in predict_waits(items, now, cfg).items()}
    return build_display(items, numbers, recent_calls(db), waits, now, cfg, missed_tokens(db))


@router.get(
    "/display",
    response_model=DisplayPayload,
    summary="Waiting-area display: tokens and rooms only, no clinical data (F6)",
)
async def display(request: Request) -> DisplayPayload:
    return await run_in_threadpool(_display, request)
