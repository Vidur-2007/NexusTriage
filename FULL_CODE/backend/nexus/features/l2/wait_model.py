"""F34 wait model v2: LightGBM quantile models (p10, p50, p90) on queue snapshots.

``tools/wait_model.py`` trains them on simulated train-split days (3-22 Aug: the pack's real arrivals and
consult minutes, the pipeline's levels, the same non-preemptive priority queue as the F4 backtest) and
evaluates v1 (F4's Monte Carlo) and v2 on the holdout days. It writes ``models/wait_model.joblib`` (gitignored)
and ``backend/reports/wait_model.json``. v2 is used only when the model file exists **and** the report,
written for that exact file (sha256), says v2 beat v1 on overall MAE; otherwise F4's v1 stays the default.

The features are built here so training and live prediction compute them the same way: patients ahead by
level, own level, minutes already waited, minutes since 08:00, weekday, a short-day flag (Sundays and
Independence Day, 08:00-11:00 in the pack), doctors, arrivals in the last 30 minutes, patients with a
doctor now. Live, "arrivals in the last 30 minutes" counts the queue items only (seen patients have left
the queue), so it can read a little low.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import joblib
import numpy as np
import numpy.typing as npt
from pydantic import BaseModel

from nexus.config import Settings
from nexus.db.queue import LANE_RANK, QueueItem

log = logging.getLogger(__name__)

LEVELS = ("1", "ABSTAIN", "2", "3", "4", "5")
FEATURES = [*(f"ahead_{lv}" for lv in LEVELS), "own_rank", "waited_min", "minutes_open", "weekday",
            "short_day", "doctors", "arrivals_30", "in_consult"]  # fmt: skip
QUANTILES = (0.1, 0.5, 0.9)
OPEN_HOUR = 8
SHORT_DATES = {(8, 15)}  # Independence Day (pack README: 08:00-11:00, like Sundays)
REPORT_PATH = Path(__file__).resolve().parents[3] / "reports" / "wait_model.json"
MODEL_FILE = "wait_model.joblib"


class ModelStatus(BaseModel):
    """Which wait model the API uses, and why."""

    version: Literal["v1", "v2"]
    reason: str
    v1_mae: float | None = None
    v2_mae: float | None = None


def short_day(day: datetime) -> bool:
    return day.weekday() == 6 or (day.month, day.day) in SHORT_DATES


def feature_row(
    ahead: Counter[str],
    level: str,
    waited_min: float,
    now: datetime,
    doctors: int,
    arrivals_30: int,
    in_consult: int,
) -> list[float]:
    """One patient's features, in ``FEATURES`` order."""
    opening = now.replace(hour=OPEN_HOUR, minute=0, second=0, microsecond=0)
    return [
        *(float(ahead.get(lv, 0)) for lv in LEVELS),
        float(LANE_RANK.get(level, 5.0)), max(waited_min, 0.0), (now - opening).total_seconds() / 60,
        float(now.weekday()), float(short_day(now)), float(doctors), float(arrivals_30), float(in_consult),
    ]  # fmt: skip


def queue_features(
    queue: Sequence[QueueItem], now: datetime, doctors: int, arrivals_30: int, in_consult: int
) -> npt.NDArray[np.float64]:
    """Features for every waiting patient of ``queue`` (already in ``list_queue`` order, waiting only)."""
    rows: list[list[float]] = []
    ahead: Counter[str] = Counter()
    for it in queue:
        waited = (now - it.arrival_ts).total_seconds() / 60
        rows.append(feature_row(ahead, str(it.level), waited, now, doctors, arrivals_30, in_consult))
        ahead[str(it.level)] += 1
    return np.asarray(rows, dtype=np.float64).reshape(len(rows), len(FEATURES))


def model_path(cfg: Settings) -> Path:
    return cfg.resolved_models_dir / MODEL_FILE


def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@lru_cache(maxsize=2)
def _load(path: str, _mtime: int) -> dict[str, Any]:
    bundle: dict[str, Any] = joblib.load(path)
    return bundle


def load_bundle(cfg: Settings) -> dict[str, Any] | None:
    """The trained bundle ``{models: {0.1: ..., 0.5: ..., 0.9: ...}, features: [...]}``, or None."""
    path = model_path(cfg)
    if not path.is_file():
        return None
    return _load(str(path), path.stat().st_mtime_ns)


def model_status(cfg: Settings, report_path: Path = REPORT_PATH) -> ModelStatus:
    """v2 only if the model file exists and its report says it beat v1 on overall MAE."""
    path = model_path(cfg)
    if not path.is_file():
        return ModelStatus(version="v1", reason="no wait model v2 file: tools/wait_model.py has not been run")
    if not report_path.is_file():
        return ModelStatus(
            version="v1", reason="wait model v2 has no report (backend/reports/wait_model.json)"
        )
    report = json.loads(report_path.read_text())
    v1 = report.get("v1", {}).get("all", {}).get("mae_min")
    v2 = report.get("v2", {}).get("all", {}).get("mae_min")
    if report.get("model_sha256") != file_sha256(path):
        return ModelStatus(
            version="v1", reason="the report was written for another model file", v1_mae=v1, v2_mae=v2
        )
    if report.get("winner") != "v2":
        return ModelStatus(
            version="v1",
            reason=f"v2 did not beat v1 on the holdout days (MAE {v2} vs {v1} min)",
            v1_mae=v1,
            v2_mae=v2,
        )
    return ModelStatus(
        version="v2", reason=f"v2 beat v1 on the holdout days (MAE {v2} vs {v1} min)", v1_mae=v1, v2_mae=v2
    )


def predict_quantiles(bundle: dict[str, Any], X: npt.NDArray[np.float64]) -> npt.NDArray[np.float64]:  # noqa: N803
    """``(n, 3)`` p10/p50/p90 minutes, clipped at 0 and sorted so p10 <= p50 <= p90."""
    import pandas as pd

    frame = pd.DataFrame(X, columns=bundle.get("features", FEATURES))
    cols = [np.asarray(bundle["models"][q].predict(frame), dtype=np.float64) for q in QUANTILES]
    out = np.sort(np.clip(np.column_stack(cols), 0.0, None), axis=1)
    return np.asarray(out, dtype=np.float64)


def arrivals_within(items: Sequence[QueueItem], now: datetime, minutes: float = 30) -> int:
    since = now - timedelta(minutes=minutes)
    return sum(since <= it.arrival_ts <= now for it in items)


__all__ = [
    "FEATURES",
    "QUANTILES",
    "REPORT_PATH",
    "ModelStatus",
    "arrivals_within",
    "feature_row",
    "file_sha256",
    "load_bundle",
    "model_path",
    "model_status",
    "predict_quantiles",
    "queue_features",
    "short_day",
]
