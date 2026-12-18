"""OPD operations extras (L3 spec F45; catalogue 207-210).

- ``flow(cfg, date)``: patient flow for a pack day as Sankey nodes and links, arrival mode (pack) → level
  (our pipeline) → department (our pipeline; ``none`` when no department was given, i.e. ABSTAIN).
- ``summaries(cfg)``: week-by-week (Monday-start weeks) and calendar-month totals from the pack days;
  a week or month the pack only partly covers is marked ``partial``.
- ``measured_times(db, date)``: registration-to-call and call-to-seen minutes and consults per room from
  the live database (``queue_items.arrival_ts`` → ``tokens.called_at`` or the first ``call`` action →
  the ``seen`` action). These are real clicks in a demo, not pack data; without them it says so.
"""

from __future__ import annotations

import datetime as dt
import statistics
from collections import defaultdict
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import ActionRow, QueueItemRow, TokenRow
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.ops import LEVELS, ops_overview
from nexus.features.l3.opsdata import load_visits


class FlowNode(BaseModel):
    name: str
    stage: str = Field(description="mode (pack), level or department (our pipeline)")


class FlowLink(BaseModel):
    source: int = Field(description="index into nodes")
    target: int
    value: int


class Flow(BaseModel):
    date: str
    total: int
    nodes: list[FlowNode]
    links: list[FlowLink]
    sources: dict[str, str] = {"mode": "pack", "level": "pipeline", "department": "pipeline"}


class PeriodSummary(BaseModel):
    period: str = Field(description="week: Monday's date; month: YYYY-MM")
    start: str
    end: str
    days: int = Field(description="pack days in the period")
    partial: bool = Field(description="the pack covers only part of the period")
    arrivals: int = Field(description="pack")
    mean_per_day: float
    emergencies: int = Field(description="our pipeline")
    abstains: int = Field(description="our pipeline")
    busiest_day: str
    busiest_arrivals: int


class Summaries(BaseModel):
    weeks: list[PeriodSummary]
    months: list[PeriodSummary]


class Spread(BaseModel):
    n: int
    median: float | None
    p90: float | None


class RoomStat(BaseModel):
    room: str
    called: int
    consults: int = Field(description="seen after a call")
    median_consult_min: float | None = Field(description="call to seen")


class MeasuredTimes(BaseModel):
    date: str
    source: str = "queue"
    available: bool
    reason: str = ""
    patients: int = Field(description="queue items that arrived that day")
    registration_to_call: Spread
    call_to_seen: Spread
    rooms: list[RoomStat]


def flow(cfg: Settings, date: str) -> Flow:
    """Arrival mode → level → department counts for one pack day; ``LookupError`` when it has no visits."""
    v = load_visits(cfg, date)
    if v.empty:
        raise LookupError(f"no visits on {date}")
    min_link = int(feature_cfg(cfg, "ops").get("flow_min_link", 1))
    v = v.assign(
        mode=v["arrival_mode"].fillna("").astype(str).replace("", "unknown"),
        lvl=v["level"].astype(str),
        dept=v["department"].fillna("").astype(str).replace("", "none"),
    )
    modes = sorted(v["mode"].unique(), key=lambda m: -int((v["mode"] == m).sum()))
    levels = [lv for lv in LEVELS if lv in set(v["lvl"])]
    depts = sorted(v["dept"].unique(), key=lambda d: -int((v["dept"] == d).sum()))
    nodes = [FlowNode(name=m, stage="mode") for m in modes]
    nodes += [FlowNode(name=lv, stage="level") for lv in levels]
    nodes += [FlowNode(name=d, stage="department") for d in depts]
    index = {(n.stage, n.name): i for i, n in enumerate(nodes)}
    links: list[FlowLink] = []
    for left, right in (("mode", "level"), ("level", "department")):
        col = {"mode": "mode", "level": "lvl", "department": "dept"}
        pairs = zip(v[col[left]].astype(str), v[col[right]].astype(str), strict=True)
        counts: dict[tuple[str, str], int] = defaultdict(int)
        for a, b in pairs:
            counts[a, b] += 1
        links += [
            FlowLink(source=index[left, a], target=index[right, b], value=n)
            for (a, b), n in sorted(counts.items(), key=lambda kv: -kv[1])
            if n >= min_link
        ]
    return Flow(date=date, total=len(v), nodes=nodes, links=links)


def _period(key: str, rows: list[Any], start: dt.date, end: dt.date) -> PeriodSummary:
    busiest = max(rows, key=lambda r: r.arrivals)
    covered = {dt.date.fromisoformat(r.date) for r in rows}
    span = {start + dt.timedelta(days=i) for i in range((end - start).days + 1)}
    total = sum(r.arrivals for r in rows)
    return PeriodSummary(
        period=key, start=start.isoformat(), end=end.isoformat(), days=len(rows), partial=not span <= covered,
        arrivals=total, mean_per_day=round(total / len(rows), 1), emergencies=sum(r.emergencies for r in rows),
        abstains=sum(r.abstains for r in rows), busiest_day=busiest.date, busiest_arrivals=busiest.arrivals,
    )  # fmt: skip


def summaries(cfg: Settings) -> Summaries:
    """Week-by-week and month totals over every pack day."""
    days = ops_overview(cfg).days
    weeks: dict[dt.date, list[Any]] = defaultdict(list)
    months: dict[str, list[Any]] = defaultdict(list)
    for d in days:
        day = dt.date.fromisoformat(d.date)
        weeks[day - dt.timedelta(days=day.weekday())].append(d)
        months[d.date[:7]].append(d)
    out_w = [_period(m.isoformat(), r, m, m + dt.timedelta(days=6)) for m, r in sorted(weeks.items())]
    out_m = []
    for key, r in sorted(months.items()):
        first = dt.date.fromisoformat(f"{key}-01")
        last = (first.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
        out_m.append(_period(key, r, first, last))
    return Summaries(weeks=out_w, months=out_m)


def _spread(xs: list[float]) -> Spread:
    if not xs:
        return Spread(n=0, median=None, p90=None)
    s = sorted(xs)
    return Spread(
        n=len(s), median=round(statistics.median(s), 1), p90=round(s[min(len(s) - 1, int(0.9 * len(s)))], 1)
    )


def measured_times(cfg: Settings, db: Database, date: str) -> MeasuredTimes:
    """Registration → call → seen minutes and consults per room for queue items that arrived on ``date``."""
    unassigned = str(feature_cfg(cfg, "ops").get("unassigned_room", "unassigned"))
    with db.sessions() as s:
        queue = [q for q in s.scalars(select(QueueItemRow)) if q.arrival_ts.date().isoformat() == date]
        ids = {q.visit_id for q in queue}
        tokens = {t.visit_id: t for t in s.scalars(select(TokenRow).where(TokenRow.visit_id.in_(ids)))}
        called: dict[str, datetime] = {v: t.called_at for v, t in tokens.items() if t.called_at}
        seen: dict[str, datetime] = {}
        for a in s.scalars(select(ActionRow).where(ActionRow.visit_id.in_(ids)).order_by(ActionRow.ts)):
            if a.action == "call" and a.visit_id not in called:
                called[a.visit_id] = a.ts
            elif a.action == "seen" and a.visit_id not in seen:
                seen[a.visit_id] = a.ts
    arrival = {q.visit_id: q.arrival_ts for q in queue}
    reg_call = [max(0.0, (c - arrival[v]).total_seconds() / 60) for v, c in called.items()]
    call_seen = {v: max(0.0, (seen[v] - c).total_seconds() / 60) for v, c in called.items() if v in seen}
    by_room: dict[str, list[str]] = defaultdict(list)
    for v in called:
        by_room[(tokens[v].room if v in tokens else "") or unassigned].append(v)
    rooms = [
        RoomStat(room=r, called=len(vs), consults=sum(v in call_seen for v in vs),
                 median_consult_min=_spread([call_seen[v] for v in vs if v in call_seen]).median)
        for r, vs in sorted(by_room.items())
    ]  # fmt: skip
    reason = "" if called else ("nobody in the queue for this day" if not queue else "no calls recorded yet")
    return MeasuredTimes(
        date=date, available=bool(called), reason=reason, patients=len(queue),
        registration_to_call=_spread(reg_call), call_to_seen=_spread(list(call_seen.values())), rooms=rooms,
    )  # fmt: skip


__all__ = ["Flow", "MeasuredTimes", "Summaries", "flow", "measured_times", "summaries"]
