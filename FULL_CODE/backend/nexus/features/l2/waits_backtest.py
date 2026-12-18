"""F4 backtest: how far off is ``predict_waits`` on a replayed holdout day (L2 spec "F4"; primer Section 2).

For each date, the day's arrivals go through the same non-preemptive priority queue the simulator uses
(``nexus.sim.queue_model.run_queue``, Nexus policy, ``sim.yaml`` doctors and ranks) with the pipeline's
levels (``nexus.api.sim._levels``, read-only) and the day's real ``consult_minutes``. That gives each
patient's simulated start. At each arrival we rebuild the live queue as it stood at that moment
(patients who have arrived and not yet started, as ``QueueItem`` in ``list_queue`` order, plus the
patients with a doctor at that moment as status "called"), call
``predict_waits`` for the newcomer and compare its p50 and p10-p90 band with the simulated wait.

The predictor does not know about later arrivals; Level 1-2 patients who arrive later jump ahead of
Levels 3-5, so those levels' errors are mostly under-estimates. That is the honest number.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from datetime import datetime
from typing import Any

import numpy as np
import pandas as pd

from nexus.api.sim import _levels
from nexus.config import Settings
from nexus.db.models import QueueItemRow
from nexus.db.queue import LANE_RANK, QueueItem, to_item
from nexus.features.l2.waits import consult_distribution, predict_waits_v1, wait_config
from nexus.sim.queue_model import QueueConfig, run_queue

LEVEL_ORDER = ["1", "ABSTAIN", "2", "3", "4", "5"]


def _item(row: dict[str, Any], cfg: Settings, now: datetime, status: str = "waiting") -> QueueItem:
    q = QueueItemRow(
        visit_id=row["visit_id"], level=row["level"], triaged_level=row["level"], department="",
        red_flags="", arrival_ts=row["arrival"], status=status, updated_at=now,
    )  # fmt: skip
    return to_item(q, cfg.policy, now)


def _summary(errors: list[float], covered: list[bool], actual: list[float]) -> dict[str, float | int]:
    return {
        "n": len(errors),
        "mae_min": round(float(np.mean(errors)), 2) if errors else 0.0,
        "coverage_p10_p90": round(float(np.mean(covered)), 3) if covered else 0.0,
        "actual_wait_median_min": round(float(np.median(actual)), 2) if actual else 0.0,
    }


def backtest_day(log: pd.DataFrame, levels: dict[str, str], cfg: Settings) -> pd.DataFrame:
    """One row per arrival: level, simulated wait, predicted p10/p50/p90."""
    qcfg = replace(QueueConfig.from_sim(cfg.sim, aging=False), doctors=wait_config(cfg).doctors)
    served = run_queue(log, levels, qcfg, "nexus")
    served = served[served["level"] != ""].reset_index(drop=True)
    pool = consult_distribution(cfg)
    arrival = served["arrival"].to_numpy()
    start = served["start_ts"].to_numpy()
    end = (
        served["start_ts"] + pd.to_timedelta(served["consult_minutes"].astype(float), unit="min")
    ).to_numpy()
    recs: list[dict[str, Any]] = [
        {"visit_id": str(v), "level": str(lv), "arrival": a.to_pydatetime(), "wait_min": float(w)}
        for v, lv, a, w in zip(
            served["visit_id"], served["level"], pd.DatetimeIndex(served["arrival"]), served["wait_min"],
            strict=True,
        )
    ]  # fmt: skip
    rows: list[dict[str, Any]] = []
    for i, r in enumerate(recs):
        now: datetime = r["arrival"]
        waiting = np.flatnonzero((arrival <= arrival[i]) & (start > arrival[i]))
        waiting = np.union1d(waiting, [i])
        items = sorted(
            (_item(recs[j], cfg, now) for j in waiting),
            key=lambda it: (LANE_RANK[str(it.level)], not it.overdue, it.arrival_ts),
        )
        cut = next(k for k, it in enumerate(items) if it.visit_id == r["visit_id"])
        in_consult = np.flatnonzero((start <= arrival[i]) & (end > arrival[i]))
        called = [_item(recs[j], cfg, now, "called") for j in in_consult]  # with a doctor right now
        est = predict_waits_v1(called + items[: cut + 1], now, cfg, consult=pool)[r["visit_id"]]
        rows.append({
            "visit_id": r["visit_id"], "level": r["level"], "actual": r["wait_min"], "position": est.position,
            "p10": est.minutes_p10, "p50": est.minutes_p50, "p90": est.minutes_p90,
        })  # fmt: skip
    return pd.DataFrame(rows)


def run_backtest(cfg: Settings, dates: list[str]) -> dict[str, Any]:
    """MAE (p50 vs simulated wait) and p10-p90 coverage per level, per date and overall."""
    path = cfg.data_path("arrival_log")
    full = pd.read_csv(path, dtype={"visit_id": str, "opd_date": str})
    frames: list[pd.DataFrame] = []
    per_date: dict[str, Any] = {}
    for day in dates:
        log = full[full["opd_date"] == day].reset_index(drop=True)
        if log.empty:
            continue
        res = backtest_day(log, _levels(cfg, set(log["visit_id"])), cfg)
        res["date"] = day
        frames.append(res)
        per_date[day] = _by_level(res)
    allres = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    wc = wait_config(cfg)
    return {
        "label": "simulated day",
        "dates": list(per_date),
        "method": (
            f"Nexus priority queue, {wc.doctors} doctors from 08:00, pipeline levels, the day's real "
            f"consult_minutes; predictor sees only the queue at each arrival ({wc.draws} draws, seed "
            f"{wc.seed}, consult distribution from the train split)."
        ),
        "overall": _by_level(allres) if len(allres) else {},
        "per_date": per_date,
    }


def _by_level(res: pd.DataFrame) -> dict[str, Any]:
    err: dict[str, list[float]] = defaultdict(list)
    cov: dict[str, list[bool]] = defaultdict(list)
    act: dict[str, list[float]] = defaultdict(list)
    for r in res.to_dict("records"):
        actual, p10, p50, p90 = (float(r[k]) for k in ("actual", "p10", "p50", "p90"))
        for key in (str(r["level"]), "all"):
            err[key].append(abs(p50 - actual))
            cov[key].append(p10 - 0.05 <= actual <= p90 + 0.05)  # bands are rounded to 0.1 min
            act[key].append(actual)
    keys = [k for k in LEVEL_ORDER if k in err] + ["all"]
    return {k: _summary(err[k], cov[k], act[k]) for k in keys}


__all__ = ["run_backtest"]
