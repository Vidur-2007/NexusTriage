"""OPD queue simulation, FCFS vs Nexus priority (Part C spec "Queue simulation"; primer Section 2).

Public function: ``simulate(arrival_log, levels, cfg) -> SimResult`` (master spec Sections 4 and 7).
``levels`` maps visit_id -> "1".."5" or "ABSTAIN"; ``sim.yaml: emergency_levels`` ("1", "2") count as
emergencies. The policy is ``cfg.sim["policy"]`` (the API passes "fcfs" and "nexus" in turn); aging is
``cfg.sim["aging"]["enabled"]``. The event loop lives in ``queue_model``.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from nexus.config import Settings
from nexus.contracts import SimResult
from nexus.sim.queue_model import Policy, QueueConfig, run_queue


def simulate(arrival_log: pd.DataFrame, levels: dict[str, str], cfg: Settings) -> SimResult:
    """Simulate the consulting room for every day in ``arrival_log`` under ``cfg.sim["policy"]``."""
    policy: Policy = "fcfs" if str(cfg.sim.get("policy", "nexus")) == "fcfs" else "nexus"
    served = run_queue(arrival_log, levels, QueueConfig.from_sim(cfg.sim), policy)
    emergency = {str(x) for x in cfg.sim.get("emergency_levels", ["1", "2"])}
    return summarise(served, served["level"].isin(emergency), policy, cfg)


def summarise(served: pd.DataFrame, emergency: pd.Series, policy: Policy, cfg: Settings) -> SimResult:
    """SimResult of a ``run_queue`` frame; ``emergency`` marks the rows whose waits count as emergencies."""
    waits = served["wait_min"]
    emerg = waits[emergency.to_numpy()]
    level = served["level"].replace("", "unknown")
    by_level = {str(k): round(float(v), 2) for k, v in waits.groupby(level).median().items()}
    return SimResult(
        policy=policy,
        n_patients=len(served),
        emergency_wait_median_min=_q(emerg, 0.5),
        emergency_wait_p90_min=_q(emerg, 0.9),
        all_wait_p90_min=_q(waits, 0.9),
        wait_by_level_median_min=by_level,
        timeline_sample=_timeline(served, level, cfg.sim.get("timeline") or {}),
    )


def _q(values: pd.Series, q: float) -> float:
    return round(float(values.quantile(q)), 2) if len(values) else 0.0


def _timeline(served: pd.DataFrame, level: pd.Series, spec: dict[str, Any]) -> list[dict[str, Any]]:
    """One day for D's replay animation: minutes since opd_start, in arrival order."""
    if served.empty:
        return []
    day = str(spec.get("date") or served["opd_date"].astype(str).min())
    rows = served.index[served["opd_date"].astype(str) == day][: int(spec.get("max_rows", 1000))]
    base = served["day_start"]
    out = [
        {
            "visit_id": str(served.at[i, "visit_id"]),
            "arrival_min": round((served.at[i, "arrival"] - base[i]).total_seconds() / 60.0, 2),
            "start_min": round((served.at[i, "start_ts"] - base[i]).total_seconds() / 60.0, 2),
            "consult_min": round(float(served["consult_minutes"].iloc[i]), 2),
            "level": str(level[i]),
        }
        for i in rows
    ]
    if spec.get("include_end"):  # F23 side-by-side replay: when each consult ends
        for row, i in zip(out, rows, strict=True):
            row["end_min"] = round((served.at[i, "end_ts"] - base[i]).total_seconds() / 60.0, 2)
    return out


__all__ = ["simulate"]
