"""Live queue: ``GET /api/queue``, ``POST /api/queue/{visit_id}/action``, ``WS /api/queue/stream``.

Actions follow the override policy in ``nexus.db.queue`` (a nurse can only make a case more urgent;
de-escalation needs role=doctor and a reason). Every change is audited and pushed to WebSocket clients
as ``{"type": "upsert", "item": QueueItem}``; a new client first receives one upsert per queued item.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool

from nexus.api import deps
from nexus.api.schemas import ActionRequest
from nexus.config import get_settings
from nexus.db.queue import QueueError, QueueItem, apply_action, list_queue, to_item

router = APIRouter(tags=["queue"])


@router.get("/queue", response_model=list[QueueItem], summary="Live queue in priority order")
def get_queue(request: Request) -> list[QueueItem]:
    return list_queue(deps.database(request), get_settings().policy, datetime.now())


@router.post(
    "/queue/{visit_id}/action",
    response_model=QueueItem,
    summary="Accept, escalate, override or re-measure a queued case",
    description="escalate moves one level more urgent (ABSTAIN -> 1) unless new_level is given. A change to "
    "a LESS urgent level needs role=doctor and a reason (403 otherwise); overrides always need a reason. "
    "Written to the audit log.",
    responses={403: {"description": "override policy forbids it"}, 404: {"description": "not queued"}},
)
async def act(visit_id: str, req: ActionRequest, request: Request) -> QueueItem:
    cfg = get_settings()
    actor = deps.actor(request, req.role)
    try:
        row = await run_in_threadpool(
            apply_action, deps.database(request), visit_id, req.action, req.new_level, req.reason, actor, cfg
        )
    except QueueError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    item = to_item(row, cfg.policy, datetime.now())
    deps.hub(request).publish({"type": "upsert", "item": item.model_dump(mode="json")})
    return item


@router.websocket("/queue/stream")
async def stream(websocket: WebSocket) -> None:
    """Queue events, server -> client: ``{"type": "upsert" | "remove", "item": QueueItem}``."""
    await websocket.accept()
    hub = deps.hub(websocket)
    events = hub.subscribe()
    try:
        items = await run_in_threadpool(
            list_queue, deps.database(websocket), get_settings().policy, datetime.now()
        )
        for item in items:
            await websocket.send_json({"type": "upsert", "item": item.model_dump(mode="json")})
        while True:
            await websocket.send_json(await events.get())
    except WebSocketDisconnect:
        pass
    finally:
        hub.unsubscribe(events)
