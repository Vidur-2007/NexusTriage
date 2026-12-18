"""``GET /api/queue/{visit_id}/slip``: a printable HTML triage slip for a queued visit (Wave 3).

Self-contained HTML with print CSS (A5-friendly, no scripts beyond a print button): level, department,
red flags, cleaned vitals with their notes, the rules that fired, the decision line and, when a nurse or
doctor changed the level, the current level next to the triaged one. Every value from the form is
HTML-escaped.
"""

from __future__ import annotations

from datetime import datetime
from html import escape

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import HTMLResponse

from nexus.api import deps, slip_extras
from nexus.config import get_settings
from nexus.contracts import TriageResult
from nexus.db.queue import QueueItem, get_item, get_result

router = APIRouter(tags=["queue"])

LEVEL_COLOURS = {
    "1": "#b00020",
    "2": "#e65100",
    "3": "#f9a825",
    "4": "#2e7d32",
    "5": "#1565c0",
    "ABSTAIN": "#6a1b9a",
}
LEVEL_NAMES = {
    "1": "Level 1: resuscitation, now",
    "2": "Level 2: emergency",
    "3": "Level 3: urgent",
    "4": "Level 4: less urgent",
    "5": "Level 5: non-urgent",
    "ABSTAIN": "ABSTAIN: cannot assess, nurse now",
}
CSS = """
body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:24px;color:#111;max-width:720px}
h1{font-size:18px;margin:0 0 4px} .muted{color:#555;font-size:12px}
.level{color:#fff;padding:10px 14px;border-radius:6px;font-size:22px;font-weight:700;margin:12px 0}
table{border-collapse:collapse;width:100%;font-size:13px;margin:6px 0 12px}
td,th{border:1px solid #ccc;padding:4px 6px;text-align:left} h2{font-size:14px;margin:14px 0 4px}
.warn{border:2px solid #b00020;padding:6px 10px;margin:10px 0} .disclaimer{font-size:11px;color:#444;margin-top:18px}
@media print{button{display:none} body{margin:8mm} @page{size:A5;margin:6mm}}
"""


def _fmt(value: float | None) -> str:
    return "" if value is None else f"{value:g}"


def _vitals(result: TriageResult) -> str:
    rows = "".join(
        f"<tr><td>{escape(r.name)}</td><td>{_fmt(r.raw)}</td><td>{_fmt(r.value)}</td>"
        f"<td>{escape(r.state)}</td><td>{escape(r.note)}</td></tr>"
        for r in result.vitals.readings.values()
    )
    return f"<table><tr><th>Vital</th><th>Recorded</th><th>Used</th><th>State</th><th>Note</th></tr>{rows}</table>"


def _rules(result: TriageResult) -> str:
    if not result.rule_floor.hits:
        return "<p>No escalation rule fired.</p>"
    rows = "".join(
        f"<tr><td>{escape(h.rule_id)}</td><td>{escape(h.reason)}</td><td>{escape(h.primer_ref)}</td></tr>"
        for h in result.rule_floor.hits
    )
    return f"<table><tr><th>Rule</th><th>Why</th><th>Primer</th></tr>{rows}</table>"


def render_slip(result: TriageResult, item: QueueItem | None, printed: datetime, extras: str = "") -> str:
    """The slip as one HTML document; ``extras`` (already escaped HTML from feature packs) follows "Decision"."""
    level = str(item.level if item else result.level)
    changed = item is not None and str(item.level) != str(result.level)
    flags = ", ".join(result.red_flags) or "none"
    reasons = result.explanation.reasons if result.explanation else []
    reasons_html = "".join(f"<li>{escape(r)}</li>" for r in reasons)
    arrival = item.arrival_ts.isoformat(sep=" ") if item else ""
    change_note = (
        f'<p class="warn">Changed by staff: triaged {escape(str(result.level))}, now {escape(level)} '
        f"(status: {escape(item.status)}).</p>"
        if changed and item
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Triage slip {escape(result.visit_id)}</title>
<style>{CSS}</style></head><body>
<button onclick="window.print()">Print</button>
<h1>Nexus Triage: triage slip</h1>
<div class="muted">Visit {escape(result.visit_id)} &middot; arrived {escape(arrival)} &middot; printed {printed:%Y-%m-%d %H:%M}</div>
<div class="level" style="background:{LEVEL_COLOURS.get(level, "#333")}">{escape(LEVEL_NAMES.get(level, level))}</div>
{change_note}
<p><b>Department:</b> {escape(item.department if item else result.department) or "&mdash; (nurse to assess)"}<br>
<b>Red flags:</b> {escape(flags)}<br>
<b>Complaint:</b> {escape(result.text.original)}</p>
<h2>Vitals</h2>{_vitals(result)}
<h2>Escalation rules</h2>{_rules(result)}
<h2>Decision</h2><p>{escape(result.decision.reason)}</p>
{extras}
{f"<h2>Reasons</h2><ul>{reasons_html}</ul>" if reasons_html else ""}
<p class="disclaimer">Clinician-assisting suggestion only: the triage nurse decides. Synthetic data, not for
clinical use. Pipeline {escape(result.versions.get("pipeline", ""))}, config {escape(result.versions.get("config", ""))},
models {escape(result.versions.get("models", ""))}.</p>
</body></html>
"""


@router.get(
    "/queue/{visit_id}/slip",
    response_class=HTMLResponse,
    summary="Printable triage slip (HTML) for a queued visit",
    responses={404: {"description": "visit not triaged through the queue"}},
)
def slip(visit_id: str, request: Request) -> HTMLResponse:
    db = deps.database(request)
    result = get_result(db, visit_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"{visit_id} has no stored triage")
    item = get_item(db, visit_id, get_settings().policy, deps.now(request))
    extras = slip_extras.render(result, item, request)
    return HTMLResponse(render_slip(result, item, deps.now(request), extras))
