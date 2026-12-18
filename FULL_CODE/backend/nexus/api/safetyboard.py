"""Patient-safety board and incident reporting (L3 spec F38).

``GET /safetyboard?date=`` combines the safety sources for a day (sections without data say so).
``POST /incidents`` records an incident or near miss (``feature_records`` kind ``incident``, audited
``incident_report``; anonymous reports are audited with role ``anonymous``), ``GET /incidents`` lists
them with a trend, ``POST /incidents/{id}/review`` moves the review status (audited ``incident_review``).
"""

from __future__ import annotations

import datetime as dt
from collections import Counter
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Path, Query, Request
from pydantic import BaseModel, Field, field_validator

from nexus.api import deps
from nexus.audit import append_entry
from nexus.config import get_settings
from nexus.db.records import FeatureRecord, add_record, get_record, list_records, update_record
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.safetyboard import SafetyBoard, board

router = APIRouter(tags=["safetyboard"])
KIND = "incident"
Role = Literal["nurse", "doctor", "admin"]


def _allowed(key: str) -> list[str]:
    return [str(x) for x in feature_cfg(get_settings(), "safetyboard").get(key, [])]


class IncidentRequest(BaseModel):
    type: str = Field(examples=["near_miss"])
    severity: str = Field(examples=["low"])
    description: str = Field(min_length=5, max_length=2000)
    visit_id: str | None = Field(None, max_length=64)
    anonymous: bool = False
    role: Role = "nurse"

    @field_validator("type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in _allowed("incident_types"):
            raise ValueError(f"type must be one of {_allowed('incident_types')}")
        return v

    @field_validator("severity")
    @classmethod
    def _severity(cls, v: str) -> str:
        if v not in _allowed("severities"):
            raise ValueError(f"severity must be one of {_allowed('severities')}")
        return v


class ReviewRequest(BaseModel):
    status: str
    note: str = Field("", max_length=1000)
    role: Role = "doctor"

    @field_validator("status")
    @classmethod
    def _status(cls, v: str) -> str:
        if v not in _allowed("review_statuses"):
            raise ValueError(f"status must be one of {_allowed('review_statuses')}")
        return v


class Incident(BaseModel):
    id: int
    created_at: dt.datetime
    type: str
    severity: str
    description: str
    visit_id: str | None
    reporter: str = Field(description="the reporting role, or 'anonymous'")
    status: str
    review_note: str = ""
    reviewed_by: str = ""
    reviewed_at: dt.datetime | None = None


class TrendDay(BaseModel):
    date: str
    total: int
    by_severity: dict[str, int]


class IncidentList(BaseModel):
    items: list[Incident]
    trend: list[TrendDay]
    by_type: dict[str, int]
    by_status: dict[str, int]
    types: list[str]
    severities: list[str]
    statuses: list[str]


def _incident(r: FeatureRecord) -> Incident:
    p = r.payload
    return Incident(
        id=r.id, created_at=r.created_at, type=p["type"], severity=p["severity"], description=p["description"],
        visit_id=r.visit_id or None, reporter=p["reporter"], status=r.status, review_note=p.get("review_note", ""),
        reviewed_by=p.get("reviewed_by", ""), reviewed_at=p.get("reviewed_at"),
    )  # fmt: skip


def _audit(request: Request, role: str, action: str, visit_id: str, reason: str) -> None:
    db = deps.database(request)
    actor = deps.actor(request, role)
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action=action, actor_role=actor.role, config_hash=actor.config_hash,
            manifest_version=actor.manifest_version, visit_id=visit_id, reason=reason,
        )  # fmt: skip


@router.get(
    "/safetyboard",
    response_model=SafetyBoard,
    summary="Patient-safety board for one day (sections without data say so)",
)
async def safetyboard(
    request: Request,
    date: Annotated[dt.date | None, Query(description="default: today on the queue clock")] = None,
) -> SafetyBoard:
    now = deps.now(request)
    return await board(request.app, get_settings(), date or now.date(), now)


@router.post(
    "/incidents", response_model=Incident, summary="Report an incident or near miss (audited incident_report)"
)
def report_incident(req: IncidentRequest, request: Request) -> Incident:
    reporter = "anonymous" if req.anonymous else req.role
    payload = {
        "type": req.type,
        "severity": req.severity,
        "description": req.description,
        "reporter": reporter,
    }
    rec = add_record(deps.database(request), KIND, payload, visit_id=req.visit_id or "", status="open")
    _audit(
        request,
        reporter,
        "incident_report",
        req.visit_id or "",
        f"incident {rec.id}: {req.type}, {req.severity}",
    )
    return _incident(rec)


@router.get("/incidents", response_model=IncidentList, summary="Incidents, newest first, with a daily trend")
def incidents(request: Request) -> IncidentList:
    items = [_incident(r) for r in reversed(list_records(deps.database(request), KIND))]
    days = int(feature_cfg(get_settings(), "safetyboard").get("trend_days", 30))
    since = (dt.date.today() - dt.timedelta(days=days - 1)).isoformat()
    by_day: dict[str, Counter[str]] = {}
    for i in items:
        d = i.created_at.date().isoformat()
        if d >= since:
            by_day.setdefault(d, Counter())[i.severity] += 1
    return IncidentList(
        items=items,
        trend=[TrendDay(date=d, total=sum(c.values()), by_severity=dict(c)) for d, c in sorted(by_day.items())],
        by_type=dict(Counter(i.type for i in items)), by_status=dict(Counter(i.status for i in items)),
        types=_allowed("incident_types"), severities=_allowed("severities"), statuses=_allowed("review_statuses"),
    )  # fmt: skip


@router.post(
    "/incidents/{incident_id}/review",
    response_model=Incident,
    summary="Set an incident's review status (audited incident_review)",
    responses={404: {"description": "no such incident"}},
)
def review_incident(
    incident_id: Annotated[int, Path(ge=1)], req: ReviewRequest, request: Request
) -> Incident:
    db = deps.database(request)
    rec = get_record(db, incident_id)
    if rec is None or rec.kind != KIND:
        raise HTTPException(status_code=404, detail="no such incident")
    payload = {
        **rec.payload,
        "review_note": req.note,
        "reviewed_by": req.role,
        "reviewed_at": dt.datetime.now().isoformat(timespec="seconds"),
    }
    update_record(db, incident_id, status=req.status, payload=payload)
    _audit(
        request,
        req.role,
        "incident_review",
        rec.visit_id,
        f"incident {incident_id}: {rec.status} -> {req.status}",
    )
    updated = get_record(db, incident_id)
    assert updated is not None
    return _incident(updated)
