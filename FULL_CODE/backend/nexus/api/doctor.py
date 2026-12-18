"""Doctor view (F17). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

- ``GET /api/doctor/{room}/current``: the patient called to the room and not yet seen (``patient`` is null
  when the room is free): token, queue item, complaint, the stored result's reasons, rule hits, vitals and
  consult notes. The handover summary itself is L1's ``GET /api/queue/{id}/handover``; the reasons here are
  the page's fallback while that endpoint is not merged.
- ``GET /api/doctor/{room}/today``: the room's consults since midnight with measured minutes (call -> seen,
  wall clock, real clicks).
- ``POST /api/doctor/{visit_id}/note {text, role}``: stores a consult note (``feature_records``
  kind ``consult_note``); audited as ``doctor_note`` with the length only, never the text.
Call next and Seen are F6's ``/api/tokens`` endpoints. The roster (doctor names per room) is simulated.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nexus.api import deps, events
from nexus.config import get_settings
from nexus.db.queue import QueueError, QueueItem, to_item
from nexus.features.l2.doctor import (
    ConsultChecks,
    ConsultEntry,
    ConsultNote,
    CurrentPatient,
    NoteTemplate,
    audit_checks,
    check_template,
    consults_today,
    current_patient,
    doctor_for,
    save_note,
    template_text,
)
from nexus.features.l2.tokens import mark_seen

router = APIRouter(tags=["doctor"])
_ROOM_ERRORS: dict[int | str, dict[str, str]] = {422: {"description": "unknown room"}}


class DoctorCurrentResponse(BaseModel):
    room: str
    doctor: str = Field(description="simulated roster name for the room")
    patient: CurrentPatient | None = Field(description="null when nobody is called to this room")


class DoctorTodayResponse(BaseModel):
    room: str
    doctor: str = Field(description="simulated roster name for the room")
    consults: list[ConsultEntry] = Field(description="newest first")
    median_minutes: float | None = Field(description="median of the finished consults (call -> seen)")


class FinishRequest(BaseModel):
    template: NoteTemplate
    checks: ConsultChecks
    role: Literal["nurse", "doctor"] | None = None


class FinishResponse(BaseModel):
    note: ConsultNote
    item: QueueItem


class NoteRequest(BaseModel):
    text: str = Field(min_length=1, description="free text; stored, never written to the audit log")
    role: Literal["nurse", "doctor"] | None = Field(
        default=None, description="default doctor; from the session when signed in"
    )


def _http(exc: QueueError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.detail)


@router.get(
    "/doctor/{room}/current",
    response_model=DoctorCurrentResponse,
    summary="The patient called to this room and not yet seen (F17)",
    responses=_ROOM_ERRORS,
)
async def current(room: str, request: Request) -> DoctorCurrentResponse:
    cfg, db, now = get_settings(), deps.database(request), deps.now(request)
    try:
        patient = await run_in_threadpool(
            current_patient, db, room, now, cfg, lambda vid: events.get_intake(db, vid)
        )
    except QueueError as exc:
        raise _http(exc) from exc
    return DoctorCurrentResponse(room=room, doctor=doctor_for(room, cfg), patient=patient)


@router.get(
    "/doctor/{room}/today",
    response_model=DoctorTodayResponse,
    summary="This room's consults today with measured minutes, call -> seen (F17)",
    responses=_ROOM_ERRORS,
)
async def today(room: str, request: Request) -> DoctorTodayResponse:
    cfg = get_settings()
    try:
        consults = await run_in_threadpool(consults_today, deps.database(request), room, cfg, datetime.now())
    except QueueError as exc:
        raise _http(exc) from exc
    done = sorted(c.minutes for c in consults if c.minutes is not None)
    median = None
    if done:
        mid = len(done) // 2
        median = done[mid] if len(done) % 2 else round((done[mid - 1] + done[mid]) / 2, 2)
    return DoctorTodayResponse(
        room=room, doctor=doctor_for(room, cfg), consults=consults, median_minutes=median
    )


@router.post(
    "/doctor/{visit_id}/note",
    response_model=ConsultNote,
    summary="Save a consult note; audited with its length only (F17)",
    description="Stored as feature_records kind consult_note. The audit entry (action doctor_note) says "
    "'consult note saved, N chars' and never contains the text.",
    responses={404: {"description": "not in the queue"}, 422: {"description": "empty or too long"}},
)
async def note(visit_id: str, req: NoteRequest, request: Request) -> ConsultNote:
    actor = deps.actor(request, req.role, default="doctor")
    try:
        saved = await run_in_threadpool(
            save_note, deps.database(request), visit_id, req.text, actor, get_settings()
        )
    except QueueError as exc:
        raise _http(exc) from exc
    deps.hub(request).publish({"type": "doctor.note", "visit_id": visit_id})
    return saved


@router.post(
    "/doctor/{visit_id}/finish",
    response_model=FinishResponse,
    summary="Save the consult note template and mark the patient seen (F49)",
    description="Required template fields and ticks come from doctor.yaml (note_required, required_checks); 422 "
    "names what is missing. The note is audited with its length only, the ticks as consult_checks, Seen as usual.",
    responses={
        404: {"description": "not in the queue"},
        422: {"description": "required fields or ticks missing"},
    },
)
async def finish(visit_id: str, req: FinishRequest, request: Request) -> FinishResponse:
    cfg, db, actor = get_settings(), deps.database(request), deps.actor(request, req.role, default="doctor")
    try:
        check_template(req.template, req.checks, cfg)
        saved = await run_in_threadpool(
            save_note, db, visit_id, template_text(req.template), actor, cfg,
            {"template": req.template.model_dump(), "checks": req.checks.model_dump()},
        )  # fmt: skip
        await run_in_threadpool(audit_checks, db, visit_id, req.checks, actor)
        row = await run_in_threadpool(mark_seen, db, visit_id, actor, cfg)
    except QueueError as exc:
        raise _http(exc) from exc
    item = to_item(row, cfg.policy, deps.now(request))
    hub = deps.hub(request)
    hub.publish({"type": "remove", "item": item.model_dump(mode="json")})
    hub.publish({"type": "tokens.seen", "visit_id": visit_id})
    hub.publish({"type": "doctor.note", "visit_id": visit_id})
    await events.emit_action(request.app, row, "seen", actor)
    return FinishResponse(note=saved, item=item)
