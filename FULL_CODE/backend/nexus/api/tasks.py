"""Staff tasks and visit notes (F33). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

- ``POST /api/tasks``; ``GET /api/tasks?role=&status=``; ``POST /api/tasks/{id}/done``;
  ``GET /api/tasks/summary?role=`` (open / overdue / due soon, for the overlay).
- ``GET``/``POST /api/visits/{visit_id}/notes``: the visit's message thread.
Created and done tasks and every note are audited (notes with their length only). Feed events:
``tasks.updated`` and ``notes.added``. A nurse's re-check triage (source ``recheck``) closes the visit's
open re-check tasks.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from nexus.api import deps, events
from nexus.config import get_settings
from nexus.contracts import IntakeRecord, TriageResult
from nexus.db.models import QueueItemRow
from nexus.db.queue import QueueError
from nexus.features.l2.tasks import (
    NoteIn,
    Task,
    TaskIn,
    VisitNote,
    add_note,
    close_rechecks,
    complete_task,
    create_task,
    list_tasks,
    notes_for,
)

router = APIRouter(tags=["tasks"])
Role = Literal["nurse", "doctor"]


class DoneRequest(BaseModel):
    role: Role | None = None


class TaskSummary(BaseModel):
    open: int
    overdue: int
    due_soon: int


def _http(exc: QueueError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.detail)


@events.on_triaged
async def _recheck_done(
    app: FastAPI, record: IntakeRecord, result: TriageResult, row: QueueItemRow, source: str
) -> None:
    if source != "recheck":
        return
    closed = await run_in_threadpool(
        close_rechecks,
        app.state.db,
        record.visit_id,
        deps.actor_for_app(app, "system"),
        get_settings(),
        datetime.now(),
    )
    if closed:
        app.state.hub.publish({"type": "tasks.updated", "visit_id": record.visit_id})


@router.post(
    "/tasks",
    response_model=Task,
    summary="Create a task for nurses or doctors (F33, audited)",
    responses={404: {"description": "not in the queue"}},
)
async def create(body: TaskIn, request: Request) -> Task:
    actor = deps.actor(request, body.role, default="doctor")
    try:
        task = await run_in_threadpool(
            create_task, deps.database(request), body, actor, get_settings(), datetime.now()
        )
    except QueueError as exc:
        raise _http(exc) from exc
    deps.hub(request).publish({"type": "tasks.updated", "id": task.id, "to_role": task.to_role})
    return task


@router.get("/tasks", response_model=list[Task], summary="Task inbox: overdue first, then by due time (F33)")
async def tasks(
    request: Request,
    role: Annotated[Role | None, Query(description="the inbox of this role")] = None,
    status: Literal["open", "all"] = Query("open"),
    visit_id: str | None = Query(None),
) -> list[Task]:
    return await run_in_threadpool(
        list_tasks, deps.database(request), get_settings(), datetime.now(), role, status == "open", visit_id
    )


@router.get("/tasks/summary", response_model=TaskSummary, summary="Open, overdue and due-soon counts (F33)")
async def summary(request: Request, role: Annotated[Role | None, Query()] = None) -> TaskSummary:
    open_ = await run_in_threadpool(list_tasks, deps.database(request), get_settings(), datetime.now(), role)
    return TaskSummary(
        open=len(open_), overdue=sum(t.overdue for t in open_), due_soon=sum(t.due_soon for t in open_)
    )


@router.post(
    "/tasks/{task_id}/done",
    response_model=Task,
    summary="Mark a task done (F33, audited)",
    responses={404: {"description": "no such task"}, 409: {"description": "already done"}},
)
async def done(task_id: int, request: Request, body: DoneRequest | None = None) -> Task:
    actor = deps.actor(request, body.role if body else None, default="nurse")
    try:
        task = await run_in_threadpool(
            complete_task, deps.database(request), task_id, actor, get_settings(), datetime.now()
        )
    except QueueError as exc:
        raise _http(exc) from exc
    deps.hub(request).publish({"type": "tasks.updated", "id": task.id, "to_role": task.to_role})
    return task


@router.get("/visits/{visit_id}/notes", response_model=list[VisitNote], summary="A visit's note thread (F33)")
async def notes(visit_id: str, request: Request) -> list[VisitNote]:
    return await run_in_threadpool(notes_for, deps.database(request), visit_id)


@router.post(
    "/visits/{visit_id}/notes",
    response_model=VisitNote,
    summary="Add a note to a visit's thread (F33; audited with the length only)",
    responses={404: {"description": "not in the queue"}, 422: {"description": "empty or too long"}},
)
async def add(visit_id: str, body: NoteIn, request: Request) -> VisitNote:
    actor = deps.actor(request, body.role, default="nurse")
    try:
        note = await run_in_threadpool(
            add_note, deps.database(request), visit_id, body.text, actor, get_settings()
        )
    except QueueError as exc:
        raise _http(exc) from exc
    deps.hub(request).publish({"type": "notes.added", "visit_id": visit_id})
    return note
