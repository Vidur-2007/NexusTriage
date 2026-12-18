"""Natural-language analytics over the ops data (L3 spec F19; catalogue 120).

A question maps to one of 12 fixed templates with parameters (``Params``): by the LLM layer when it is
on (``llm.providers.complete_json``, validated against the template enum and the pack's dates; any
failure falls back), else by the keyword matcher (``config/features/analytics.yaml``). The server runs
the template over the ops data and writes the answer from the numbers with one fixed sentence per
template. The LLM never writes numbers, SQL or code.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import re
import statistics
from collections import Counter
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

from nexus.config import Settings
from nexus.db.models import AlertRow, FeatureRecordRow
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.ops import ops_day
from nexus.features.l3.opsdata import load_visits
from nexus.features.l3.overload import EPISODE_KIND
from nexus.features.l3.trends import trends
from nexus.llm import providers
from nexus.llm.guard import GuardError

log = logging.getLogger(__name__)
Template = Literal[
    "arrivals_by_hour", "busiest_hour", "level_mix", "department_load", "emergencies", "median_wait",
    "trend", "abstain_rate", "top_flags", "compare_days", "alert_stats", "overload_episodes",
]  # fmt: skip
TEMPLATES: tuple[str, ...] = Template.__args__  # type: ignore[attr-defined]
SERIES = ("fever", "dengue_warning", "diarrhoea_vomiting", "snakebite", "scorpion", "dog_bite", "heat")
MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1
    )
}
RANGED = {"level_mix", "emergencies", "trend", "abstain_rate"}


class Params(BaseModel):
    template: Template
    date: str | None = Field(None, description="YYYY-MM-DD, a pack day")
    date2: str | None = Field(None, description="second day for compare_days")
    start: str | None = None
    end: str | None = None
    policy: Literal["fcfs", "nexus"] | None = None
    series: (
        Literal["fever", "dengue_warning", "diarrhoea_vomiting", "snakebite", "scorpion", "dog_bite", "heat"]
        | None
    ) = None


class Table(BaseModel):
    columns: list[str]
    rows: list[list[str | int | float | None]]


class Chart(BaseModel):
    kind: Literal["bar", "line"]
    x: str
    y: str


class Answer(BaseModel):
    question: str
    params: Params
    mapped_by: str = Field(description="'keywords' or 'llm:<provider>'")
    read_as: str
    read_as_vars: dict[str, str]
    sentence: str
    sentence_key: str = Field(description="i18n key f.analytics.answer.<template>[.none]")
    sentence_vars: dict[str, str]
    table: Table
    chart: Chart | None
    sources: list[str]
    simulated: bool = False


READ_AS = {
    "arrivals_by_hour": "arrivals by hour on {date}", "busiest_hour": "busiest hour on {date}",
    "level_mix": "level mix, {span}", "department_load": "department load on {date}",
    "emergencies": "emergencies, {span}", "median_wait": "median emergency wait ({policy}) on {date}",
    "trend": "{series} trend, {span}", "abstain_rate": "abstain rate, {span}", "top_flags": "top red flags on {date}",
    "compare_days": "{date} compared with {date2}", "alert_stats": "alerts on {date}",
    "overload_episodes": "department overload on {date}",
}  # fmt: skip
SENTENCES = {
    "arrivals_by_hour": "{total} patients arrived on {date}; the most in the {peak} hour ({peak_n}).",
    "busiest_hour": "The busiest hour on {date} was {hour} with {n} arrivals.",
    "level_mix": "{span}: {l4} were Level 4, {em} emergencies (Level 1–2) and {abstain} went to the nurse ({n} patients).",
    "department_load": "On {date}, {top} had the most patients ({n}, {share}).",
    "emergencies": "{n} emergencies (Level 1–2) in {span}, {per_day} a day on average.",
    "median_wait": "Simulated median emergency wait on {date}: {value} min under {policy} ({other} min under {other_policy}).",
    "trend": "{series}, {span}: spike days {spike_days}; {min}–{max} per 100 arrivals.",
    "trend.none": "{series}, {span}: no spike days; {min}–{max} per 100 arrivals.",
    "abstain_rate": "{rate} of patients in {span} went to the nurse (abstain): {n} of {total}.",
    "top_flags": "Most frequent red flag on {date}: {flag} ({n}).",
    "top_flags.none": "No red flags raised on {date}.",
    "compare_days": "{date}: {a1} arrivals, {e1} emergencies. {date2}: {a2} arrivals, {e2} emergencies.",
    "alert_stats": "{n} alerts raised on {date}, {acked} acknowledged.",
    "alert_stats.none": "No alerts recorded for {date}.",
    "overload_episodes": "{n} overload status changes on {date}; most for {dept}.",
    "overload_episodes.none": "No department overload recorded for {date}.",
}  # fmt: skip


@lru_cache(maxsize=4)
def _days(arrival_log: Path) -> tuple[str, ...]:
    return tuple(sorted(pd.read_csv(arrival_log, usecols=["opd_date"], dtype=str)["opd_date"].unique()))


def pack_days(cfg: Settings) -> list[str]:
    return list(_days(cfg.data_path("arrival_log")))


def _nice(date: str) -> str:
    d = dt.date.fromisoformat(date)
    return f"{d.day} {d.strftime('%b')}"


def _span(p: Params, days: list[str]) -> str:
    s, e = p.start or days[0], p.end or days[-1]
    return _nice(s) if s == e else f"{_nice(s)} – {_nice(e)}"


# ---------- keyword matcher ----------

_DATE_RES = [
    re.compile(r"\b(2026)-(\d{2})-(\d{2})\b"),
    re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?([a-z]{3})[a-z]*\b"),
    re.compile(r"\b([a-z]{3})[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b"),
    re.compile(r"\b(\d{1,2})[/.](\d{1,2})\b"),
]


def find_dates(text: str) -> list[str]:
    """Every pack-year date in ``text``, in order of appearance (ISO, "25 Aug", "Aug 25", "25/08")."""
    found: list[tuple[int, str]] = []
    t = text.lower()
    for i, rx in enumerate(_DATE_RES):
        for m in rx.finditer(t):
            try:
                if i == 0:
                    d = dt.date(2026, int(m.group(2)), int(m.group(3)))
                elif i == 1:
                    if m.group(2) not in MONTHS:
                        continue
                    d = dt.date(2026, MONTHS[m.group(2)], int(m.group(1)))
                elif i == 2:
                    if m.group(1) not in MONTHS:
                        continue
                    d = dt.date(2026, MONTHS[m.group(1)], int(m.group(2)))
                else:
                    d = dt.date(2026, int(m.group(2)), int(m.group(1)))
            except ValueError:
                continue
            if all(abs(pos - m.start()) > 2 or iso != d.isoformat() for pos, iso in found):
                found.append((m.start(), d.isoformat()))
    seen: list[str] = []
    for _, iso in sorted(found):
        if iso not in seen:
            seen.append(iso)
    return seen


def _range_words(text: str, cfg: Settings, days: list[str]) -> tuple[str, str] | None:
    t = text.lower()
    split = cfg.paths.splits
    if "holdout" in t:
        return split["holdout"].start.isoformat(), split["holdout"].end.isoformat()
    if re.search(r"\btrain", t):
        return split["train"].start.isoformat(), split["train"].end.isoformat()
    if re.search(r"\btest\b", t):
        after = (split["holdout"].end + dt.timedelta(days=1)).isoformat()
        return after, days[-1]
    if "september" in t or re.search(r"\bsep\b", t):
        return max("2026-09-01", days[0]), min("2026-09-30", days[-1])
    if "august" in t or re.search(r"\baug\b", t):
        return max("2026-08-01", days[0]), min("2026-08-31", days[-1])
    return None


def match_keywords(question: str, cfg: Settings) -> Params | None:
    """Offline mapping: first template with a keyword, dates and ranges from the text."""
    acfg = feature_cfg(cfg, "analytics")
    t = f" {question.lower()} "
    template = next(
        (k for k, words in (acfg.get("keywords") or {}).items() if any(w in t for w in words)), None
    )
    if template is None or template not in TEMPLATES:
        return None
    days = pack_days(cfg)
    dates = find_dates(question)
    p: dict[str, Any] = {"template": template}
    if template == "compare_days":
        if len(dates) < 2:
            return None
        p["date"], p["date2"] = dates[0], dates[1]
    elif template in RANGED:
        if len(dates) >= 2:
            p["start"], p["end"] = sorted(dates[:2])
        elif len(dates) == 1 and template != "trend":
            p["start"] = p["end"] = dates[0]
        else:
            rng = _range_words(question, cfg, days) if len(dates) == 0 or template == "trend" else None
            if rng:
                p["start"], p["end"] = rng
    else:
        p["date"] = dates[0] if dates else str(acfg.get("default_date", days[-1]))
    if template == "median_wait":
        p["policy"] = "fcfs" if re.search(r"fcfs|first come|first-come", t) else "nexus"
    if template == "trend":
        p["series"] = next(
            (s for s, words in (acfg.get("series_words") or {}).items() if any(w in t for w in words)),
            "fever",
        )
    return Params(**p)


# ---------- LLM mapping ----------


def _schema() -> dict[str, Any]:
    day = {"type": "string", "maxLength": 10}
    return {
        "type": "object",
        "required": ["template"],
        "additionalProperties": False,
        "properties": {
            "template": {"type": "string", "enum": list(TEMPLATES)},
            "date": day, "date2": day, "start": day, "end": day,
            "policy": {"type": "string", "enum": ["fcfs", "nexus"]},
            "series": {"type": "string", "enum": list(SERIES)},
        },
    }  # fmt: skip


def validate(raw: dict[str, Any], days: list[str]) -> Params:
    """Pydantic schema plus: every date is a pack day; ranges are ordered; compare needs two days."""
    p = Params(**{k: v for k, v in raw.items() if v not in (None, "")})
    for name in ("date", "date2", "start", "end"):
        v = getattr(p, name)
        if v is not None and v not in days and name in ("date", "date2"):
            raise ValueError(f"{name} {v} is not a pack day")
        if v is not None and not re.fullmatch(r"2026-\d{2}-\d{2}", v):
            raise ValueError(f"{name} {v} is not YYYY-MM-DD")
    if p.start and p.end and p.start > p.end:
        raise ValueError("start after end")
    if p.template == "compare_days" and not (p.date and p.date2):
        raise ValueError("compare_days needs date and date2")
    return p


def match_llm(question: str, cfg: Settings) -> tuple[Params, str] | None:
    """``(Params, provider)`` from the LLM layer, or None when it is off or its answer is unusable."""
    if not providers.enabled(cfg):
        return None
    days = pack_days(cfg)
    system = (
        "You map a hospital OPD analytics question to ONE template and its parameters. Reply with JSON only: "
        '{"template": ..., "date": "YYYY-MM-DD", "date2": ..., "start": ..., "end": ..., "policy": "fcfs"|"nexus", '
        '"series": ...}; leave out parameters the template does not use. Templates: '
        "arrivals_by_hour(date), busiest_hour(date), level_mix(start,end), department_load(date), emergencies(start,end), "
        "median_wait(policy,date), trend(series,start,end), abstain_rate(start,end), top_flags(date), "
        "compare_days(date,date2), alert_stats(date), overload_episodes(date). "
        f"Series: {', '.join(SERIES)}. Data days: {days[0]} to {days[-1]} (year 2026). Never answer the question."
    )

    def check(value: Any) -> None:
        try:
            validate(value, days)
        except (ValidationError, ValueError) as e:
            raise GuardError(str(e)) from e

    try:
        out = providers.complete_json(system, question, _schema(), cfg, check=check)
    except Exception:  # a broken provider never breaks the answer
        log.exception("analytics: LLM mapping failed")
        return None
    if out is None:
        return None
    value, provider = out
    try:
        return validate(value, days), provider
    except (ValidationError, ValueError):
        return None


# ---------- templates ----------

Result = tuple[
    dict[str, str], Table, Chart | None, list[str], bool, bool
]  # vars, table, chart, sources, simulated, none


def _range(cfg: Settings, p: Params) -> pd.DataFrame:
    v = load_visits(cfg)
    if p.start:
        v = v[v["opd_date"] >= p.start]
    if p.end:
        v = v[v["opd_date"] <= p.end]
    if v.empty:
        raise LookupError("no pack days in that range")
    return v


def _pct(x: float) -> str:
    return f"{x:.0%}" if x >= 0.1 or x == 0 else f"{x:.1%}"


def _t_arrivals_by_hour(cfg: Settings, app: FastAPI, p: Params) -> Result:
    d = ops_day(cfg, str(p.date))
    items = d.arrivals_by_hour.items
    peak = max(items, key=lambda i: i.count)
    rows: list[list[str | int | float | None]] = [[f"{i.hour:02d}:00", i.count] for i in items]
    return ({"total": str(d.arrivals.value), "peak": f"{peak.hour:02d}:00", "peak_n": str(peak.count)},
            Table(columns=["Hour", "Arrivals"], rows=rows), Chart(kind="bar", x="Hour", y="Arrivals"), ["pack"], False, False)  # fmt: skip


def _t_busiest_hour(cfg: Settings, app: FastAPI, p: Params) -> Result:
    d = ops_day(cfg, str(p.date))
    rows: list[list[str | int | float | None]] = [
        [f"{i.hour:02d}:00", i.count] for i in d.arrivals_by_hour.items
    ]
    hour = "—" if d.peak_hour.hour is None else f"{d.peak_hour.hour:02d}:00"
    return ({"hour": hour, "n": str(d.peak_hour.count)}, Table(columns=["Hour", "Arrivals"], rows=rows),
            Chart(kind="bar", x="Hour", y="Arrivals"), ["pack"], False, False)  # fmt: skip


def _t_level_mix(cfg: Settings, app: FastAPI, p: Params) -> Result:
    v = _range(cfg, p)
    counts = v["level"].astype(str).value_counts()
    n = len(v)
    order = ["1", "2", "ABSTAIN", "3", "4", "5"]
    rows: list[list[str | int | float | None]] = [
        [lv, int(counts.get(lv, 0)), _pct(counts.get(lv, 0) / n)] for lv in order
    ]
    em = (counts.get("1", 0) + counts.get("2", 0)) / n
    return ({"l4": _pct(counts.get("4", 0) / n), "em": _pct(em), "abstain": _pct(counts.get("ABSTAIN", 0) / n), "n": str(n)},
            Table(columns=["Level", "Patients", "Share"], rows=rows), Chart(kind="bar", x="Level", y="Patients"), ["pipeline"], False, False)  # fmt: skip


def _t_department_load(cfg: Settings, app: FastAPI, p: Params) -> Result:
    d = ops_day(cfg, str(p.date))
    items = d.department_load.items
    top = items[0]
    rows: list[list[str | int | float | None]] = [[c.key, c.count, _pct(c.share)] for c in items]
    return ({"top": top.key, "n": str(top.count), "share": _pct(top.share)},
            Table(columns=["Department", "Patients", "Share"], rows=rows), Chart(kind="bar", x="Department", y="Patients"), ["pipeline"], False, False)  # fmt: skip


def _t_emergencies(cfg: Settings, app: FastAPI, p: Params) -> Result:
    v = _range(cfg, p)
    em = v[v["level"].astype(str).isin(["1", "2"])]
    per = em.groupby("opd_date").size().reindex(sorted(v["opd_date"].unique()), fill_value=0)
    rows: list[list[str | int | float | None]] = [[str(k), int(c)] for k, c in per.items()]
    return ({"n": str(len(em)), "per_day": f"{per.mean():.1f}"}, Table(columns=["Day", "Emergencies"], rows=rows),
            Chart(kind="line", x="Day", y="Emergencies"), ["pipeline"], False, False)  # fmt: skip


def _t_median_wait(cfg: Settings, app: FastAPI, p: Params) -> Result:
    from nexus.api import sim as sim_api  # late: nexus.api imports the routers

    res = sim_api.simulation(dt.date.fromisoformat(str(p.date)), 2)
    vals = {"fcfs": res.fcfs.emergency_wait_median_min, "nexus": res.nexus.emergency_wait_median_min}
    policy = p.policy or "nexus"
    other = "fcfs" if policy == "nexus" else "nexus"
    name = {"fcfs": "first come, first served", "nexus": "Nexus priority"}
    rows: list[list[str | int | float | None]] = [
        [name["fcfs"], res.fcfs.emergency_wait_median_min, res.fcfs.all_wait_p90_min],
        [name["nexus"], res.nexus.emergency_wait_median_min, res.nexus.all_wait_p90_min],
    ]
    return ({"value": f"{vals[policy]:.1f}", "policy": name[policy], "other": f"{vals[other]:.1f}", "other_policy": name[other]},
            Table(columns=["Policy", "Emergency median, min", "All patients p90, min"], rows=rows), None, ["simulation"], True, False)  # fmt: skip


def _t_trend(cfg: Settings, app: FastAPI, p: Params) -> Result:
    t = trends(cfg, p.start, p.end)
    s = next(x for x in t.series if x.key == (p.series or "fever"))
    rows: list[list[str | int | float | None]] = [
        [q.date, q.count, q.rate, "spike" if q.spike else ("Sun/holiday" if q.reduced_session else "")]
        for q in s.points
    ]
    rates = [q.rate for q in s.points]
    spike_days = ", ".join(_nice(d) for d in s.spike_days)
    return ({"series": s.key.replace("_", " "), "spike_days": spike_days, "min": f"{min(rates):.2f}", "max": f"{max(rates):.2f}"},
            Table(columns=["Day", "Visits", "Per 100 arrivals", "Note"], rows=rows), Chart(kind="line", x="Day", y="Per 100 arrivals"),
            ["pack", "pipeline"], False, not s.spike_days)  # fmt: skip


def _t_abstain_rate(cfg: Settings, app: FastAPI, p: Params) -> Result:
    v = _range(cfg, p)
    ab = v["level"].astype(str) == "ABSTAIN"
    per = ab.groupby(v["opd_date"]).mean()
    rows: list[list[str | int | float | None]] = [[str(k), _pct(float(r))] for k, r in per.items()]
    return ({"rate": _pct(float(ab.mean())), "n": str(int(ab.sum())), "total": str(len(v))},
            Table(columns=["Day", "Abstain rate"], rows=rows), None, ["pipeline"], False, False)  # fmt: skip


def _t_top_flags(cfg: Settings, app: FastAPI, p: Params) -> Result:
    d = ops_day(cfg, str(p.date))
    items = d.top_flags.items
    rows: list[list[str | int | float | None]] = [[c.key, c.count] for c in items]
    table = Table(columns=["Red flag", "Patients"], rows=rows)
    if not items:
        return {}, table, None, ["pipeline"], False, True
    return (
        {"flag": items[0].key, "n": str(items[0].count)},
        table,
        Chart(kind="bar", x="Red flag", y="Patients"),
        ["pipeline"],
        False,
        False,
    )


def _t_compare_days(cfg: Settings, app: FastAPI, p: Params) -> Result:
    a, b = ops_day(cfg, str(p.date)), ops_day(cfg, str(p.date2))

    def peak(d: Any) -> str:
        return "—" if d.peak_hour.hour is None else f"{d.peak_hour.hour:02d}:00"

    rows: list[list[str | int | float | None]] = [
        ["Arrivals", a.arrivals.value, b.arrivals.value], ["Emergencies (L1–2)", a.emergencies.value, b.emergencies.value],
        ["Abstains", a.abstains.value, b.abstains.value], ["Peak hour", peak(a), peak(b)],
    ]  # fmt: skip
    return ({"a1": str(a.arrivals.value), "e1": str(a.emergencies.value), "a2": str(b.arrivals.value), "e2": str(b.emergencies.value)},
            Table(columns=["", _nice(str(p.date)), _nice(str(p.date2))], rows=rows), None, ["pack", "pipeline"], False, False)  # fmt: skip


def _t_alert_stats(cfg: Settings, app: FastAPI, p: Params) -> Result:
    with app.state.db.sessions() as s:
        rows_db = [a for a in s.scalars(select(AlertRow)) if a.raised_at.date().isoformat() == p.date]
    acked = [a for a in rows_db if a.acked_at is not None]
    mins = [(a.acked_at - a.raised_at).total_seconds() / 60 for a in acked if a.acked_at]
    rows: list[list[str | int | float | None]] = [
        ["Raised", len(rows_db)], ["Acknowledged", len(acked)], ["Escalated", sum(1 for a in rows_db if a.escalated_at)],
        ["Median minutes to acknowledge", round(statistics.median(mins), 1) if mins else None],
    ]  # fmt: skip
    simulated = any(a.simulated for a in rows_db)
    return (
        {"n": str(len(rows_db)), "acked": str(len(acked))},
        Table(columns=["", "Value"], rows=rows),
        None,
        ["queue"],
        simulated,
        not rows_db,
    )


def _t_overload_episodes(cfg: Settings, app: FastAPI, p: Params) -> Result:
    with app.state.db.sessions() as s:
        eps = [
            json.loads(r.payload_json)
            for r in s.scalars(select(FeatureRecordRow).where(FeatureRecordRow.kind == EPISODE_KIND))
        ]
    eps = [e for e in eps if str(e.get("queue_time", "")).startswith(str(p.date))]
    rows: list[list[str | int | float | None]] = [
        [
            str(e["queue_time"])[11:16],
            e["department"],
            f"{e['before']} → {e['after']}",
            e["in_window"],
            e["capacity"],
        ]
        for e in eps
    ]
    table = Table(
        columns=["Queue time", "Department", "Status", "Last hour", "Capacity (simulated)"], rows=rows
    )
    if not eps:
        return {}, table, None, ["queue"], True, True
    dept = Counter(e["department"] for e in eps).most_common(1)[0][0]
    return {"n": str(len(eps)), "dept": dept}, table, None, ["queue"], True, False


RUN: dict[str, Callable[[Settings, FastAPI, Params], Result]] = {
    name: globals()[f"_t_{name}"] for name in TEMPLATES
}


def answer(question: str, cfg: Settings, app: FastAPI) -> Answer:
    """Map (LLM, else keywords), run the template, write the fixed sentence. LookupError: cannot answer."""
    q = question.strip()[: int(feature_cfg(cfg, "analytics").get("max_question_chars", 300))]
    llm = match_llm(q, cfg)
    if llm is not None:
        params, mapped_by = llm[0], f"llm:{llm[1]}"
    else:
        kw = match_keywords(q, cfg)
        if kw is None:
            raise LookupError("could not map the question to a template")
        params, mapped_by = kw, "keywords"
    days = pack_days(cfg)
    vars_, table, chart, sources, simulated, none = RUN[params.template](cfg, app, params)
    base = {"date": _nice(params.date) if params.date else "", "date2": _nice(params.date2) if params.date2 else "",
            "span": _span(params, days), "policy": params.policy or ("nexus" if params.template == "median_wait" else ""), "series": (params.series or "").replace("_", " ")}  # fmt: skip
    key = f"{params.template}.none" if none else params.template
    sentence_vars = {**base, **vars_}
    return Answer(
        question=q, params=params, mapped_by=mapped_by,
        read_as=READ_AS[params.template].format(**base), read_as_vars=base,
        sentence=SENTENCES[key].format(**sentence_vars), sentence_key=f"f.analytics.answer.{key}", sentence_vars=sentence_vars,
        table=table, chart=chart, sources=sources, simulated=simulated,
    )  # fmt: skip


__all__ = ["TEMPLATES", "Answer", "Params", "answer", "find_dates", "match_keywords", "match_llm", "validate"]
