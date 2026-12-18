"""Daily OPD briefing (L3 spec F21; catalogue 172: doubles as the shift handover record).

Printable A4 HTML in the triage slip's style: the day from the ops data (arrivals, peak hour, level mix,
emergencies and the FCFS vs Nexus emergency wait from the simulator, abstains, top departments), overload
episodes (F9, by queue time), trend spikes (F20), alert statistics (L1's ``alerts`` table), re-check
compliance (L2's endpoint, when it exists), model monitoring (F24, when present) and "open at close"
(waiting patients, open referrals, pending tasks, unacknowledged alerts). A section whose source has no
rows is left out. Every value is HTML-escaped.
"""

from __future__ import annotations

import datetime as dt
import importlib
import json
import logging
import statistics
from collections.abc import Awaitable, Callable, Sequence
from html import escape
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import select

from nexus.config import Settings
from nexus.db.models import AlertRow, FeatureRecordRow, IntakeRecordRow, QueueItemRow
from nexus.db.queue import to_item
from nexus.features.l3.ops import OpsDay, ops_day
from nexus.features.l3.overload import EPISODE_KIND
from nexus.features.l3.trends import trends

log = logging.getLogger(__name__)
Section = Callable[[], Awaitable[str]]
CLOSED = {"done", "closed", "completed", "cancelled", "canceled", "resolved", "accepted", "rejected"}
CSS = """
body{font-family:system-ui,Segoe UI,Arial,sans-serif;margin:24px;color:#111;max-width:820px}
h1{font-size:20px;margin:0 0 2px} h2{font-size:14px;margin:16px 0 4px;border-bottom:1px solid #ddd;padding-bottom:2px}
.muted{color:#555;font-size:12px} .sim{display:inline-block;border:1px solid #7b1fa2;color:#7b1fa2;border-radius:9px;padding:0 6px;font-size:10px}
table{border-collapse:collapse;width:100%;font-size:12px;margin:4px 0 8px} td,th{border:1px solid #ccc;padding:3px 6px;text-align:left}
.kpis{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0} .kpi{border:1px solid #ccc;border-radius:6px;padding:6px 10px;min-width:120px}
.kpi b{display:block;font-size:18px} .disclaimer{font-size:11px;color:#444;margin-top:18px}
@media print{button{display:none} body{margin:0} @page{size:A4;margin:12mm}}
"""


def _pct(share: float) -> str:
    return f"{share:.1%}" if share < 0.1 else f"{share:.0%}"


def _e(value: object) -> str:
    return escape(str(value), quote=True)


def _table(head: list[str], rows: Sequence[Sequence[object]]) -> str:
    th = "".join(f"<th>{_e(h)}</th>" for h in head)
    body = "".join("<tr>" + "".join(f"<td>{_e(c)}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr>{th}</tr>{body}</table>"


def _day_sections(day: OpsDay) -> str:
    peak = "—" if day.peak_hour.hour is None else f"{day.peak_hour.hour:02d}:00 ({day.peak_hour.count})"
    kpis = [("Arrivals", day.arrivals.value), ("Peak hour", peak), ("Emergencies (L1–2)", day.emergencies.value),
            ("Abstains (nurse now)", day.abstains.value)]  # fmt: skip
    html = (
        '<div class="kpis">'
        + "".join(f'<div class="kpi">{_e(k)}<b>{_e(v)}</b></div>' for k, v in kpis)
        + "</div>"
    )
    html += '<p class="muted">Arrivals and hours: pack. Levels, departments, emergencies, abstains: our pipeline.</p>'
    w = day.fcfs_vs_nexus
    if w is not None:
        html += (
            "<h2>Emergency wait, median (simulated, 2 doctors) <span class=sim>simulated</span></h2>"
            + _table(
                ["", "FCFS", "Nexus"],
                [
                    ["Level 1–2 median, min", w.emergency_median.fcfs, w.emergency_median.nexus],
                    ["All patients p90, min", w.all_p90.fcfs, w.all_p90.nexus],
                ],
            )
        )
    if day.level_mix.items:
        html += "<h2>Level mix</h2>" + _table(
            ["Level", "Patients", "Share"], [[c.key, c.count, _pct(c.share)] for c in day.level_mix.items]
        )
    if day.department_load.items:
        top = day.department_load.items[:5]
        html += "<h2>Top departments</h2>" + _table(
            ["Department", "Patients", "Share"], [[c.key, c.count, _pct(c.share)] for c in top]
        )
    return html


def render_page(date: str, sections: list[str], generated: dt.datetime) -> str:
    """The whole document around the non-empty sections."""
    body = "".join(s for s in sections if s)
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>OPD briefing {_e(date)}</title><style>{CSS}</style></head>
<body><button onclick="window.print()">Print</button>
<h1>Daily OPD briefing · {_e(date)}</h1>
<p class="muted">Generated {_e(generated.strftime("%Y-%m-%d %H:%M"))}. Also the shift handover record. Sections without data are left out.</p>
{body}
<p class="disclaimer">Clinician-assisting tool: staff decide. Synthetic data, not for clinical use. Numbers marked
<span class=sim>simulated</span> come from the queue simulator or team-chosen settings, not from the hospital.</p>
</body></html>"""


async def render_briefing(app: FastAPI, cfg: Settings, date: str) -> str:
    """The briefing for ``date`` (YYYY-MM-DD). Raises ``LookupError`` when the pack has no such day."""
    from nexus.api import sim as sim_api  # late: nexus.api imports this module's router

    day = await run_in_threadpool(ops_day, cfg, date)
    try:
        waits = await run_in_threadpool(sim_api.simulation, dt.date.fromisoformat(date), 2)
        from nexus.features.l3.ops import PolicyPair, WaitCompare

        day.fcfs_vs_nexus = WaitCompare(
            doctors=2,
            emergency_median=PolicyPair(fcfs=waits.fcfs.emergency_wait_median_min, nexus=waits.nexus.emergency_wait_median_min),
            all_p90=PolicyPair(fcfs=waits.fcfs.all_wait_p90_min, nexus=waits.nexus.all_wait_p90_min),
        )  # fmt: skip
    except Exception:  # the briefing still prints without the simulator
        log.exception("briefing: simulation for %s failed", date)
    sections: list[Section] = [
        lambda: _const(_day_sections(day)),
        lambda: run_in_threadpool(_overload, app, date),
        lambda: run_in_threadpool(_spikes, cfg, date),
        lambda: run_in_threadpool(_alerts, app, date),
        lambda: _recheck(app, date),
        lambda: run_in_threadpool(_monitor, app, cfg, date),
        lambda: run_in_threadpool(_open_at_close, app, cfg),
    ]
    out: list[str] = []
    for make in sections:
        try:
            out.append(await make())
        except Exception:  # one broken section must not lose the handover record
            log.exception("briefing section failed")
    return render_page(date, out, dt.datetime.now())


async def _const(html: str) -> str:
    return html


def _overload(app: FastAPI, date: str) -> str:
    with app.state.db.sessions() as s:
        rows = s.scalars(
            select(FeatureRecordRow)
            .where(FeatureRecordRow.kind == EPISODE_KIND)
            .order_by(FeatureRecordRow.id)
        )
        eps = [json.loads(r.payload_json) for r in rows]
    eps = [e for e in eps if str(e.get("queue_time", "")).startswith(date)]
    if not eps:
        return ""
    rows_out = [
        [
            str(e["queue_time"])[11:16],
            e["department"],
            f"{e['before']} → {e['after']}",
            e["in_window"],
            f"{e['capacity']:g}",
        ]
        for e in eps
    ]
    return "<h2>Department overload episodes <span class=sim>capacity simulated</span></h2>" + _table(
        ["Queue time", "Department", "Status", "In the last hour", "Capacity"], rows_out
    )


def _spikes(cfg: Settings, date: str) -> str:
    start = (dt.date.fromisoformat(date) - dt.timedelta(days=21)).isoformat()
    try:
        t = trends(cfg, start, date)
    except LookupError:
        return ""
    rows = [[s.key.replace("_", " "), p.count, f"{p.rate:.2f}", "" if p.threshold is None else f"{p.threshold:.2f}"]
            for s in t.series for p in s.points if p.date == date and p.spike]  # fmt: skip
    if not rows:
        return ""
    return (
        "<h2>Trend spikes today</h2>"
        + _table(["Series", "Visits", "Per 100 arrivals", "Band top"], rows)
        + f'<p class="muted">{_e(t.spike_rule)}</p>'
    )


def _alerts(app: FastAPI, date: str) -> str:
    with app.state.db.sessions() as s:
        rows = [a for a in s.scalars(select(AlertRow)) if a.raised_at.date().isoformat() == date]
    if not rows:
        return ""
    acked = [a for a in rows if a.acked_at is not None]
    ack_min = [(a.acked_at - a.raised_at).total_seconds() / 60 for a in acked if a.acked_at]
    data: list[list[object]] = [["Raised", len(rows)], ["Acknowledged", len(acked)], ["Escalated", sum(1 for a in rows if a.escalated_at)],
            ["Median time to acknowledge, min", f"{statistics.median(ack_min):.1f}" if ack_min else "—"],
            ["Simulated (demo) alerts", sum(1 for a in rows if a.simulated)]]  # fmt: skip
    return "<h2>Emergency alerts</h2>" + _table(["", ""], data)


async def _recheck(app: FastAPI, date: str) -> str:
    path = "/api/reassess/compliance"
    if not any(getattr(r, "path", "") == path for r in app.routes):
        return ""
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://briefing"
    ) as client:
        res = await client.get(path, params={"date": date})
    if res.status_code != 200:
        return ""
    body: Any = res.json()
    scalars = (
        [[k.replace("_", " "), v] for k, v in body.items() if isinstance(v, str | int | float | bool)]
        if isinstance(body, dict)
        else []
    )
    return "<h2>Re-check compliance</h2>" + _table(["", ""], scalars) if scalars else ""


def _monitor(app: FastAPI, cfg: Settings, date: str) -> str:
    try:
        monitor = importlib.import_module("nexus.features.l3.monitor")  # F24
    except ImportError:
        return ""
    summary: Callable[[FastAPI, Settings], list[list[object]]] | None = getattr(
        monitor, "briefing_rows", None
    )
    rows = summary(app, cfg) if summary else []
    return "<h2>Model monitoring</h2>" + _table(["Check", "Status", "Detail"], rows) if rows else ""


def _open_at_close(app: FastAPI, cfg: Settings) -> str:
    now: dt.datetime = app.state.clock.now()
    with app.state.db.sessions() as s:
        waiting = [
            r
            for r in s.scalars(select(QueueItemRow).where(QueueItemRow.status == "waiting"))
            if r.arrival_ts <= now
        ]
        complaints = {
            r.visit_id: str(json.loads(r.record_json).get("chief_complaint", ""))
            for r in s.scalars(
                select(IntakeRecordRow).where(IntakeRecordRow.visit_id.in_([w.visit_id for w in waiting]))
            )
        }
        records = list(
            s.scalars(select(FeatureRecordRow).where(FeatureRecordRow.kind.in_(["referral", "task"])))
        )
        open_alerts = list(s.scalars(select(AlertRow).where(AlertRow.acked_at.is_(None))))
    html = ""
    if waiting:
        items = sorted((to_item(r, cfg.policy, now) for r in waiting), key=lambda i: -i.waited_min)
        rows = [
            [
                i.visit_id,
                i.level,
                i.department,
                f"{i.waited_min:.0f}",
                "yes" if i.overdue else "",
                complaints.get(i.visit_id, "")[:80],
            ]
            for i in items[:30]
        ]
        more = f'<p class="muted">… and {len(items) - 30} more.</p>' if len(items) > 30 else ""
        html += (
            f"<h3>Waiting patients ({len(items)})</h3>"
            + _table(["Visit", "Level", "Department", "Waited, min", "Overdue", "Complaint"], rows)
            + more
        )
    for kind, label in (("referral", "Open referrals"), ("task", "Pending tasks")):
        mine = [r for r in records if r.kind == kind and r.status.lower() not in CLOSED]
        if mine:
            html += f"<h3>{label} ({len(mine)})</h3>" + _table(
                ["Visit", "Status", "Since"],
                [[r.visit_id, r.status, r.created_at.strftime("%H:%M")] for r in mine[:20]],
            )
    if open_alerts:
        html += f"<h3>Unacknowledged alerts ({len(open_alerts)})</h3>" + _table(
            ["Visit", "Level", "Raised"],
            [[a.visit_id, a.level, a.raised_at.strftime("%H:%M")] for a in open_alerts[:20]],
        )
    if not html:
        return ""
    return (
        f'<h2>Open at close <span class="muted">(queue time {_e(now.strftime("%Y-%m-%d %H:%M"))})</span></h2>'
        + html
    )


__all__ = ["render_briefing", "render_page"]
