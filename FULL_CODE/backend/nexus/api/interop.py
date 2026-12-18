"""FHIR R4 export of a visit, file only (F44). Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F44).

``GET /api/visits/{visit_id}/fhir`` returns the visit as a FHIR R4 ``Bundle`` (type ``collection``) for
download. Export file only: nothing is sent to any other server. Each export is audited as
``fhir_export`` (it hands a patient's record out of the system).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from nexus.api import deps, events
from nexus.audit import append_entry
from nexus.config import get_settings
from nexus.db.queue import get_item, get_result
from nexus.features.l1.fhir import fhir_bundle

router = APIRouter(tags=["interop"])


def _audit(request: Request, visit_id: str, level: str, role: str) -> None:
    db, actor = deps.database(request), deps.actor(request, role)
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action="fhir_export", actor_role=role, visit_id=visit_id, before_level=level, after_level=level,
            reason="FHIR R4 bundle downloaded (file only)", config_hash=actor.config_hash,
            manifest_version=actor.manifest_version,
        )  # fmt: skip


@router.get(
    "/visits/{visit_id}/fhir",
    summary="The visit as a FHIR R4 collection Bundle, for download (file only; audited as fhir_export)",
    responses={
        200: {"content": {"application/fhir+json": {}}, "description": "FHIR R4 Bundle"},
        404: {"description": "visit not triaged through the queue"},
    },
)
async def fhir(visit_id: str, request: Request, role: str = "nurse") -> JSONResponse:
    db = deps.database(request)
    result, record = get_result(db, visit_id), events.get_intake(db, visit_id)
    if result is None or record is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage and intake record")
    settings = get_settings()
    item = get_item(db, visit_id, settings.policy, deps.now(request))
    level = str(item.level if item is not None else result.level)
    cfg: dict[str, Any] = settings.features.get("interop", {})
    bundle = fhir_bundle(record, result, level, cfg)
    await run_in_threadpool(_audit, request, visit_id, level, role)
    return JSONResponse(
        bundle,
        media_type="application/fhir+json",
        headers={"Content-Disposition": f'attachment; filename="{visit_id}-fhir.json"'},
    )
