"""F28 visit history, vitals trend and deterioration check (01-LAPTOP-1-SPEC.md F28).

``visit_history(db, visit_id)`` lists every triage of a visit from ``triage_history`` (time, source,
level, red flags, cleaned vitals). ``deterioration(history, cfg)`` compares the latest triage with the first:
SpO2 drop, pulse rise, systolic drop, new fever (thresholds in ``config/features/emergency.yaml``) and new
red flags. It only finds; escalating is the nurse's one click on the existing, audited escalate action.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select

from nexus.contracts import TriageResult
from nexus.db import Database
from nexus.db.models import TriageHistoryRow

TREND = ("spo2_pct", "pulse_bpm", "bp_systolic", "bp_diastolic", "temp_c")


class HistoryEntry(BaseModel):
    at: datetime
    source: str
    level: str
    red_flags: list[str]
    vitals: dict[str, float | None]


class Finding(BaseModel):
    code: str
    vital: str | None
    before: float | None
    after: float | None
    message: str


class VisitHistory(BaseModel):
    visit_id: str
    entries: list[HistoryEntry]
    findings: list[Finding]
    since: datetime | None


def visit_history(db: Database, visit_id: str) -> list[HistoryEntry]:
    """Every triage of the visit, oldest first."""
    with db.sessions() as s:
        rows = s.execute(
            select(TriageHistoryRow.created_at, TriageHistoryRow.source, TriageHistoryRow.result_json)
            .where(TriageHistoryRow.visit_id == visit_id).order_by(TriageHistoryRow.id)
        ).all()  # fmt: skip
    out = []
    for at, source, raw in rows:
        r = TriageResult.model_validate_json(raw)
        vitals = {n: r.vitals.readings[n].value for n in TREND if n in r.vitals.readings}
        out.append(
            HistoryEntry(at=at, source=source, level=str(r.level), red_flags=r.red_flags, vitals=vitals)
        )
    return out


def _g(x: float) -> str:
    return f"{x:g}"


def deterioration(history: list[HistoryEntry], cfg: dict[str, Any]) -> list[Finding]:
    """What got worse between the first and the latest triage (empty with fewer than two)."""
    if len(history) < 2:
        return []
    t = cfg.get("deterioration", {})
    first, last = history[0], history[-1]

    def pair(name: str) -> tuple[float | None, float | None]:
        return first.vitals.get(name), last.vitals.get(name)

    out = []
    a, b = pair("spo2_pct")
    if a is not None and b is not None and a - b >= float(t.get("spo2_drop", 3)):
        out.append(
            Finding(code="spo2_drop", vital="spo2_pct", before=a, after=b, message=f"SpO2 {_g(a)} → {_g(b)}")
        )
    a, b = pair("pulse_bpm")
    if a is not None and b is not None and b - a >= float(t.get("pulse_rise", 20)):
        out.append(
            Finding(
                code="pulse_rise", vital="pulse_bpm", before=a, after=b, message=f"pulse {_g(a)} → {_g(b)}"
            )
        )
    a, b = pair("bp_systolic")
    if a is not None and b is not None and a - b >= float(t.get("systolic_drop", 20)):
        out.append(Finding(code="systolic_drop", vital="bp_systolic", before=a, after=b,
                           message=f"systolic BP {_g(a)} → {_g(b)}"))  # fmt: skip
    a, b = pair("temp_c")
    fever = float(t.get("fever_c", 38.0))
    if b is not None and b >= fever and (a is None or a < fever):
        out.append(Finding(code="new_fever", vital="temp_c", before=a, after=b,
                           message=f"new fever {_g(b)} °C" + (f" (was {_g(a)})" if a is not None else "")))  # fmt: skip
    for flag in [f for f in last.red_flags if f not in first.red_flags]:
        out.append(
            Finding(code="new_flag", vital=None, before=None, after=None, message=f"new red flag {flag}")
        )
    return out


def history_with_findings(db: Database, visit_id: str, cfg: dict[str, Any]) -> VisitHistory:
    """The history, the findings, and the time of the first triage they are measured from."""
    entries = visit_history(db, visit_id)
    findings = deterioration(entries, cfg)
    return VisitHistory(
        visit_id=visit_id, entries=entries, findings=findings, since=entries[0].at if findings else None
    )
