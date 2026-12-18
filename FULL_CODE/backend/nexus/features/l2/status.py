"""Patient status page (F30): what a patient may see about their own token, and their feedback.

``PatientStatus`` forbids extra fields and has no field for a complaint, level, flag or vital, so the
public page cannot show one. It gives the state (waiting, called, missed, seen, left), people ahead and
the F4 wait band while waiting, the room once called, the rooms now calling, and, only after the nurse
accepted the triage, the department the patient will most likely go to with simulated directions
(``config/features/status.yaml``). After the visit a three-question feedback form is stored as
``feature_records(kind=feedback)``; ``feedback_summary`` feeds L3's ops page.
"""

from __future__ import annotations

from datetime import date, datetime
from statistics import mean
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import ActionRow, QueueItemRow, TokenRow
from nexus.db.queue import QueueError, list_queue
from nexus.db.records import add_record, list_records
from nexus.features.l2._config import feature_config
from nexus.features.l2.delays import DelayReason, delay_reasons
from nexus.features.l2.tokens import MISSED_KIND, NowCalling, recent_calls
from nexus.features.l2.waits import predict_waits

FEEDBACK_KIND = "feedback"
State = Literal["waiting", "called", "missed", "seen", "left"]


class Direction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    room: str
    floor: int
    en: str
    te: str
    hi: str


class StatusConfig(BaseModel):
    enabled: bool = True
    poll_s: int = 10
    feedback_comment_max: int = 300
    directions: dict[str, Direction] = Field(default_factory=dict)


class WaitBand(BaseModel):
    model_config = ConfigDict(extra="forbid")

    p10: float
    p50: float
    p90: float


class PatientStatus(BaseModel):
    """Only non-clinical fields: never a complaint, level, red flag or vital."""

    model_config = ConfigDict(extra="forbid")

    token: int
    date: date
    state: State
    people_ahead: int | None = Field(description="patients to be called before this one (while waiting)")
    wait: WaitBand | None = Field(description="F4 expected wait band in minutes (while waiting)")
    room: str = Field(description="simulated room, once called")
    missed_count: int
    now_calling: list[NowCalling]
    department: str | None = Field(description="only after the nurse accepted the triage; never the level")
    directions: Direction | None = Field(description="simulated room and floor for that department")
    feedback_open: bool = Field(description="the visit is over and no feedback was given yet")
    delay_reasons: list[DelayReason] = Field(
        default_factory=list, description="F34: counts only, while waiting"
    )
    poll_s: int
    updated_at: datetime


class FeedbackIn(BaseModel):
    wait: int = Field(
        ge=1, le=3, description="1 unhappy, 2 neutral, 3 happy: the wait compared with what we said"
    )
    staff: int = Field(ge=1, le=3, description="staff were kind and clear")
    clear: int = Field(ge=1, le=3, description="I understood what happens next")
    comment: str = ""
    complaint: bool = Field(default=False, description="the patient wants this treated as a complaint")
    lang: Literal["en", "hi", "te"] = "en"


class FeedbackOut(BaseModel):
    id: int
    created_at: datetime


class QuestionSummary(BaseModel):
    mean: float | None = Field(description="1 to 3")
    happy_pct: float | None


class FeedbackSummary(BaseModel):
    """For L3's ops page. Counts and averages only (comments stay in feature_records)."""

    n: int
    questions: dict[str, QuestionSummary]
    complaints: int
    with_comment: int
    by_date: dict[str, int]


def status_config(cfg: Settings) -> StatusConfig:
    """``config/features/status.yaml``."""
    return StatusConfig.model_validate(feature_config(cfg, "status", {}))


def _find(db: Database, token: int, day: date) -> tuple[str, QueueItemRow] | None:
    with db.sessions() as s:
        vid = s.scalars(
            select(TokenRow.visit_id).where(TokenRow.opd_date == day.isoformat(), TokenRow.token_no == token)
        ).first()
        row = s.get(QueueItemRow, vid) if vid else None
        if vid is None or row is None:
            return None
        s.expunge(row)
        return vid, row


def _accepted(db: Database, visit_id: str) -> bool:
    with db.sessions() as s:
        hit = s.scalars(
            select(ActionRow.id).where(ActionRow.visit_id == visit_id, ActionRow.action == "accept").limit(1)
        ).first()
    return hit is not None


def _state(db: Database, visit_id: str, row: QueueItemRow, token: TokenRow) -> State:
    misses = list_records(db, MISSED_KIND, visit_id=visit_id)
    if row.status == "seen":
        return "left" if misses and misses[-1].payload.get("final") else "seen"
    if token.called_at is not None:
        return "called"
    return "missed" if misses else "waiting"


def _now_calling(db: Database) -> list[NowCalling]:
    latest: dict[str, NowCalling] = {}
    for c in recent_calls(db):
        if c.room not in latest or c.called_at > latest[c.room].called_at:
            latest[c.room] = NowCalling(token=c.token, room=c.room, called_at=c.called_at)
    return sorted(latest.values(), key=lambda c: c.called_at, reverse=True)


def patient_status(db: Database, token: int, day: date, now: datetime, cfg: Settings) -> PatientStatus:
    """The patient-facing status of token ``token`` on ``day``. Raises ``QueueError`` 404 if unknown."""
    found = _find(db, token, day)
    if found is None:
        raise QueueError(404, f"no token {token} on {day.isoformat()}")
    vid, row = found
    with db.sessions() as s:
        tok = s.get(TokenRow, vid)
        if tok is None:
            raise QueueError(404, f"no token {token} on {day.isoformat()}")
        s.expunge(tok)
    state = _state(db, vid, row, tok)
    ahead: int | None = None
    band: WaitBand | None = None
    reasons: list[DelayReason] = []
    if state in ("waiting", "missed"):
        items = list_queue(db, cfg.policy, now)
        order = [it.visit_id for it in items if it.status not in ("called", "seen")]
        ahead = order.index(vid) if vid in order else None
        reasons = delay_reasons(vid, items, now, cfg, db)
        est = predict_waits(items, now, cfg).get(vid)
        if est is not None:
            band = WaitBand(
                p10=round(est.minutes_p10, 1), p50=round(est.minutes_p50, 1), p90=round(est.minutes_p90, 1)
            )
    sc = status_config(cfg)
    dept = row.department if _accepted(db, vid) and row.department else None
    done = state in ("seen", "left")
    given = bool(list_records(db, FEEDBACK_KIND, visit_id=vid))
    return PatientStatus(
        token=token, date=day, state=state, people_ahead=ahead, wait=band,
        room=tok.room if state == "called" else "", missed_count=tok.missed_count,
        now_calling=_now_calling(db), department=dept, directions=sc.directions.get(dept) if dept else None,
        feedback_open=done and not given, delay_reasons=reasons, poll_s=sc.poll_s, updated_at=now,
    )  # fmt: skip


def save_feedback(db: Database, token: int, day: date, body: FeedbackIn, cfg: Settings) -> FeedbackOut:
    """Store the patient's feedback once, after the visit. 404 unknown token, 409 too early or twice, 422 long."""
    found = _find(db, token, day)
    if found is None:
        raise QueueError(404, f"no token {token} on {day.isoformat()}")
    vid, row = found
    if row.status != "seen":
        raise QueueError(409, "feedback opens after the visit")
    if list_records(db, FEEDBACK_KIND, visit_id=vid):
        raise QueueError(409, "feedback for this visit was already given")
    limit = status_config(cfg).feedback_comment_max
    if len(body.comment) > limit:
        raise QueueError(422, f"the comment is longer than {limit} characters")
    rec = add_record(db, FEEDBACK_KIND, {**body.model_dump(), "comment": body.comment.strip(), "token": token,
                                          "date": day.isoformat()}, visit_id=vid)  # fmt: skip
    return FeedbackOut(id=rec.id, created_at=rec.created_at)


def feedback_summary(db: Database) -> FeedbackSummary:
    """Counts and averages of all feedback (1 unhappy .. 3 happy)."""
    records = list_records(db, FEEDBACK_KIND)
    questions: dict[str, QuestionSummary] = {}
    for q in ("wait", "staff", "clear"):
        values = [int(r.payload[q]) for r in records if q in r.payload]
        questions[q] = QuestionSummary(
            mean=round(mean(values), 2) if values else None,
            happy_pct=round(100 * sum(v == 3 for v in values) / len(values), 1) if values else None,
        )
    by_date: dict[str, int] = {}
    for r in records:
        d = str(r.payload.get("date", ""))
        by_date[d] = by_date.get(d, 0) + 1
    return FeedbackSummary(
        n=len(records), questions=questions, complaints=sum(bool(r.payload.get("complaint")) for r in records),
        with_comment=sum(bool(r.payload.get("comment")) for r in records), by_date=by_date,
    )  # fmt: skip


__all__ = [
    "FEEDBACK_KIND",
    "Direction",
    "FeedbackIn",
    "FeedbackOut",
    "FeedbackSummary",
    "PatientStatus",
    "feedback_summary",
    "patient_status",
    "save_feedback",
    "status_config",
]
