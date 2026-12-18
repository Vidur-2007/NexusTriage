"""Staffing what-if: the same OPD day under 1-5 doctors (L3 spec F7; catalogue 240, 465, 224).

Arrivals and consult minutes come from the pack; levels from our pipeline; the order and start times
from the simulator. The brief staffs 2 doctors, so every other count is a simulated what-if. FCFS at
the brief's 2 doctors is returned once as the reference line.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from nexus.config import Settings
from nexus.sim import summarise
from nexus.sim.queue_model import Policy, QueueConfig, run_queue, utilisation

BRIEF_DOCTORS = 2


def staffing_table(
    arrival_log: pd.DataFrame, levels: dict[str, str], cfg: Settings, counts: range = range(1, 6)
) -> dict[str, Any]:
    """Nexus waits and utilisation for each doctor count, plus FCFS at the brief's 2 doctors."""
    emergency = {str(x) for x in cfg.sim.get("emergency_levels", ["1", "2"])}

    def row(doctors: int, policy: Policy) -> dict[str, Any]:
        served = run_queue(arrival_log, levels, QueueConfig.from_sim({**cfg.sim, "doctors": doctors}), policy)
        res = summarise(
            served,
            served["level"].isin(emergency),
            policy,
            cfg.model_copy(update={"sim": {**cfg.sim, "timeline": {"max_rows": 0}}}),
        )
        return {
            "doctors": doctors,
            "policy": policy,
            "emergency_median": res.emergency_wait_median_min,
            "emergency_p90": res.emergency_wait_p90_min,
            "all_p90": res.all_wait_p90_min,
            "level5_median": res.wait_by_level_median_min.get("5"),  # None when the day has no Level 5
            "utilisation": utilisation(served, doctors),
            "simulated": doctors != BRIEF_DOCTORS,
        }

    return {"rows": [row(n, "nexus") for n in counts], "reference": row(BRIEF_DOCTORS, "fcfs")}


__all__ = ["BRIEF_DOCTORS", "staffing_table"]
