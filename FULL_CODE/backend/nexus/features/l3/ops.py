"""OPD operations dashboard (L3 spec F8; catalogue 201-206, 214, 217, 155).

``ops_day(cfg, date)``: one day's arrivals by hour, peak hour, level mix, department load, top flags,
language mix, age bands and arrival modes. ``ops_overview(cfg)``: every pack day's totals, weekday
averages and a weekday x hour heatmap of arrivals. Every section says where its numbers come from:

- ``pack``: ``arrival_log.csv`` (dates, hours, arrivals) and the intake forms (age, arrival mode).
- ``pipeline``: our triage of that day's forms (levels, departments, flags, language), read from
  ``reports/ops_visits.csv`` (``nexus.features.l3.opsdata``).
- ``simulation``: queue waits (added by ``api/ops.py`` from ``/api/simulation``).
"""

from __future__ import annotations

import datetime as dt
from functools import cache
from pathlib import Path
from typing import Any, Literal

import pandas as pd
import yaml
from pydantic import BaseModel, Field

from nexus.config import BACKEND_DIR, Settings
from nexus.features.l3.opsdata import load_visits

Source = Literal["pack", "pipeline", "simulation"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
LEVELS = ["1", "2", "ABSTAIN", "3", "4", "5"]
_CFG_PATH = BACKEND_DIR / "config" / "features" / "ops.yaml"


class Count(BaseModel):
    key: str
    count: int
    share: float = Field(description="count / total of this section")


class Counts(BaseModel):
    source: Source
    total: int
    items: list[Count]


class Total(BaseModel):
    source: Source
    value: int


class HourCount(BaseModel):
    hour: int = Field(description="hour of arrival, 0-23")
    count: int


class Hours(BaseModel):
    source: Source = "pack"
    items: list[HourCount]


class PeakHour(BaseModel):
    source: Source = "pack"
    hour: int | None
    count: int


class PolicyPair(BaseModel):
    fcfs: float
    nexus: float


class WaitCompare(BaseModel):
    source: Source = "simulation"
    doctors: int
    emergency_median: PolicyPair
    all_p90: PolicyPair


class OpsDay(BaseModel):
    date: str
    weekday: str
    split: str = Field(description="train, holdout or test (config/paths.yaml splits)")
    session: str | None = Field(description="Sunday or a holiday: a reduced session")
    arrivals: Total
    emergencies: Total = Field(description="Level 1-2 by our pipeline")
    abstains: Total = Field(description="ABSTAIN (nurse now) by our pipeline")
    arrivals_by_hour: Hours
    peak_hour: PeakHour
    level_mix: Counts
    department_load: Counts
    top_flags: Counts
    language_mix: Counts
    age_bands: Counts
    arrival_modes: Counts
    fcfs_vs_nexus: WaitCompare | None = None


class DayTotal(BaseModel):
    date: str
    weekday: str
    split: str
    session: str | None
    arrivals: int = Field(description="pack")
    emergencies: int = Field(description="our pipeline")
    abstains: int = Field(description="our pipeline")


class WeekdayAverage(BaseModel):
    weekday: str
    days: int
    mean_arrivals: float


class HeatCell(BaseModel):
    weekday: str
    hour: int
    mean_arrivals: float = Field(description="mean arrivals in that hour over the matching weekdays")


class OpsOverview(BaseModel):
    days: list[DayTotal]
    weekday_averages: list[WeekdayAverage] = Field(description="pack; holidays left out")
    heatmap: list[HeatCell] = Field(description="pack; weekday x hour, holidays left out")
    sources: dict[str, Source] = {"arrivals": "pack", "emergencies": "pipeline", "abstains": "pipeline"}


def _ops_cfg(cfg: Settings) -> dict[str, Any]:
    features = getattr(cfg, "features", None)  # the scaffold loads config/features/*.yaml into cfg.features
    if isinstance(features, dict) and isinstance(features.get("ops"), dict):
        ops: dict[str, Any] = features["ops"]
        return ops
    return _read_yaml(_CFG_PATH)


@cache
def _read_yaml(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data


_arrival_cache: dict[Path, tuple[float, pd.DataFrame]] = {}


def _arrivals(cfg: Settings) -> pd.DataFrame:
    path = cfg.data_path("arrival_log")
    mtime = path.stat().st_mtime
    hit = _arrival_cache.get(path)
    if hit is None or hit[0] != mtime:
        log = pd.read_csv(path, dtype={"visit_id": str, "opd_date": str})
        log["hour"] = pd.to_datetime(log["arrival_ts"]).dt.hour
        _arrival_cache[path] = (mtime, log)
        hit = _arrival_cache[path]
    return hit[1]


def _split(cfg: Settings, day: str) -> str:
    for name, span in cfg.paths.splits.items():
        if span.start.isoformat() <= day <= span.end.isoformat():
            return str(name)
    return "test"


def _session(ops: dict[str, Any], day: str) -> str | None:
    holidays = {str(k): str(v) for k, v in (ops.get("holidays") or {}).items()}
    if day in holidays:
        return holidays[day]
    return "Sunday" if dt.date.fromisoformat(day).weekday() == 6 else None


def _counts(
    source: Source, values: pd.Series, order: list[str] | None = None, top: int | None = None
) -> Counts:
    vc = values[values.astype(str) != ""].astype(str).value_counts()
    keys = [k for k in order if k in vc.index] if order else list(vc.index)
    total = int(vc.sum())
    items = [
        Count(key=k, count=int(vc[k]), share=round(int(vc[k]) / total, 4) if total else 0.0) for k in keys
    ]
    return Counts(source=source, total=total, items=items[:top] if top else items)


def _age_band(age: pd.Series, bands: list[list[Any]]) -> pd.Series:
    out = pd.Series("", index=age.index, dtype=object)
    for lo, hi, label in bands:
        out[(age >= float(lo)) & (age < float(hi))] = str(label)
    return out


def ops_day(cfg: Settings, date: str) -> OpsDay:
    """One OPD day; raises ``LookupError`` when the pack has no arrivals that day."""
    ops = _ops_cfg(cfg)
    log = _arrivals(cfg)
    day_log = log[log["opd_date"] == date]
    if day_log.empty:
        raise LookupError(f"no arrivals on {date}")
    visits = load_visits(cfg, date)
    hours = {int(str(h)): int(n) for h, n in day_log.groupby("hour").size().items()}
    peak = max(hours, key=lambda h: hours[h]) if hours else None
    flags = visits["red_flags"].fillna("").astype(str).str.split("|").explode()
    labels = [str(b[2]) for b in ops.get("age_bands", [])]
    return OpsDay(
        date=date,
        weekday=dt.date.fromisoformat(date).strftime("%a"),
        split=_split(cfg, date),
        session=_session(ops, date),
        arrivals=Total(source="pack", value=len(day_log)),
        emergencies=Total(source="pipeline", value=int(visits["level"].isin(["1", "2"]).sum())),
        abstains=Total(source="pipeline", value=int((visits["level"] == "ABSTAIN").sum())),
        arrivals_by_hour=Hours(items=[HourCount(hour=h, count=n) for h, n in hours.items()]),
        peak_hour=PeakHour(hour=peak, count=hours[peak] if peak is not None else 0),
        level_mix=_counts("pipeline", visits["level"], LEVELS),
        department_load=_counts("pipeline", visits["department"]),
        top_flags=_counts("pipeline", flags, top=int(ops.get("top_flags", 10))),
        language_mix=_counts("pipeline", visits["language"]),
        age_bands=_counts("pack", _age_band(visits["age"].astype(float), ops.get("age_bands", [])), labels),
        arrival_modes=_counts("pack", visits["arrival_mode"]),
    )


def ops_overview(cfg: Settings) -> OpsOverview:
    """Every pack day's totals, weekday averages and the weekday x hour arrival heatmap."""
    ops = _ops_cfg(cfg)
    log = _arrivals(cfg)
    visits = load_visits(cfg)
    per_day = log.groupby("opd_date").size()
    emerg = visits[visits["level"].isin(["1", "2"])].groupby("opd_date").size()
    abst = visits[visits["level"] == "ABSTAIN"].groupby("opd_date").size()
    days = [
        DayTotal(
            date=d,
            weekday=dt.date.fromisoformat(d).strftime("%a"),
            split=_split(cfg, d),
            session=_session(ops, d),
            arrivals=int(n),
            emergencies=int(emerg.get(d, 0)),
            abstains=int(abst.get(d, 0)),
        )
        for d, n in ((str(k), v) for k, v in per_day.items())
    ]
    holidays = {str(k) for k in (ops.get("holidays") or {})}
    regular = log[~log["opd_date"].isin(holidays)].copy()
    regular["weekday"] = pd.to_datetime(regular["opd_date"]).dt.strftime("%a")
    n_days = regular.groupby("weekday")["opd_date"].nunique()
    by_cell = regular.groupby(["weekday", "hour"]).size()
    hours = sorted(int(h) for h in log["hour"].unique())
    return OpsOverview(
        days=days,
        weekday_averages=[
            WeekdayAverage(
                weekday=w,
                days=int(n_days[w]),
                mean_arrivals=round((regular["weekday"] == w).sum() / n_days[w], 1),
            )
            for w in WEEKDAYS
            if w in n_days.index
        ],
        heatmap=[
            HeatCell(
                weekday=w, hour=h, mean_arrivals=round(float(by_cell.get((w, h), 0)) / int(n_days[w]), 1)
            )
            for w in WEEKDAYS
            if w in n_days.index
            for h in hours
        ],
    )


__all__ = ["OpsDay", "OpsOverview", "PolicyPair", "WaitCompare", "ops_day", "ops_overview"]
