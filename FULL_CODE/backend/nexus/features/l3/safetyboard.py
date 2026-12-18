"""Patient-safety board and incidents (L3 spec F38; catalogue 330, 333, 336).

Each section reads one source and says so; a section whose source has no rows for the day is
``available: false`` ("no data yet") instead of showing zeros:

- alerts (L1's ``alerts``), time to first assessment for Level 1-2 (queue arrival -> first call or staff
  action, from ``tokens`` and ``actions``), overdue and unattended now (the live queue), re-check
  compliance (L2's ``/api/reassess/compliance`` when installed), missed tokens and left without being
  seen (``tokens``), rule hits that day vs the holdout run (``triage_history`` vs ``rule_hits.json``).
"""

from __future__ import annotations

import datetime as dt
import json
import statistics
from collections import Counter
from datetime import datetime
from typing import Any, Literal

import httpx
from fastapi import FastAPI
from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.api.store import rule_hits
from nexus.config import Settings
from nexus.db.models import ActionRow, AlertRow, QueueItemRow, TokenRow, TriageHistoryRow
from nexus.db.queue import to_item
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.opsdata import load_visits

EMERGENCY = {"1", "2"}
FIRST_CONTACT = {"call", "accept", "escalate", "override", "seen"}


class Metric(BaseModel):
    key: str
    value: float | int | str | None
    unit: str = ""


class RuleRate(BaseModel):
    rule_id: str
    day: int
    day_per_100: float
    holdout_per_100: float | None


class Section(BaseModel):
    key: Literal["alerts", "first_assessment", "overdue", "unattended", "recheck", "tokens", "rule_hits"]
    source: str
    available: bool
    reason: str = ""
    metrics: list[Metric] = Field(default_factory=list)
    rules: list[RuleRate] = Field(default_factory=list)
    simulated: bool = False


class SafetyBoard(BaseModel):
    date: str
    now: str
    sections: list[Section]


def _scfg(cfg: Settings) -> dict[str, Any]:
    return feature_cfg(cfg, "safetyboard")


def _median(xs: list[float]) -> float | None:
    return round(statistics.median(xs), 1) if xs else None


def _p90(xs: list[float]) -> float | None:
    if not xs:
        return None
    s = sorted(xs)
    return round(s[min(len(s) - 1, int(0.9 * len(s)))], 1)


def _alerts(s: Any, day: str) -> Section:
    rows = [a for a in s.scalars(select(AlertRow)) if a.raised_at.date().isoformat() == day]
    if not rows:
        return Section(
            key="alerts", source="alerts", available=False, reason="no alerts recorded for this day"
        )
    acked = [a for a in rows if a.acked_at]
    mins = [(a.acked_at - a.raised_at).total_seconds() / 60 for a in acked if a.acked_at]
    return Section(key="alerts", source="alerts", available=True, simulated=any(a.simulated for a in rows), metrics=[
        Metric(key="raised", value=len(rows)), Metric(key="acknowledged", value=len(acked)),
        Metric(key="escalated", value=sum(1 for a in rows if a.escalated_at)),
        Metric(key="open", value=sum(1 for a in rows if a.status == "open")),
        Metric(key="median_ack", value=_median(mins), unit="min"),
        Metric(key="simulated_alerts", value=sum(1 for a in rows if a.simulated)),
    ])  # fmt: skip


def _first_contact(s: Any, ids: set[str]) -> dict[str, datetime]:
    first: dict[str, datetime] = {}
    for t in s.scalars(select(TokenRow).where(TokenRow.visit_id.in_(ids))):
        if t.called_at:
            first[t.visit_id] = t.called_at
    for a in s.scalars(select(ActionRow).where(ActionRow.visit_id.in_(ids))):
        if a.action in FIRST_CONTACT and (a.visit_id not in first or a.ts < first[a.visit_id]):
            first[a.visit_id] = a.ts
    return first


def _first_assessment(s: Any, queue: list[QueueItemRow], target: float) -> Section:
    em = [q for q in queue if q.level in EMERGENCY or q.triaged_level in EMERGENCY]
    if not em:
        return Section(
            key="first_assessment",
            source="queue, tokens, actions",
            available=False,
            reason="no Level 1-2 patients in the queue for this day",
        )
    first = _first_contact(s, {q.visit_id for q in em})
    mins = [
        max(0.0, (first[q.visit_id] - q.arrival_ts).total_seconds() / 60) for q in em if q.visit_id in first
    ]
    return Section(key="first_assessment", source="queue, tokens, actions", available=True, metrics=[
        Metric(key="patients", value=len(em)), Metric(key="assessed", value=len(mins)),
        Metric(key="median", value=_median(mins), unit="min"), Metric(key="p90", value=_p90(mins), unit="min"),
        Metric(key="within_target", value=round(sum(m <= target for m in mins) / len(mins), 3) if mins else None, unit="share"),
        Metric(key="target", value=target, unit="min"),
    ])  # fmt: skip


def _overdue(queue: list[QueueItemRow], cfg: Settings, now: datetime) -> Section:
    waiting = [to_item(q, cfg.policy, now) for q in queue if q.status == "waiting" and q.arrival_ts <= now]
    if not waiting:
        return Section(
            key="overdue", source="queue", available=False, reason="nobody waiting in the queue now"
        )
    over = Counter(str(i.level) for i in waiting if i.overdue)
    return Section(key="overdue", source="queue", available=True, metrics=[
        Metric(key="waiting", value=len(waiting)), Metric(key="overdue", value=sum(over.values())),
        *[Metric(key=f"overdue_level_{lv}", value=over.get(lv, 0)) for lv in ("1", "2", "ABSTAIN", "3")],
    ])  # fmt: skip


def _unattended(s: Any, queue: list[QueueItemRow], now: datetime, limit: float) -> Section:
    em = [q for q in queue if q.status == "waiting" and q.level in EMERGENCY and q.arrival_ts <= now]
    if not em:
        return Section(
            key="unattended",
            source="queue, actions",
            available=False,
            reason="no Level 1-2 patients waiting now",
        )
    touched = set(_first_contact(s, {q.visit_id for q in em}))
    late = [q for q in em if q.visit_id not in touched and (now - q.arrival_ts).total_seconds() / 60 > limit]
    return Section(key="unattended", source="queue, actions", available=True, metrics=[
        Metric(key="waiting_emergencies", value=len(em)), Metric(key="unattended", value=len(late)), Metric(key="limit", value=limit, unit="min"),
    ])  # fmt: skip


def _tokens(s: Any, day: str, queue: dict[str, QueueItemRow], lwbs: int) -> Section:
    toks = list(s.scalars(select(TokenRow).where(TokenRow.opd_date == day)))
    if not toks:
        return Section(key="tokens", source="tokens", available=False, reason="no tokens issued for this day")
    missed = [t for t in toks if t.missed_count > 0]
    left = [
        t
        for t in toks
        if t.missed_count >= lwbs and (q := queue.get(t.visit_id)) is not None and q.status != "seen"
    ]
    return Section(key="tokens", source="tokens", available=True, metrics=[
        Metric(key="tokens", value=len(toks)), Metric(key="missed", value=len(missed)),
        Metric(key="left_without_being_seen", value=len(left)), Metric(key="lwbs_missed_calls", value=lwbs),
    ])  # fmt: skip


def _rules(s: Any, cfg: Settings, day: str) -> Section:
    hist = [h for h in s.scalars(select(TriageHistoryRow)) if h.created_at.date().isoformat() == day]
    if not hist:
        return Section(
            key="rule_hits",
            source="triage_history vs holdout run",
            available=False,
            reason="no triages recorded on this day",
        )
    counts: Counter[str] = Counter()
    for h in hist:
        result = json.loads(h.result_json)
        counts.update({hit["rule_id"] for hit in (result.get("rule_floor") or {}).get("hits", [])})
    holdout = rule_hits(cfg) or {}
    n_hold: int | None = None
    if holdout:  # only then are the holdout visits needed
        v = load_visits(cfg)
        sp = cfg.paths.splits["holdout"]
        n_hold = (
            int(((v["opd_date"] >= sp.start.isoformat()) & (v["opd_date"] <= sp.end.isoformat())).sum())
            or None
        )
    rules = [
        RuleRate(
            rule_id=r,
            day=counts.get(r, 0),
            day_per_100=round(100 * counts.get(r, 0) / len(hist), 2),
            holdout_per_100=round(100 * holdout[r] / n_hold, 2) if (n_hold and r in holdout) else None,
        )
        for r in sorted(set(counts) | set(holdout), key=lambda r: (-counts.get(r, 0), -holdout.get(r, 0), r))
    ]
    return Section(key="rule_hits", source="triage_history vs holdout run", available=True,
                   metrics=[Metric(key="triages", value=len(hist)), Metric(key="holdout_rows", value=n_hold)], rules=rules[:15])  # fmt: skip


async def _recheck(app: FastAPI, day: str) -> Section:
    path = "/api/reassess/compliance"
    if not any(getattr(r, "path", "") == path for r in app.routes):
        return Section(
            key="recheck",
            source="L2 re-check reminders",
            available=False,
            reason="re-check reminders (L2) are not installed on this server",
        )
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://board") as client:
        res = await client.get(path, params={"date": day})
    body: Any = res.json() if res.status_code == 200 else None
    if not isinstance(body, dict):
        return Section(
            key="recheck",
            source="L2 re-check reminders",
            available=False,
            reason="no re-check data for this day",
        )
    metrics = [
        Metric(key=str(k), value=v)
        for k, v in body.items()
        if isinstance(v, int | float | str) and not isinstance(v, bool)
    ]
    return Section(key="recheck", source="L2 re-check reminders", available=bool(metrics), metrics=metrics,
                   reason="" if metrics else "no re-check data for this day")  # fmt: skip


async def board(app: FastAPI, cfg: Settings, day: dt.date, now: datetime) -> SafetyBoard:
    """Every section for ``day``; the live sections (overdue, unattended) use the queue clock's ``now``."""
    sc = _scfg(cfg)
    iso = day.isoformat()
    with app.state.db.sessions() as s:
        queue = [q for q in s.scalars(select(QueueItemRow)) if q.arrival_ts.date().isoformat() == iso]
        sections = [
            _alerts(s, iso),
            _first_assessment(s, queue, float(sc.get("first_assessment_target_min", 15))),
            _overdue(queue, cfg, now),
            _unattended(s, queue, now, float(sc.get("unattended_min", 10))),
            _tokens(s, iso, {q.visit_id: q for q in queue}, int(sc.get("lwbs_missed_calls", 3))),
            _rules(s, cfg, iso),
        ]
    sections.insert(4, await _recheck(app, iso))
    return SafetyBoard(date=iso, now=now.isoformat(timespec="seconds"), sections=sections)


__all__ = ["Metric", "RuleRate", "SafetyBoard", "Section", "board"]
