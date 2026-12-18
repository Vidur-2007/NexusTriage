"""Self-registration kiosk (F16). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

The kiosk never triages and never shows a level: nothing here calls the pipeline or touches the queue.
- ``GET /api/kiosk/options``: problem chips (keys, en/te/hi labels, urgent flag) and sex options from
  ``config/intake_form.yaml``, plus the kiosk settings.
- ``POST /api/kiosk/drafts``: stores the answers as a draft and returns ``{id, code: "K-17", urgent}``.
  Publishes ``kiosk.draft``; an urgent pick also publishes ``kiosk.urgent`` for the staff-screen banner.
- ``GET /api/kiosk/drafts?status=open``: open drafts for the nurse's console (urgent first).
- ``POST /api/kiosk/drafts/{id}/consume``: a nurse loads the draft into the console (audited).
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nexus.api import deps
from nexus.config import get_settings
from nexus.db.queue import QueueError
from nexus.features.l2.kiosk import (
    DraftIn,
    Faq,
    KioskDraft,
    KioskOptions,
    Receipt,
    consume_draft,
    create_draft,
    kiosk_faq,
    kiosk_options,
    open_drafts,
)

router = APIRouter(tags=["kiosk"])


class ConsumeRequest(BaseModel):
    role: Literal["nurse", "doctor"] | None = Field(
        default=None, description="default nurse; from the session when signed in"
    )


def _http(exc: QueueError) -> HTTPException:
    return HTTPException(status_code=exc.status, detail=exc.detail)


@router.get(
    "/kiosk/options", response_model=KioskOptions, summary="Kiosk choices from intake_form.yaml (F16)"
)
def options() -> KioskOptions:
    return kiosk_options(get_settings())


@router.post(
    "/kiosk/drafts",
    response_model=Receipt,
    summary="Store the patient's kiosk answers as a draft for the nurse; returns the code (F16)",
    description="Never triages. Audited as kiosk_draft with the code and problem keys. Publishes kiosk.draft, "
    "and kiosk.urgent when a problem from kiosk.yaml urgent_items was picked.",
    responses={422: {"description": "unknown problem key or too long text"}},
)
async def create(body: DraftIn, request: Request) -> Receipt:
    cfg = get_settings()
    try:
        receipt = await run_in_threadpool(
            create_draft, deps.database(request), body, cfg, deps.actor(request, "kiosk")
        )
    except QueueError as exc:
        raise _http(exc) from exc
    hub = deps.hub(request)
    hub.publish({"type": "kiosk.draft", "id": receipt.id, "code": receipt.code})
    if receipt.urgent:
        options = {p.key: p.label.en for p in kiosk_options(cfg).problems}
        hub.publish(
            {"type": "kiosk.urgent", "id": receipt.id, "code": receipt.code,
             "problems": [options[k] for k in body.problems if options.get(k)]}
        )  # fmt: skip
    return receipt


@router.get("/kiosk/drafts", response_model=list[KioskDraft], summary="Kiosk drafts for the console (F16)")
async def drafts(
    request: Request, status: Literal["open"] = Query("open", description="only open drafts are listed")
) -> list[KioskDraft]:
    return await run_in_threadpool(open_drafts, deps.database(request), get_settings(), datetime.now())


@router.post(
    "/kiosk/drafts/{draft_id}/consume",
    response_model=KioskDraft,
    summary="A nurse loads a kiosk draft into the console (F16)",
    description="Marks it consumed so no one else loads it. Audited as kiosk_consume.",
    responses={404: {"description": "no such draft"}, 409: {"description": "already used"}},
)
async def consume(draft_id: int, request: Request, body: ConsumeRequest | None = None) -> KioskDraft:
    role = body.role if body else None
    try:
        return await run_in_threadpool(
            consume_draft,
            deps.database(request),
            draft_id,
            get_settings(),
            deps.actor(request, role, default="nurse"),
        )
    except QueueError as exc:
        raise _http(exc) from exc


@router.get("/kiosk/faq", response_model=Faq, summary="Kiosk Questions: offline answers in en/hi/te (F47)")
def faq() -> Faq:
    return kiosk_faq(get_settings())
