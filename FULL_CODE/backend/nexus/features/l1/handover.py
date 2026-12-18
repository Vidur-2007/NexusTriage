"""F2 doctor handover summary (docs/specs/features/01-LAPTOP-1-SPEC.md F2).

``handover_summary(record, result, item, actions)`` turns one triaged visit into seven short lines a nurse
reads to the doctor: who and how long they waited, the complaint in their words, red flags with the phrase
that raised them, cleaned vitals with their notes, the rules that fired, the suggestion (and any staff
change), and known conditions and medicines. A pure template: offline, no model and no LLM, so the same
inputs always give the same text.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from nexus.contracts import IntakeRecord, TriageResult, VitalReading
from nexus.db.queue import QueueItem

LANGUAGES = {
    "en": "English",
    "hinglish": "Hinglish",
    "hi-deva": "Hindi",
    "te-latn": "Telugu, Latin script",
    "ta-latn": "Tamil, Latin script",
    "bn-latn": "Bengali, Latin script",
    "mr-latn": "Marathi, Latin script",
}
ARRIVAL = {
    "walk-in": "walked in",
    "brought by family": "brought by family",
    "ambulance-referred": "by ambulance",
}
CHANGE = {"escalate": "escalation", "override": "override", "accept": "acceptance", "remeasure": "re-measure"}
EMPTY = {"", "-", "none", "nil", "na", "n/a", "no", "don't know", "dont know", "unknown"}


class StaffAction(BaseModel):
    """One nurse or doctor action on the visit (a row of the ``actions`` table)."""

    action: str
    actor_role: str
    before_level: str
    after_level: str
    reason: str = ""
    ts: datetime


class Handover(BaseModel):
    visit_id: str
    lines: list[str] = Field(description="the summary, one line each, in the order the doctor hears it")
    text: str = Field(description="the lines joined with newlines (what Copy puts on the clipboard)")
    generated_at: datetime


def _who(record: IntakeRecord, item: QueueItem | None, token: int | None) -> str:
    if record.age_months is not None and record.age_years < 2:
        age = f"{record.age_months} mo"
    else:
        age = str(record.age_years)
    sex = {"M": "M", "F": "F"}.get(record.sex, "other sex")
    parts = [f"{age} {sex}", ARRIVAL.get(record.arrival_mode, record.arrival_mode)]
    if item is not None:
        parts.append(
            "seen by the doctor" if item.status == "seen" else f"waiting {round(item.waited_min)} min"
        )
    line = ", ".join(parts)
    return f"{line} (token {token})" if token is not None else line


def _complaint(result: TriageResult, record: IntakeRecord, max_chars: int) -> str:
    text = re.sub(r"\s+", " ", result.text.original or record.chief_complaint or "").strip()
    if not text:
        return "C/O: none recorded"
    if len(text) > max_chars:
        text = text[: max_chars - 1].rstrip() + "…"
    language = LANGUAGES.get(result.text.language)
    return f'C/O: "{text}"' + (f" ({language})" if language else "")


def _flags(result: TriageResult, item: QueueItem | None) -> str:
    codes = list(item.red_flags) if item is not None and item.red_flags else list(result.red_flags)
    if not codes:
        return "Red flags: none"
    hits = {h.code: h for h in result.text.flags}
    parts = []
    for code in codes:
        hit = hits.get(code)
        if hit is not None and hit.phrase:
            parts.append(f'{code} (phrase "{hit.phrase}")')
        elif hit is not None and hit.source == "vital":
            parts.append(f"{code} (vitals)")
        else:
            parts.append(code)
    return "Red flags: " + ", ".join(parts)


def _num(value: float | None) -> str:
    return "" if value is None else f"{value:g}"


def _vital(label: str, unit: str, r: VitalReading | None) -> str:
    if r is None or r.state == "missing":
        return f"{label} missing"
    text = f"{label} {_num(r.value)}{unit}" if r.value is not None else f"{label} {_num(r.raw)} not used"
    return f"{text} ({r.note})" if r.note else text


def _vitals(result: TriageResult) -> str:
    rd = result.vitals.readings
    sys_, dia = rd.get("bp_systolic"), rd.get("bp_diastolic")
    if sys_ is None or dia is None or "missing" in (sys_.state, dia.state):
        bp = "BP missing"
    elif sys_.value is None or dia.value is None:
        bp = f"BP {_num(sys_.raw)}/{_num(dia.raw)} not used"
    else:
        bp = f"BP {_num(sys_.value)}/{_num(dia.value)}"
    notes = list(dict.fromkeys(r.note for r in (sys_, dia) if r is not None and r.note))
    if notes and bp != "BP missing":
        bp += f" ({'; '.join(notes)})"
    parts = [
        bp,
        _vital("HR", "", rd.get("pulse_bpm")),
        _vital("T", " °C", rd.get("temp_c")),
        _vital("SpO2", "%", rd.get("spo2_pct")),
    ]
    return "Vitals: " + ", ".join(parts)


def _rules(result: TriageResult) -> str:
    hits = result.rule_floor.hits
    if not hits:
        return "No escalation rule fired"
    return "Rules fired: " + ", ".join(f"{h.rule_id} ({h.primer_ref})" for h in hits)


def _level(level: str) -> str:
    return "ABSTAIN (nurse now)" if level == "ABSTAIN" else f"Level {level}"


def _suggested(result: TriageResult, item: QueueItem | None, actions: Sequence[StaffAction]) -> str:
    level = str(result.level)
    if level == "ABSTAIN":
        line = f"Suggested: ABSTAIN, nurse to assess now ({result.gate.reason or result.decision.reason})"
    else:
        ex = result.explanation
        basis = (
            f"{ex.confidence_band} confidence, {ex.agreement.split(':')[0].strip()}"
            if ex
            else "no explanation"
        )
        line = f"Suggested: Level {level}, {result.department or 'department not set'} ({basis})"
    now = str(item.level) if item is not None else level
    if now != level:
        change = next((a for a in reversed(actions) if a.after_level == now and a.before_level != now), None)
        if change is None:
            line += f". Now: {_level(now)} (kept from an earlier, more urgent triage)"
        else:
            how = f"{change.actor_role} {CHANGE.get(change.action, change.action)}"
            why = f' ("{change.reason.strip()}")' if change.reason.strip() else ""
            line += f". Now: {_level(now)} after {how}{why}"
    return line


def _list(value: str | None) -> str:
    items = [p.strip() for p in re.split(r"[;,]", value or "") if p.strip()]
    items = [p for p in items if p.lower() not in EMPTY]
    return ", ".join(items) if items else "none recorded"


def handover_summary(
    record: IntakeRecord,
    result: TriageResult,
    item: QueueItem | None,
    actions: Sequence[StaffAction],
    *,
    cfg: dict[str, Any] | None = None,
    token: int | None = None,
    now: datetime | None = None,
) -> Handover:
    """The handover lines for one visit (``cfg`` is ``config/features/handover.yaml``)."""
    cfg = cfg or {}
    lines = [
        _who(record, item, token),
        _complaint(result, record, int(cfg.get("max_complaint_chars", 160))),
        _flags(result, item),
        _vitals(result),
        _rules(result),
        _suggested(result, item, actions),
        f"Known: {_list(record.known_conditions)} · Meds: {_list(record.current_medications)}",
    ]
    if cfg.get("include_similar_cases") and result.explanation and result.explanation.similar_cases:
        similar = result.explanation.similar_cases[:3]
        lines.append("Similar past cases: " + ", ".join(f"{c.visit_id} (Level {c.level})" for c in similar))
    return Handover(
        visit_id=result.visit_id, lines=lines, text="\n".join(lines), generated_at=now or datetime.now()
    )
