"""STUB owned by Part C. Replace on branch part-c/language-sim.

Public function: ``simulate(arrival_log, levels, cfg) -> SimResult`` (master spec Sections 4 and 7).
Stub behaviour: FCFS only, waits read straight from ``fcfs_consult_start_ts`` in arrival_log.csv.
``levels`` maps visit_id -> "1".."5" or "ABSTAIN"; "1"/"2" count as emergencies.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from nexus.config import Settings
from nexus.contracts import SimResult

_OPD_START_HOUR = 8
_TIMELINE_ROWS = 200


def simulate(arrival_log: pd.DataFrame, levels: dict[str, str], cfg: Settings) -> SimResult:
    """Stub FCFS result: wait = fcfs_consult_start_ts - arrival_ts, in minutes."""
    log = arrival_log.copy()
    arrival = pd.to_datetime(log["arrival_ts"])
    start = pd.to_datetime(log["fcfs_consult_start_ts"])
    log["wait_min"] = (start - arrival).dt.total_seconds() / 60.0
    log["level"] = log["visit_id"].map(levels).fillna("unknown").astype(str)
    emerg = log.loc[log["level"].isin(["1", "2"]), "wait_min"]
    by_level = {str(k): float(v) for k, v in log.groupby("level")["wait_min"].median().items()}
    return SimResult(
        policy="fcfs",
        n_patients=len(log),
        emergency_wait_median_min=float(emerg.median()) if len(emerg) else 0.0,
        emergency_wait_p90_min=float(emerg.quantile(0.9)) if len(emerg) else 0.0,
        all_wait_p90_min=float(log["wait_min"].quantile(0.9)) if len(log) else 0.0,
        wait_by_level_median_min=by_level,
        timeline_sample=_timeline(log, arrival, start),
    )


def _timeline(log: pd.DataFrame, arrival: pd.Series, start: pd.Series) -> list[dict[str, Any]]:
    """First day of the log, minutes since 08:00, for the replay animation."""
    if log.empty:
        return []
    day = arrival.dt.normalize() + pd.Timedelta(hours=_OPD_START_HOUR)
    first_day = arrival.dt.date == arrival.dt.date.min()
    rows = log.loc[first_day].head(_TIMELINE_ROWS).index
    return [
        {
            "visit_id": str(log.at[i, "visit_id"]),
            "arrival_min": round(float((arrival[i] - day[i]).total_seconds() / 60.0), 2),
            "start_min": round(float((start[i] - day[i]).total_seconds() / 60.0), 2),
            "level": str(log.at[i, "level"]),
        }
        for i in rows
    ]


__all__ = ["simulate"]
