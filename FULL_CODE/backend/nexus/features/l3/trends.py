"""Fever, dengue and monsoon-complaint trends with a spike alert (L3 spec F20; catalogue 118, 119).

Each series (``config/features/trends.yaml``) counts the visits of a day that match its rules: the pipeline's
fever duration, its red flags, or a word pattern on the complaint (read from the pack's intake files; the
precompute keeps no free text). Rates are per 100 arrivals. A day is a spike when its count reaches
``min_count`` and its rate exceeds the mean of the previous ``baseline_days`` OPD days by ``sd`` standard
deviations (never less than ``min_sd``). ``simulate_outbreak`` adds the configured synthetic counts to one
series over the last days of the range; those points say ``simulated`` and the response says so too.
"""

from __future__ import annotations

import re
import statistics
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from nexus.config import Settings
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.opsdata import load_visits
from nexus.pipeline import read_intake_csv


class TrendPoint(BaseModel):
    date: str
    arrivals: int
    count: int = Field(
        description="visits matching the series (pack + pipeline), plus synthetic when simulated"
    )
    synthetic: int = Field(0, description="synthetic visits added by simulate_outbreak (not pack data)")
    rate: float = Field(description="per 100 arrivals")
    baseline: float | None = Field(description="mean rate of the previous baseline_days days")
    threshold: float | None = Field(description="baseline + sd * stdev: the top of the band")
    reduced_session: bool = Field(False, description="Sunday or holiday: shown, not judged, not in baselines")
    spike: bool


class TrendSeries(BaseModel):
    key: str
    rule: str = Field(description="how a visit is matched, in words")
    points: list[TrendPoint]
    spike_days: list[str]


class TrendsResponse(BaseModel):
    start: str
    end: str
    spike_rule: str
    simulated: bool = Field(description="true when simulate_outbreak added synthetic counts")
    simulated_series: str | None
    any_spike: bool
    series: list[TrendSeries]
    source: str = "Arrivals and complaints: pack. Fever duration and red flags: our pipeline."


def detect_spikes(
    dates: list[str],
    counts: list[int],
    arrivals: list[int],
    spike: dict[str, Any],
    reduced: list[bool] | None = None,
) -> list[TrendPoint]:
    """Rates, the band and the spike flag for one series (pure: used on synthetic series in tests).

    ``reduced`` marks reduced sessions (Sunday, holiday): shown, never judged, never in a baseline.
    Spike days are not used in later baselines either.
    """
    window, k = int(spike.get("baseline_days", 7)), float(spike.get("sd", 2.0))
    min_count, min_sd = int(spike.get("min_count", 5)), float(spike.get("min_sd", 0.25))
    reduced = reduced or [False] * len(dates)
    rates = [round(100.0 * c / a, 3) if a else 0.0 for c, a in zip(counts, arrivals, strict=True)]
    history: list[float] = []  # rates of earlier regular, non-spike days
    out: list[TrendPoint] = []
    for d, c, a, r, low in zip(dates, counts, arrivals, rates, reduced, strict=True):
        mean = threshold = None
        if len(history) >= window:
            base = history[-window:]
            mean = statistics.fmean(base)
            threshold = mean + k * max(statistics.pstdev(base), min_sd)
        is_spike = not low and threshold is not None and c >= min_count and r > threshold
        if not low and not is_spike:
            history.append(r)
        out.append(
            TrendPoint(
                date=d, arrivals=a, count=c, rate=r, reduced_session=low,
                baseline=None if mean is None else round(mean, 3),
                threshold=None if threshold is None else round(threshold, 3),
                spike=is_spike,
            )
        )  # fmt: skip
    return out


@lru_cache(maxsize=4)
def _complaints(intake_paths: tuple[Path, ...]) -> pd.Series:
    frames = [read_intake_csv(p)[["visit_id", "chief_complaint"]] for p in intake_paths if p.is_file()]
    if not frames:
        return pd.Series(dtype=str)
    df = pd.concat(frames).drop_duplicates("visit_id")
    return pd.Series(
        df["chief_complaint"].fillna("").astype(str).to_numpy(), index=df["visit_id"].astype(str)
    )


def _matches(visits: pd.DataFrame, rule: dict[str, Any]) -> pd.Series:
    hit = pd.Series(False, index=visits.index)
    if rule.get("fever_days"):
        hit |= pd.to_numeric(visits["fever_days"], errors="coerce").notna()
    for flag in rule.get("flags") or []:
        hit |= visits["red_flags"].fillna("").astype(str).str.split("|").map(lambda fs, f=flag: f in fs)
    if rule.get("words"):
        hit |= visits["complaint"].str.contains(re.compile(str(rule["words"]), re.IGNORECASE), regex=True)
    return hit


def _describe(rule: dict[str, Any]) -> str:
    parts = []
    if rule.get("fever_days"):
        parts.append("fever duration read by our pipeline")
    if rule.get("flags"):
        parts.append("red flag " + " or ".join(rule["flags"]))
    if rule.get("words"):
        parts.append("complaint words")
    return " or ".join(parts)


def trends(
    cfg: Settings, start: str | None = None, end: str | None = None, simulate_outbreak: bool = False
) -> TrendsResponse:
    """Daily counts, rates and spike days per series over the pack days in [start, end]."""
    tcfg = feature_cfg(cfg, "trends")
    visits = load_visits(cfg)
    if start:
        visits = visits[visits["opd_date"] >= start]
    if end:
        visits = visits[visits["opd_date"] <= end]
    if visits.empty:
        raise LookupError("no pack days in that range")
    visits = visits.copy()
    complaints = _complaints((cfg.data_path("intake_train"), cfg.data_path("intake_test")))
    visits["complaint"] = visits["visit_id"].astype(str).map(complaints).fillna("")
    dates = sorted(visits["opd_date"].astype(str).unique())
    holidays = {str(h) for h in (feature_cfg(cfg, "ops").get("holidays") or {})}
    weekday = visits.groupby("opd_date")["weekday"].first()
    reduced = [d in holidays or str(weekday.get(d, "")) == "Sun" for d in dates]
    arrivals = visits.groupby("opd_date").size().reindex(dates, fill_value=0).astype(int).tolist()
    outbreak = tcfg.get("outbreak") or {}
    extra = [int(x) for x in outbreak.get("extra_per_day") or []] if simulate_outbreak else []
    spike = tcfg.get("spike") or {}
    series: list[TrendSeries] = []
    for key, rule in (tcfg.get("series") or {}).items():
        hits = visits[_matches(visits, rule)]
        counts = hits.groupby("opd_date").size().reindex(dates, fill_value=0).astype(int).tolist()
        synthetic = [0] * len(dates)
        if extra and key == outbreak.get("series"):
            tail = extra[-len(dates) :]
            synthetic[len(dates) - len(tail) :] = tail
        points = detect_spikes(
            dates, [c + s for c, s in zip(counts, synthetic, strict=True)], arrivals, spike, reduced
        )
        for p, s in zip(points, synthetic, strict=True):
            p.synthetic = s
        series.append(
            TrendSeries(
                key=str(key),
                rule=_describe(rule),
                points=points,
                spike_days=[p.date for p in points if p.spike],
            )
        )
    return TrendsResponse(
        start=dates[0],
        end=dates[-1],
        spike_rule=(
            f"count >= {spike.get('min_count', 5)} and rate per 100 arrivals > mean + {spike.get('sd', 2.0)} SD "
            f"of the previous {spike.get('baseline_days', 7)} regular OPD days (Sundays and holidays not judged)"
        ),
        simulated=bool(extra),
        simulated_series=str(outbreak.get("series")) if extra else None,
        any_spike=any(s.spike_days for s in series),
        series=series,
    )


__all__ = ["TrendPoint", "TrendSeries", "TrendsResponse", "detect_spikes", "trends"]
