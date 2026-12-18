"""Ambulance pre-alerts (F40). Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F40).

The ambulance crew or the phone desk posts what is coming (ETA, age, sex, what happened, vitals if
known). Each pre-alert is a ``feature_records`` row of kind ``prealert`` (status ``en_route`` until
``arrived``) and is published on the feed as ``prealert.created`` / ``prealert.arrived``; the
overlay banner counts down to the ETA. "Start triage" marks it arrived and opens the console with the
pre-alert in the form (arrival mode ``ambulance-referred``). Creating and arriving are audited as
``prealert_create`` and ``prealert_arrived``. Demo pre-alerts carry ``simulated: true``.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nexus.api import deps
from nexus.audit import append_entry
from nexus.db import Database
from nexus.db.records import FeatureRecord, add_record, get_record, list_records, update_record

router = APIRouter(tags=["prealert"])

KIND = "prealert"


class PrealertIn(BaseModel):
    eta_min: int = Field(ge=0, le=240)
    age_years: int = Field(ge=0, le=120)
    sex: Literal["M", "F", "Other"]
    what: str = Field(min_length=2, max_length=300)
    bp_systolic: float | None = Field(default=None, ge=0, le=400)
    bp_diastolic: float | None = Field(default=None, ge=0, le=300)
    pulse_bpm: float | None = Field(default=None, ge=0, le=400)
    temp_c: float | None = Field(default=None, ge=0, le=120)
    spo2_pct: float | None = Field(default=None, ge=0, le=100)
    simulated: bool = False
    role: str = "nurse"


class Prealert(BaseModel):
    id: int
    status: Literal["en_route", "arrived"]
    created_at: datetime
    eta_at: datetime
    arrived_at: datetime | None = None
    eta_min: int
    age_years: int
    sex: str
    what: str
    bp_systolic: float | None = None
    bp_diastolic: float | None = None
    pulse_bpm: float | None = None
    temp_c: float | None = None
    spo2_pct: float | None = None
    simulated: bool = False


class PrealertList(BaseModel):
    now: datetime
    prealerts: list[Prealert]


class ArrivedRequest(BaseModel):
    role: str = "nurse"


def _view(rec: FeatureRecord) -> Prealert:
    p = rec.payload
    return Prealert(id=rec.id, status="arrived" if rec.status == "arrived" else "en_route", **p)


def _audit(request: Request, action: str, reason: str, role: str) -> None:
    db, actor = deps.database(request), deps.actor(request, role)
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action=action, actor_role=role, reason=reason, config_hash=actor.config_hash,
            manifest_version=actor.manifest_version,
        )  # fmt: skip


def _summary(p: Prealert) -> str:
    return f"{p.age_years} {p.sex}, {p.what} (ETA {p.eta_min} min){' [simulated]' if p.simulated else ''}"


def _create(db: Database, req: PrealertIn, now: datetime) -> Prealert:
    payload = req.model_dump(mode="json", exclude={"role"})
    payload |= {"created_at": now.isoformat(), "eta_at": (now + timedelta(minutes=req.eta_min)).isoformat()}
    return _view(add_record(db, KIND, payload, status="en_route"))


@router.post(
    "/prealerts", response_model=Prealert, status_code=201, summary="Post an ambulance pre-alert (audited)"
)
async def create(req: PrealertIn, request: Request) -> Prealert:
    out = await run_in_threadpool(_create, deps.database(request), req, datetime.now())
    await run_in_threadpool(_audit, request, "prealert_create", _summary(out), req.role)
    deps.hub(request).publish({"type": "prealert.created", "prealert": out.model_dump(mode="json")})
    return out


@router.get("/prealerts", response_model=PrealertList, summary="Pre-alerts, soonest ETA first")
def prealerts(request: Request, status: Literal["en_route", "all"] = "en_route") -> PrealertList:
    rows = list_records(deps.database(request), KIND, status=None if status == "all" else status)
    return PrealertList(
        now=datetime.now(), prealerts=sorted((_view(r) for r in rows), key=lambda p: p.eta_at)
    )


@router.get(
    "/prealerts/{prealert_id}",
    response_model=Prealert,
    summary="One pre-alert (the console loads it into the form)",
    responses={404: {"description": "no such pre-alert"}},
)
def prealert(prealert_id: int, request: Request) -> Prealert:
    rec = get_record(deps.database(request), prealert_id)
    if rec is None or rec.kind != KIND:
        raise HTTPException(status_code=404, detail=f"no pre-alert {prealert_id}")
    return _view(rec)


def _arrive(db: Database, prealert_id: int, now: datetime) -> Prealert | None:
    rec = get_record(db, prealert_id)
    if rec is None or rec.kind != KIND:
        return None
    if rec.status == "arrived":
        return _view(rec)
    updated = update_record(
        db, prealert_id, status="arrived", payload=rec.payload | {"arrived_at": now.isoformat()}
    )
    return _view(updated) if updated else None


@router.post(
    "/prealerts/{prealert_id}/arrived",
    response_model=Prealert,
    summary="Mark a pre-alert arrived (audited as prealert_arrived; repeating it changes nothing)",
    responses={404: {"description": "no such pre-alert"}},
)
async def arrived(prealert_id: int, req: ArrivedRequest, request: Request) -> Prealert:
    db = deps.database(request)
    before = await run_in_threadpool(get_record, db, prealert_id)
    out = await run_in_threadpool(_arrive, db, prealert_id, datetime.now())
    if out is None:
        raise HTTPException(status_code=404, detail=f"no pre-alert {prealert_id}")
    if before is not None and before.status != "arrived":
        await run_in_threadpool(_audit, request, "prealert_arrived", _summary(out), req.role)
        deps.hub(request).publish({"type": "prealert.arrived", "prealert": out.model_dump(mode="json")})
    return out
