"""In-process event bus for the feature packs (docs/specs/features/00-OVERALL-SPEC.md Section 4.1).

Feature modules register handlers at import time; the core routes call the emitters:

- ``on_triaged(fn)``: ``fn(app, record, result, row, source)`` after a visit is triaged into the queue
  (``source``: console, replay, recheck, followup, batch). ``emit_triaged`` first saves the full
  ``IntakeRecord`` (``intake_records``, upsert) and appends ``triage_history``, then runs the handlers.
- ``on_action(fn)``: ``fn(app, row, action, actor)`` after a queue action (accept, escalate, ...).
- ``on_startup(fn)`` / ``on_shutdown(fn)``: ``fn(app)``, run by the API lifespan (start or cancel
  background loops there).
- ``add_middleware(cls, **kwargs)``: ``create_app`` applies every registered middleware.

Handlers may be plain functions or coroutines. They run on the server's event loop (so they may
publish on the ``QueueHub``, whose queues are not thread-safe); keep plain handlers quick. A failing
handler is logged and never breaks triage, a queue action or startup.
Features publish feed events on the hub as ``{"type": "<feature>.<verb>", ...}``.
"""

from __future__ import annotations

import inspect
import logging
from collections.abc import Callable
from datetime import datetime
from typing import Any

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool

from nexus.contracts import IntakeRecord, TriageResult
from nexus.db import Database
from nexus.db.models import IntakeRecordRow, QueueItemRow, TriageHistoryRow
from nexus.db.queue import Actor

log = logging.getLogger(__name__)

TriagedHandler = Callable[[FastAPI, IntakeRecord, TriageResult, QueueItemRow, str], Any]
ActionHandler = Callable[[FastAPI, QueueItemRow, str, Actor], Any]
AppHandler = Callable[[FastAPI], Any]

_triaged: list[TriagedHandler] = []
_action: list[ActionHandler] = []
_startup: list[AppHandler] = []
_shutdown: list[AppHandler] = []
_middlewares: list[tuple[Any, dict[str, Any]]] = []  # (Starlette middleware class, options)


def on_triaged(fn: TriagedHandler) -> TriagedHandler:
    """Register ``fn(app, record, result, row, source)``; usable as a decorator."""
    _triaged.append(fn)
    return fn


def on_action(fn: ActionHandler) -> ActionHandler:
    """Register ``fn(app, row, action, actor)``; usable as a decorator."""
    _action.append(fn)
    return fn


def on_startup(fn: AppHandler) -> AppHandler:
    """Register ``fn(app)`` to run when the API starts; usable as a decorator."""
    _startup.append(fn)
    return fn


def on_shutdown(fn: AppHandler) -> AppHandler:
    """Register ``fn(app)`` to run when the API stops; usable as a decorator."""
    _shutdown.append(fn)
    return fn


def add_middleware(cls: Any, **kwargs: Any) -> None:
    """Register an ASGI middleware class (with its options) for ``create_app`` to apply."""
    _middlewares.append((cls, kwargs))


def middlewares() -> list[tuple[Any, dict[str, Any]]]:
    """The registered middlewares, in registration order."""
    return list(_middlewares)


async def _run(fn: Callable[..., Any], *args: Any) -> None:
    """Call one handler; log and swallow any exception."""
    try:
        out = fn(*args)
        if inspect.isawaitable(out):
            await out
    except Exception:
        log.exception("feature event handler %s failed", getattr(fn, "__qualname__", fn))


def save_triage(db: Database, record: IntakeRecord, result: TriageResult, source: str) -> None:
    """Upsert the visit's ``IntakeRecord`` and append its ``TriageResult`` to ``triage_history``."""
    now = datetime.now()
    with db.write_lock, db.sessions() as s, s.begin():
        s.merge(
            IntakeRecordRow(visit_id=record.visit_id, record_json=record.model_dump_json(), created_at=now)
        )
        s.add(
            TriageHistoryRow(
                visit_id=record.visit_id, result_json=result.model_dump_json(), created_at=now, source=source
            )
        )


def get_intake(db: Database, visit_id: str) -> IntakeRecord | None:
    """The stored ``IntakeRecord`` of a triaged visit, or None."""
    with db.sessions() as s:
        row = s.get(IntakeRecordRow, visit_id)
    return IntakeRecord.model_validate_json(row.record_json) if row else None


async def emit_triaged(
    app: FastAPI, record: IntakeRecord, result: TriageResult, row: QueueItemRow, source: str
) -> None:
    """Save the intake record and history, then run every ``on_triaged`` handler."""
    try:
        await run_in_threadpool(save_triage, app.state.db, record, result, source)
    except Exception:
        log.exception("could not save intake record / history of %s", record.visit_id)
    for fn in list(_triaged):
        await _run(fn, app, record, result, row, source)


async def emit_action(app: FastAPI, row: QueueItemRow, action: str, actor: Actor) -> None:
    """Run every ``on_action`` handler."""
    for fn in list(_action):
        await _run(fn, app, row, action, actor)


async def run_startup(app: FastAPI) -> None:
    """Run every ``on_startup`` hook (called by the lifespan)."""
    for fn in list(_startup):
        await _run(fn, app)


async def run_shutdown(app: FastAPI) -> None:
    """Run every ``on_shutdown`` hook (called by the lifespan)."""
    for fn in list(_shutdown):
        await _run(fn, app)
