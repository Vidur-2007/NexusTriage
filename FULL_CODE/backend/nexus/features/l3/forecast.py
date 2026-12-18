"""Arrival forecasts, remaining capacity and a staffing recommendation (L3 spec F36; catalogue 224, 240).

- **Profile**: mean arrivals per hour for each weekday, learned on the train split (3–22 Aug). Sundays
  and holidays (``ops.yaml``) are reduced sessions and share the Sunday profile.
- **Evaluation**: the holdout week (23–29 Aug), profile vs the naive "same weekday last week", MAPE per
  day and per hour; written to ``reports/forecast.json``.
- **Mix**: emergency share, department mix and age groups per weekday class, from our pipeline's levels
  on the train days (``reports/ops_visits.csv``).
- **Remaining capacity** (live queue): a fluid model of doctor-minutes left vs queued work plus expected
  arrivals until close.
- **Staffing recommendation**: a historical train day of each weekday, scaled to the forecast, run
  through the digital twin under the candidate rosters; the cheapest roster meeting the targets.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from nexus.config import Settings
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.opsdata import VISITS_PATH, load_visits, pipeline_hash
from nexus.sim.twin import Candidate, Scenario, optimise

log = logging.getLogger(__name__)
REPORT_PATH = VISITS_PATH.parent / "forecast.json"
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


class HourValue(BaseModel):
    hour: int
    value: float


class DayForecast(BaseModel):
    date: str
    weekday: str
    profile: str = Field(description="the weekday profile used (holidays use Sun)")
    session: str | None
    total: float
    hours: list[HourValue]
    emergency_share: float
    emergencies: float
    departments: dict[str, float]
    age_groups: dict[str, float]
    actual_total: int | None = Field(None, description="arrivals that day in the pack, when it is a pack day")
    actual_hours: list[HourValue] | None = None


class DayError(BaseModel):
    date: str
    weekday: str
    actual: int
    profile: float
    last_week: int | None
    profile_ape: float
    last_week_ape: float | None


class HourError(BaseModel):
    hour: int
    profile_mape: float
    last_week_mape: float | None


class Evaluation(BaseModel):
    train: str
    holdout: str
    days: list[DayError]
    hours: list[HourError]
    profile_mape: float
    last_week_mape: float | None
    pipeline_hash: str


class Capacity(BaseModel):
    now: str
    close: str
    doctors: int
    waiting: int
    queued_work_min: float
    expected_arrivals: float
    expected_work_min: float
    doctor_min_left: float
    clears_at: str
    closed: bool = Field(description="registration has closed (now is at or after opd_close)")
    minutes_after_close: float
    mean_consult_min: float
    casualty_beds: int
    casualty_occupied: int
    casualty_simulated: bool = True
    source: str = (
        "Waiting patients: the live queue. Expected arrivals: the weekday profile from the train days. "
        "Consult minutes: mean of the pack's train days. Doctors: sim.yaml. Casualty beds are simulated."
    )


class Recommendation(BaseModel):
    weekday: str
    based_on: str = Field(description="historical train day resampled to the forecast")
    forecast_total: float
    best: Candidate | None
    brief: Candidate
    line: str
    simulated: bool = True


def _fcfg(cfg: Settings) -> dict[str, Any]:
    return feature_cfg(cfg, "forecast")


def _holidays(cfg: Settings) -> dict[str, str]:
    return {str(k): str(v) for k, v in (feature_cfg(cfg, "ops").get("holidays") or {}).items()}


def profile_key(cfg: Settings, date: str) -> tuple[str, str | None]:
    """(profile, session): Sundays and holidays use the reduced-session profile."""
    wd = WEEKDAYS[dt.date.fromisoformat(date).weekday()]
    hol = _holidays(cfg).get(date)
    if hol:
        return str(_fcfg(cfg).get("reduced_profile", "Sun")), hol
    return wd, ("Sunday" if wd == "Sun" else None)


@lru_cache(maxsize=4)
def _arrivals(path: Path) -> pd.DataFrame:
    a = pd.read_csv(
        path, usecols=["visit_id", "opd_date", "arrival_ts", "consult_minutes"], dtype={"opd_date": str}
    )
    a["hour"] = pd.to_datetime(a["arrival_ts"]).dt.hour
    return a


def arrivals(cfg: Settings) -> pd.DataFrame:
    return _arrivals(cfg.data_path("arrival_log"))


def _split_days(cfg: Settings, name: str) -> list[str]:
    s = cfg.paths.splits[name]
    days = sorted(arrivals(cfg)["opd_date"].unique())
    return [d for d in days if s.start.isoformat() <= d <= s.end.isoformat()]


def _hourly(cfg: Settings, days: list[str]) -> pd.DataFrame:
    """Arrivals per (day, hour), zeros filled, for the configured hours."""
    hours = [int(h) for h in _fcfg(cfg).get("hours", range(8, 14))]
    a = arrivals(cfg)
    counts = a[a["opd_date"].isin(days)].groupby(["opd_date", "hour"]).size()
    idx = pd.MultiIndex.from_product([days, hours], names=["opd_date", "hour"])
    return counts.reindex(idx, fill_value=0).unstack("hour")


def profiles(cfg: Settings) -> dict[str, dict[int, float]]:
    """Mean arrivals per hour for each profile key, from the train days."""
    train = _split_days(cfg, "train")
    table = _hourly(cfg, train)
    keys = pd.Series([profile_key(cfg, d)[0] for d in train], index=train)
    return {k: {int(str(h)): float(v) for h, v in table[keys == k].mean().items()} for k in sorted(set(keys))}


def _mix(cfg: Settings) -> dict[str, dict[str, Any]]:
    """Emergency share, department and age-group shares per profile key (train days, our pipeline)."""
    key = (cfg.config_hash, str(cfg.resolved_data_dir))
    if key not in _mix_cache:
        _mix_cache[key] = _compute_mix(cfg)
    return _mix_cache[key]


def _compute_mix(cfg: Settings) -> dict[str, dict[str, Any]]:
    v = load_visits(cfg)
    train = set(_split_days(cfg, "train"))
    v = v[v["opd_date"].isin(train)].copy()
    v["key"] = [profile_key(cfg, d)[0] for d in v["opd_date"]]
    bands = feature_cfg(cfg, "ops").get("age_bands") or []
    age = pd.to_numeric(v["age"], errors="coerce")
    v["age_group"] = "unknown"
    for lo, hi, label in bands:
        v.loc[(age >= lo) & (age < hi), "age_group"] = str(label)
    out: dict[str, dict[str, Any]] = {}
    for key, g in v.groupby("key"):
        n = len(g)
        out[str(key)] = {
            "emergency_share": float(g["level"].astype(str).isin(["1", "2"]).mean()),
            "departments": {
                (str(k) or "Nurse review"): round(c / n, 4) for k, c in g["department"].value_counts().items()
            },
            "age_groups": {str(k): round(c / n, 4) for k, c in g["age_group"].value_counts().items()},
        }
    return out


def forecast_day(cfg: Settings, date: str) -> DayForecast:
    """Hourly arrivals and mix for any date; the pack's actual counts when it is a pack day."""
    key, session = profile_key(cfg, date)
    prof = profiles(cfg)[key]
    mix = _mix(cfg).get(key, {"emergency_share": 0.0, "departments": {}, "age_groups": {}})
    total = sum(prof.values())
    actual_total: int | None = None
    actual_hours: list[HourValue] | None = None
    if date in set(arrivals(cfg)["opd_date"]):
        row = _hourly(cfg, [date]).iloc[0]
        actual_total = int(row.sum())
        actual_hours = [HourValue(hour=int(str(h)), value=float(c)) for h, c in row.items()]
    return DayForecast(
        date=date, weekday=WEEKDAYS[dt.date.fromisoformat(date).weekday()], profile=key, session=session,
        total=round(total, 1), hours=[HourValue(hour=h, value=round(c, 1)) for h, c in prof.items()],
        emergency_share=round(mix["emergency_share"], 4), emergencies=round(total * mix["emergency_share"], 1),
        departments={k: round(total * s, 1) for k, s in list(mix["departments"].items())[:8]},
        age_groups={k: round(total * s, 1) for k, s in mix["age_groups"].items()},
        actual_total=actual_total, actual_hours=actual_hours,
    )  # fmt: skip


def _ape(pred: float, actual: float) -> float:
    return abs(pred - actual) / actual


def evaluate(cfg: Settings) -> Evaluation:
    """Holdout-week MAPE: the weekday profile vs "same weekday last week"."""
    prof = profiles(cfg)
    hold = _split_days(cfg, "holdout")
    all_days = set(arrivals(cfg)["opd_date"])
    prev = [(dt.date.fromisoformat(d) - dt.timedelta(days=7)).isoformat() for d in hold]
    raw = _hourly(cfg, sorted(set(hold) | {p for p in prev if p in all_days}))
    table: dict[str, dict[int, float]] = {
        str(d): {int(str(h)): float(c) for h, c in row.items()} for d, row in raw.to_dict("index").items()
    }
    hours = sorted({h for row in table.values() for h in row})
    days: list[DayError] = []
    hour_errs: dict[int, tuple[list[float], list[float]]] = {h: ([], []) for h in hours}
    for d, p in zip(hold, prev, strict=True):
        actual = table[d]
        f = prof[profile_key(cfg, d)[0]]
        last = table.get(p)
        a_sum, f_sum = sum(actual.values()), sum(f.values())
        l_sum = sum(last.values()) if last is not None else None
        days.append(DayError(
            date=d, weekday=WEEKDAYS[dt.date.fromisoformat(d).weekday()], actual=int(a_sum),
            profile=round(f_sum, 1), last_week=int(l_sum) if l_sum is not None else None,
            profile_ape=round(_ape(f_sum, a_sum), 4),
            last_week_ape=round(_ape(l_sum, a_sum), 4) if l_sum is not None else None,
        ))  # fmt: skip
        for h in hours:
            if actual.get(h, 0.0) > 0:
                hour_errs[h][0].append(_ape(f.get(h, 0.0), actual[h]))
                if last is not None:
                    hour_errs[h][1].append(_ape(last.get(h, 0.0), actual[h]))
    lw = [x.last_week_ape for x in days if x.last_week_ape is not None]
    s = cfg.paths.splits
    return Evaluation(
        train=f"{s['train'].start} – {s['train'].end}", holdout=f"{s['holdout'].start} – {s['holdout'].end}",
        days=days,
        hours=[HourError(hour=h, profile_mape=round(sum(a) / len(a), 4) if a else 0.0,
                         last_week_mape=round(sum(b) / len(b), 4) if b else None) for h, (a, b) in hour_errs.items()],
        profile_mape=round(sum(x.profile_ape for x in days) / len(days), 4),
        last_week_mape=round(sum(lw) / len(lw), 4) if lw else None,
        pipeline_hash=pipeline_hash(cfg),
    )  # fmt: skip


def evaluation(cfg: Settings, path: Path | None = None) -> Evaluation:
    """The stored evaluation when it was built from this pipeline; recomputed (and stored) otherwise."""
    path = path or REPORT_PATH
    if path.is_file():
        try:
            stored = Evaluation.model_validate_json(path.read_text())
            if stored.pipeline_hash == pipeline_hash(cfg):
                return stored
        except ValueError:
            log.warning("ignoring unreadable %s", path)
    ev = evaluate(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ev.model_dump(), indent=2) + "\n")
    return ev


def mean_consult(cfg: Settings) -> float:
    a = arrivals(cfg)
    return float(a[a["opd_date"].isin(_split_days(cfg, "train"))]["consult_minutes"].mean())


def _hhmm(t: dt.datetime) -> str:
    return t.strftime("%H:%M")


def capacity(cfg: Settings, now: dt.datetime, waiting: int, casualty_occupied: int) -> Capacity:
    """When the queue clears at this rate: a minute-by-minute fluid model from ``now``.

    Work arrives as the queued patients (now) plus the weekday profile's arrivals for the rest of the
    session (until close), each needing the mean consult time; ``doctors`` doctor-minutes are done per
    minute. It clears at close if the doctors keep up, later otherwise.
    """
    f = _fcfg(cfg)
    doctors = int(cfg.sim.get("doctors", 2))
    consult = mean_consult(cfg)
    ch, cm = (int(x) for x in str(f.get("opd_close", "14:00")).split(":"))
    close = now.replace(hour=ch, minute=cm, second=0, microsecond=0)
    prof = profiles(cfg)[profile_key(cfg, now.date().isoformat())[0]]
    backlog = waiting * consult
    expected = 0.0
    t = now.replace(second=0, microsecond=0)
    while t < close:
        rate = prof.get(t.hour, 0.0) / 60.0
        expected += rate
        backlog = max(0.0, backlog + rate * consult - doctors)
        t += dt.timedelta(minutes=1)
    if backlog <= 0:  # the doctors keep up: clear at closing (or now, if registration has closed)
        clears = close if now < close else now
    else:
        clears = max(t, now) + dt.timedelta(minutes=backlog / doctors)
    left = max(0.0, (close - now).total_seconds() / 60.0) * doctors
    return Capacity(
        now=_hhmm(now), close=_hhmm(close), doctors=doctors, waiting=waiting,
        queued_work_min=round(waiting * consult, 1), expected_arrivals=round(expected, 1),
        expected_work_min=round(expected * consult, 1), doctor_min_left=round(left, 1),
        clears_at=_hhmm(clears), closed=now >= close,
        minutes_after_close=round(max(0.0, (clears - close).total_seconds() / 60.0), 1) if backlog > 0 else 0.0,
        mean_consult_min=round(consult, 2), casualty_beds=int(f.get("casualty_beds", 6)), casualty_occupied=casualty_occupied,
    )  # fmt: skip


def _label(c: Candidate) -> str:
    if not c.roster:
        return f"{c.doctors} doctors all day"
    b = c.roster[0]
    return f"{b.doctors} doctors {b.start}–{b.end}, {c.doctors} the rest of the day"


_rec_cache: dict[tuple[str, str, str], Recommendation] = {}
_mix_cache: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}


def _recommend(weekday: str, cfg: Settings) -> Recommendation:
    f = _fcfg(cfg)
    st = f.get("staffing") or {}
    train = [d for d in _split_days(cfg, "train") if profile_key(cfg, d) == (weekday, None)]
    if not train:
        raise LookupError(f"no regular {weekday} in the train days")
    day = train[-1]
    a = pd.read_csv(cfg.data_path("arrival_log"), dtype={"visit_id": str, "opd_date": str})
    log_day = a[a["opd_date"] == day].reset_index(drop=True)
    v = load_visits(cfg, day)
    levels = dict(zip(v["visit_id"].astype(str), v["level"].astype(str), strict=True))
    total = sum(profiles(cfg)[weekday].values())
    mult = min(2.0, max(0.5, round(total / len(log_day), 2)))
    tcfg = {**feature_cfg(cfg, "twin"), "optimise": {
        "emergency_p90_max": (st.get("targets") or {}).get("emergency_p90_max", 15),
        "base_doctors": st.get("base_doctors", [2, 3]), "extra_doctors": st.get("extra_doctors", [1, 2]),
        "extra_windows": st.get("extra_windows", []),
    }}  # fmt: skip
    scenario = Scenario(date=day, arrival_multiplier=mult, seed=int(st.get("seed", 11)))
    limit = float((st.get("targets") or {}).get("all_p90_max", 60))
    candidates, best = optimise(log_day, levels, scenario, cfg, tcfg, limit)
    brief = next(c for c in candidates if c.doctors == 2 and not c.roster)
    plural = {
        "Mon": "Mondays",
        "Tue": "Tuesdays",
        "Wed": "Wednesdays",
        "Thu": "Thursdays",
        "Fri": "Fridays",
        "Sat": "Saturdays",
    }[weekday]
    line = f"{plural}: {_label(best)}." if best else f"{plural}: no roster in the grid meets the targets."
    return Recommendation(
        weekday=weekday, based_on=day, forecast_total=round(total, 1), best=best, brief=brief, line=line
    )


def recommend(cfg: Settings, weekday: str) -> Recommendation:
    """Cheapest roster meeting the targets for a forecast ``weekday`` (Mon–Sat), simulated with the twin."""
    key = (cfg.config_hash, str(cfg.resolved_data_dir), weekday)
    if key not in _rec_cache:
        _rec_cache[key] = _recommend(weekday, cfg)
    return _rec_cache[key]


__all__ = ["Capacity", "DayForecast", "Evaluation", "Recommendation", "capacity", "evaluate", "evaluation",
           "forecast_day", "mean_consult", "profile_key", "profiles", "recommend"]  # fmt: skip
