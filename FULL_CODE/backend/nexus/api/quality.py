"""F10 input quality API. Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F10).

``GET /api/quality/{visit_id}``: the quality report of a triaged visit, from its stored intake record and
triage result. ``GET /api/quality/{visit_id}/structure`` (F26): the structured complaint, alternative
departments and "possible" flags. Read-only: neither changes a level.

F46: ``PUT /api/visits/{visit_id}/allergies`` stores the allergy field outside the intake record
(``feature_records`` kind ``intake_extra``; never sent to the models; audited as ``meds_allergies_save``)
and ``GET /api/quality/{visit_id}/meds`` returns the medicine classes and "Check with the doctor"
highlights. F48: ``POST /api/quality/prescription`` reads a prescription photo into a draft of
``current_medications`` when the LLM vision layer is on (503 otherwise).
"""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import APIRouter, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nexus.api import deps, events
from nexus.audit import append_entry
from nexus.config import get_settings
from nexus.db.queue import get_result
from nexus.db.records import add_record, list_records, update_record
from nexus.features.l1.meds import MedsCheck, check_meds
from nexus.features.l1.prescription import PrescriptionDraft, read_prescription
from nexus.features.l1.quality import QualityReport, assess_quality
from nexus.features.l1.risk import RiskBadge, risk_badges
from nexus.features.l1.structure import ComplaintStructure, structure_complaint
from nexus.llm.vision import available

router = APIRouter(tags=["quality"])


def _cfg() -> dict[str, Any]:
    cfg: dict[str, Any] = get_settings().features.get("quality", {})
    return cfg


@router.get(
    "/quality/{visit_id}",
    response_model=QualityReport,
    summary="Input quality score, unusual-input warning and contradictions (never changes the level)",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def quality(visit_id: str, request: Request) -> QualityReport:
    db = deps.database(request)
    result = get_result(db, visit_id)
    record = events.get_intake(db, visit_id)
    if result is None or record is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage and intake record")
    return assess_quality(record, result, _cfg())


@router.get(
    "/quality/{visit_id}/structure",
    response_model=ComplaintStructure,
    summary="Structured complaint, top-3 departments and 'possible, not confirmed' flags (F26)",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def structure(visit_id: str, request: Request) -> ComplaintStructure:
    result = get_result(deps.database(request), visit_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage")
    cfg: dict[str, Any] = get_settings().features.get("reference", {})
    return structure_complaint(result, cfg)


@router.get(
    "/quality/{visit_id}/risk",
    response_model=list[RiskBadge],
    summary="Risk badges: infant, child, elderly, pregnant, postpartum, insulin, chemotherapy, ambulance (F27)",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def risk(visit_id: str, request: Request) -> list[RiskBadge]:
    db = deps.database(request)
    result, record = get_result(db, visit_id), events.get_intake(db, visit_id)
    if result is None or record is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage and intake record")
    cfg: dict[str, Any] = get_settings().features.get("reference", {})
    return risk_badges(record, result, cfg.get("risk_badges", {}))


EXTRA = "intake_extra"


class AllergiesIn(BaseModel):
    allergies: str = Field(default="", max_length=300)
    role: str = "nurse"


def _allergies(request: Request, visit_id: str) -> str:
    rows = list_records(deps.database(request), EXTRA, visit_id=visit_id)
    return str(rows[-1].payload.get("allergies", "")) if rows else ""


def _save_allergies(request: Request, visit_id: str, text: str, role: str) -> None:
    db, actor = deps.database(request), deps.actor(request, role)
    rows = list_records(db, EXTRA, visit_id=visit_id)
    if rows:
        update_record(db, rows[-1].id, payload=rows[-1].payload | {"allergies": text})
    else:
        add_record(db, EXTRA, {"allergies": text}, visit_id=visit_id)
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action="meds_allergies_save", actor_role=role, visit_id=visit_id,
            reason=f"allergies: {text}" if text else "allergies cleared", config_hash=actor.config_hash,
            manifest_version=actor.manifest_version,
        )  # fmt: skip


@router.put(
    "/visits/{visit_id}/allergies",
    response_model=MedsCheck,
    summary="Store the allergy field (never sent to the models; audited) and return the medicine check (F46)",
    responses={404: {"description": "visit not triaged through the queue"}},
)
async def put_allergies(visit_id: str, req: AllergiesIn, request: Request) -> MedsCheck:
    record = events.get_intake(deps.database(request), visit_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored intake record")
    text = " ".join(req.allergies.split())
    await run_in_threadpool(_save_allergies, request, visit_id, text, req.role)
    return check_meds(record.current_medications, text, get_settings().features.get("meds", {}))


@router.get(
    "/quality/{visit_id}/meds",
    response_model=MedsCheck,
    summary="Medicine classes, allergy-class and same-class highlights: 'Check with the doctor' (F46)",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def meds(visit_id: str, request: Request) -> MedsCheck:
    record = events.get_intake(deps.database(request), visit_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored intake record")
    cfg: dict[str, Any] = get_settings().features.get("meds", {})
    return check_meds(record.current_medications, _allergies(request, visit_id), cfg)


@router.post(
    "/quality/prescription",
    response_model=PrescriptionDraft,
    summary="Read a prescription photo into a draft of current_medications (F48; LLM layer on only)",
    responses={
        413: {"description": "image too large"},
        422: {"description": "not readable"},
        503: {"description": "LLM vision layer off, or no answer in time"},
    },
)
async def prescription(file: UploadFile = File(...)) -> PrescriptionDraft:  # noqa: B008 (FastAPI idiom)
    settings = get_settings()
    if not available(settings):
        raise HTTPException(status_code=503, detail="prescription reading needs the LLM vision layer (off)")
    limit = int(settings.intake_form.get("read", {}).get("max_image_bytes", 8_000_000))
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"image is over {limit // 1_000_000} MB")
    timeout = float(settings.intake_form.get("vision", {}).get("timeout_s", 20.0)) + 5.0
    try:
        draft = await asyncio.wait_for(run_in_threadpool(read_prescription, data, settings), timeout=timeout)
    except TimeoutError:
        draft = None
    if draft is None:
        raise HTTPException(status_code=503, detail="no answer from the vision layer; type the medicines")
    return draft
