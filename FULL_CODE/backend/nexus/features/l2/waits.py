"""F4 predicted wait per patient (L2 spec "F4"; primer Section 2 for the queue order).

``predict_waits(items, now, cfg)`` walks the live queue in ``list_queue`` order (lane rank, overdue
first, arrival), leaves out items whose status is in ``exclude_status`` (called, seen), and estimates
each patient's remaining wait by Monte Carlo: per draw, everyone ahead gets a consult time sampled from
the pack's empirical ``consult_minutes`` and the ``doctors`` servers are simulated non-preemptively
(the next patient goes to whichever doctor frees first). A doctor with a patient whose status is in
``busy_status`` (called) frees after a sampled remaining consult (uniform fraction of a sampled consult);
the other doctors are free at ``now``.

Consult minutes are synthetic in the pack and independent of the patient's condition, so one
distribution serves every level. The distribution comes from the train split of ``arrival_log.csv``
(so a backtest on the holdout days does not see its own days), falling back to
``consult_minutes_fallback`` when the file is missing. Settings come from ``config/features/waits.yaml``.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pydantic import BaseModel, Field

from nexus.config import Settings
from nexus.db.queue import QueueItem
from nexus.features.l2._config import feature_config

ASSUMES = "Assumes no new emergencies arrive; Level 3–5 waits grow if they do."

# Used only until config/features/waits.yaml exists; the same values as the L2 spec.
_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "doctors": 2,
    "consult_minutes_fallback": 0.7,
    "draws": 300,
    "seed": 11,
    "exclude_status": ["called", "seen"],
    "busy_status": ["called"],
}


class WaitConfig(BaseModel):
    """The ``config/features/waits.yaml`` settings."""

    enabled: bool = True
    doctors: int = Field(default=2, ge=1)
    consult_minutes_fallback: float = Field(default=0.7, gt=0)
    draws: int = Field(default=300, ge=1)
    seed: int = 11
    exclude_status: list[str] = Field(default_factory=lambda: ["called", "seen"])
    busy_status: list[str] = Field(default_factory=lambda: ["called"])


class WaitEstimate(BaseModel):
    """Expected remaining wait of one queued patient, in minutes from ``now``."""

    visit_id: str
    position: int = Field(description="1 = next to be seen")
    ahead: dict[str, int] = Field(description="patients ahead, counted by level (1-5, ABSTAIN)")
    minutes_p10: float
    minutes_p50: float
    minutes_p90: float
    assumes: str = ASSUMES


def wait_config(cfg: Settings) -> WaitConfig:
    """``config/features/waits.yaml`` (``cfg.features["waits"]`` once the scaffold loads it)."""
    return WaitConfig.model_validate(feature_config(cfg, "waits", _DEFAULTS))


def consult_distribution(cfg: Settings) -> npt.NDArray[np.float64]:
    """Empirical ``consult_minutes`` (train split of ``arrival_log.csv``); cached per file and split."""
    path = cfg.data_path("arrival_log")
    split = cfg.paths.splits.get("train")
    start, end = (split.start.isoformat(), split.end.isoformat()) if split else ("", "")
    if not path.is_file():
        return np.array([wait_config(cfg).consult_minutes_fallback], dtype=np.float64)
    return _read_consult(str(path), path.stat().st_mtime_ns, start, end)


@lru_cache(maxsize=4)
def _read_consult(path: str, _mtime: int, start: str, end: str) -> npt.NDArray[np.float64]:
    log = pd.read_csv(Path(path), usecols=["opd_date", "consult_minutes"], dtype={"opd_date": str})
    days = log[(log["opd_date"] >= start) & (log["opd_date"] <= end)] if start else log
    raw = (days if len(days) else log)["consult_minutes"].dropna().astype(float).to_numpy()
    values: npt.NDArray[np.float64] = np.asarray(raw[raw > 0], dtype=np.float64)
    return values if len(values) else np.array([_DEFAULTS["consult_minutes_fallback"]], dtype=np.float64)


def _start_times(
    durations: npt.NDArray[np.float64], free: npt.NDArray[np.float64]
) -> npt.NDArray[np.float64]:
    """Start minute of each column for every draw (row); everyone present at 0; ``free`` is (draws, doctors)."""
    draws, n = durations.shape
    free = free.copy()
    starts = np.empty((draws, n))
    rows = np.arange(draws)
    for i in range(n):
        k = free.argmin(axis=1)
        starts[:, i] = free[rows, k]
        free[rows, k] += durations[:, i]
    return starts


def predict_waits(
    items: Sequence[QueueItem],
    now: datetime,
    cfg: Settings,
    *,
    consult: npt.NDArray[np.float64] | None = None,
) -> dict[str, WaitEstimate]:
    """Expected remaining wait of every waiting patient, keyed by ``visit_id`` (v2 when it is active).

    ``items`` must already be in ``list_queue`` order. ``now`` is the queue clock; estimates are
    minutes from it. ``consult`` forces v1 with that consult-time distribution (tests, the F4 backtest).
    """
    if consult is None:
        from nexus.features.l2.wait_model import load_bundle, model_status

        if model_status(cfg).version == "v2":
            bundle = load_bundle(cfg)
            if bundle is not None:
                return predict_waits_v2(items, now, cfg, bundle)
    return predict_waits_v1(items, now, cfg, consult=consult)


def predict_waits_v2(
    items: Sequence[QueueItem], now: datetime, cfg: Settings, bundle: dict[str, Any]
) -> dict[str, WaitEstimate]:
    """F34 v2: the LightGBM quantile models on each waiting patient's queue snapshot.

    Each band is raised to at least the band of the patient ahead (a running maximum along the queue): the
    model sees every patient on their own, and "already waited" can make a later patient look quicker.
    """
    from nexus.features.l2.wait_model import arrivals_within, predict_quantiles, queue_features

    wc = wait_config(cfg)
    queue = [it for it in items if it.status not in set(wc.exclude_status)]
    if not queue:
        return {}
    busy = min(sum(it.status in set(wc.busy_status) for it in items), wc.doctors)
    q = predict_quantiles(bundle, queue_features(queue, now, wc.doctors, arrivals_within(items, now), busy))
    # Nobody can be expected to start before a patient ahead of them (non-preemptive queue): running max.
    q = np.maximum.accumulate(q, axis=0)
    out: dict[str, WaitEstimate] = {}
    ahead: Counter[str] = Counter()
    for i, it in enumerate(queue):
        out[it.visit_id] = WaitEstimate(
            visit_id=it.visit_id, position=i + 1, ahead=dict(ahead),
            minutes_p10=round(float(q[i, 0]), 1), minutes_p50=round(float(q[i, 1]), 1), minutes_p90=round(float(q[i, 2]), 1),
        )  # fmt: skip
        ahead[str(it.level)] += 1
    return out


def predict_waits_v1(
    items: Sequence[QueueItem],
    now: datetime,
    cfg: Settings,
    *,
    consult: npt.NDArray[np.float64] | None = None,
) -> dict[str, WaitEstimate]:
    """F4 v1: Monte Carlo over the queue with the pack's consult-minute distribution."""
    del now  # waits are measured from the queue clock; the walk itself needs no absolute time
    wc = wait_config(cfg)
    queue = [it for it in items if it.status not in set(wc.exclude_status)]
    if not queue:
        return {}
    busy = min(sum(it.status in set(wc.busy_status) for it in items), wc.doctors)
    pool = consult if consult is not None else consult_distribution(cfg)
    rng = np.random.default_rng(wc.seed)
    durations = rng.choice(pool, size=(wc.draws, len(queue)), replace=True)
    free = np.zeros((wc.draws, wc.doctors))
    free[:, :busy] = rng.random((wc.draws, busy)) * rng.choice(pool, size=(wc.draws, busy), replace=True)
    starts = _start_times(durations, free)
    p10, p50, p90 = np.percentile(starts, [10, 50, 90], axis=0)
    out: dict[str, WaitEstimate] = {}
    ahead: Counter[str] = Counter()
    for i, it in enumerate(queue):
        out[it.visit_id] = WaitEstimate(
            visit_id=it.visit_id,
            position=i + 1,
            ahead=dict(ahead),
            minutes_p10=round(float(p10[i]), 1),
            minutes_p50=round(float(p50[i]), 1),
            minutes_p90=round(float(p90[i]), 1),
        )
        ahead[str(it.level)] += 1
    return out


__all__ = [
    "ASSUMES",
    "WaitConfig",
    "WaitEstimate",
    "consult_distribution",
    "predict_waits",
    "predict_waits_v1",
    "predict_waits_v2",
    "wait_config",
]
