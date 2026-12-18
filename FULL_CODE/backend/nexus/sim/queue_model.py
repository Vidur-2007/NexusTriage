"""Discrete-event model of the OPD consulting room (Part C spec "Queue simulation"; primer Section 2).

``doctors`` servers start at ``opd_start`` each day and see one patient at a time for that visit's
``consult_minutes`` (non-preemptive). Whenever a doctor is free, the waiting patient with the smallest key
is called: ``(arrival, token)`` under FCFS, ``(rank, arrival, token)`` under the Nexus policy, where the
rank comes from the triage level (``sim.yaml: priority_rank``) and, with aging on, falls by one per
``minutes_per_rank`` waited down to ``floor_rank``. Times are kept in integer milliseconds, so the FCFS
policy reproduces the organisers' ``fcfs_consult_start_ts`` to the second.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np
import pandas as pd

Policy = Literal["fcfs", "nexus"]
_MS_PER_MIN = 60_000


@dataclass(frozen=True)
class QueueConfig:
    """The ``sim.yaml`` settings the event loop needs."""

    doctors: int = 2
    opd_start: str = "08:00"
    priority_rank: dict[str, int] = field(default_factory=dict)
    missing_level_rank: int = 3
    aging: bool = False
    minutes_per_rank: float = 30.0
    floor_rank: int = 3

    @classmethod
    def from_sim(cls, sim: dict[str, Any], *, aging: bool | None = None) -> QueueConfig:
        """Build from ``cfg.sim``; ``aging`` overrides ``sim.yaml: aging.enabled``."""
        age = sim.get("aging") or {}
        return cls(
            doctors=int(sim.get("doctors", 2)),
            opd_start=str(sim.get("opd_start", "08:00")),
            priority_rank={str(k): int(v) for k, v in (sim.get("priority_rank") or {}).items()},
            missing_level_rank=int(sim.get("missing_level_rank", 3)),
            aging=bool(age.get("enabled", False)) if aging is None else aging,
            minutes_per_rank=float(age.get("minutes_per_rank", 30)),
            floor_rank=int(age.get("floor_rank", 3)),
        )


def run_queue(
    arrival_log: pd.DataFrame, levels: dict[str, str], qcfg: QueueConfig, policy: Policy
) -> pd.DataFrame:
    """Serve every visit of ``arrival_log``; return it sorted by arrival with ``start_ts`` and ``wait_min``.

    Adds ``day_start`` (opd_start of that date), ``level`` (from ``levels``, "" when missing),
    ``rank`` (the priority rank used before aging) and ``end_ts`` (when that consult ends). Each
    ``opd_date`` is an independent day. ``utilisation`` turns the frame into busy / available minutes.
    """
    log = arrival_log.copy()
    log["arrival"] = pd.to_datetime(log["arrival_ts"])
    log["day_start"] = pd.to_datetime(log["opd_date"].astype(str) + " " + qcfg.opd_start)
    log["level"] = log["visit_id"].map(levels).fillna("").astype(str)
    log["rank"] = log["level"].map(qcfg.priority_rank).fillna(qcfg.missing_level_rank).astype(int)
    log = log.sort_values(["opd_date", "arrival", "token_no"], kind="stable").reset_index(drop=True)
    arr_ms = ((log["arrival"] - log["day_start"]).dt.total_seconds() * 1000).round().to_numpy("int64")
    dur_ms = (log["consult_minutes"].astype(float) * _MS_PER_MIN).round().to_numpy("int64")
    ranks = log["rank"].to_numpy("int64") if policy == "nexus" else np.zeros(len(log), dtype="int64")
    start_ms = np.zeros(len(log), dtype="int64")
    for idx in log.groupby("opd_date", sort=False).indices.values():
        start_ms[idx] = _serve_day(
            arr_ms[idx].tolist(),
            dur_ms[idx].tolist(),
            ranks[idx].tolist(),
            qcfg,
            aging=qcfg.aging and policy == "nexus",
        )
    log["start_ts"] = log["day_start"] + pd.to_timedelta(start_ms, unit="ms")
    log["wait_min"] = (start_ms - arr_ms) / _MS_PER_MIN
    log["end_ts"] = log["start_ts"] + pd.to_timedelta(dur_ms, unit="ms")
    return log


def utilisation(served: pd.DataFrame, doctors: int) -> float:
    """Busy minutes / available minutes over every day of a ``run_queue`` frame.

    A doctor is available from ``opd_start`` until the day's last consult ends (the OPD has no fixed
    closing time in the pack), so 1.0 means no doctor was ever idle while the OPD was open.
    """
    if served.empty:
        return 0.0
    busy = float(served["consult_minutes"].astype(float).sum())
    span = served.groupby("opd_date")["end_ts"].max() - served.groupby("opd_date")["day_start"].first()
    available = float(span.dt.total_seconds().sum()) / 60.0 * max(1, doctors)
    return round(busy / available, 4) if available > 0 else 0.0


def _serve_day(
    arr: list[int], dur: list[int], rank: list[int], qcfg: QueueConfig, *, aging: bool
) -> list[int]:
    """Start time (ms after opd_start) of each patient; inputs are in arrival order."""
    n = len(arr)
    starts = [0] * n
    free = [0] * max(1, qcfg.doctors)  # each doctor's next free time
    heapq.heapify(free)
    waiting: list[tuple[int, int, int]] = []  # (rank, arrival, i); i keeps arrival/token order
    nxt = 0
    for _ in range(n):
        t = heapq.heappop(free)
        if nxt < n and not waiting and arr[nxt] > t:
            t = arr[nxt]
        while nxt < n and arr[nxt] <= t:
            heapq.heappush(waiting, (rank[nxt], arr[nxt], nxt))
            nxt += 1
        i = _pick_aged(waiting, t, qcfg) if aging else heapq.heappop(waiting)[2]
        starts[i] = max(t, arr[i])
        heapq.heappush(free, starts[i] + dur[i])
    return starts


def _pick_aged(waiting: list[tuple[int, int, int]], t: int, qcfg: QueueConfig) -> int:
    """Remove and return the patient with the smallest aged key ``(effective rank, arrival, i)``."""
    step = qcfg.minutes_per_rank * _MS_PER_MIN

    def key(item: tuple[int, int, int]) -> tuple[float, int, int]:
        rank, a, i = item
        if rank <= qcfg.floor_rank:
            return float(rank), a, i
        return max(float(qcfg.floor_rank), rank - (t - a) / step), a, i

    best = min(range(len(waiting)), key=lambda j: key(waiting[j]))
    item = waiting[best]
    waiting[best] = waiting[-1]
    waiting.pop()
    heapq.heapify(waiting)
    return item[2]


__all__ = ["QueueConfig", "run_queue", "utilisation"]
