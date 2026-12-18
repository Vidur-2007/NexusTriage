"""Patient status page and feedback (F30). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

Public (no sign-in; a patient's phone): only non-clinical fields, never a complaint, level, flag or vital.
- ``GET /api/status/{token}?date=``: state, people ahead, wait band, room, now calling, and (after the
  nurse accepted the triage) the department with simulated directions. ``date`` defaults to today on the
  queue clock (the replayed day during a replay).
- ``POST /api/status/{token}/feedback?date=``: three smiley questions, optional comment, complaint tick;
  once per visit, after it. Publishes ``status.feedback``.
- ``GET /api/status/feedback/summary``: counts and averages for L3's ops page.
Token numbers are sequential, so anyone can look up a token: the page shows no more than the display does,
plus the wait band and directions.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool

from nexus.api import deps
from nexus.config import get_settings
from nexus.db.queue import QueueError
from nexus.features.l2.status import (
    FeedbackIn,
    FeedbackOut,
    FeedbackSummary,
    PatientStatus,
    feedback_summary,
    patient_status,
    save_feedback,
)

router = APIRouter(tags=["status"])
OpdDate = Annotated[
    date | None, Query(alias="date", description="OPD date (YYYY-MM-DD); default today on the queue clock")
]


def _http(exc: QueueError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.detail)


@router.get(
    "/status/feedback/summary",
    response_model=FeedbackSummary,
    summary="Patient feedback counts and averages, for the ops page (F30)",
)
async def summary(request: Request) -> FeedbackSummary:
    return await run_in_threadpool(feedback_summary, deps.database(request))


@router.get(
    "/status/{token}",
    response_model=PatientStatus,
    summary="A patient's own token status: no clinical fields (F30)",
    responses={404: {"description": "no such token on that date"}},
)
async def status(token: int, request: Request, day: OpdDate = None) -> PatientStatus:
    now = deps.now(request)
    try:
        return await run_in_threadpool(
            patient_status, deps.database(request), token, day or now.date(), now, get_settings()
        )
    except QueueError as exc:
        raise _http(exc) from exc


@router.post(
    "/status/{token}/feedback",
    response_model=FeedbackOut,
    summary="Patient feedback after the visit, once (F30)",
    responses={
        404: {"description": "no such token"},
        409: {"description": "visit not over, or already given"},
    },
)
async def feedback(token: int, body: FeedbackIn, request: Request, day: OpdDate = None) -> FeedbackOut:
    when = day or deps.now(request).date()
    try:
        saved = await run_in_threadpool(
            save_feedback, deps.database(request), token, when, body, get_settings()
        )
    except QueueError as exc:
        raise _http(exc) from exc
    deps.hub(request).publish({"type": "status.feedback", "token": token})
    return saved
