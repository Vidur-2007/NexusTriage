"""Emergency model diagnostics on the time holdout (Part B validation reports)."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score

from nexus.ml.registry import FloatArray


def reliability(truth: Any, probabilities: FloatArray) -> list[dict[str, Any]]:
    """Ten probability bins, with counts to distinguish empty bins from measured rates."""
    bins = np.minimum((probabilities * 10).astype(int), 9)
    points = []
    for index in range(10):
        mask = bins == index
        points.append(
            {
                "bin": index,
                "count": int(mask.sum()),
                "predicted": float(probabilities[mask].mean()) if mask.any() else None,
                "observed": float(np.asarray(truth)[mask].mean()) if mask.any() else None,
            }
        )
    return points


def emergency_metrics(truth: Any, probabilities: FloatArray) -> dict[str, Any]:
    """Model-only metrics; official full-pipeline score and recall are reported separately."""
    truth = np.asarray(truth, dtype=int)
    points = reliability(truth, probabilities)
    ece = sum(p["count"] * abs(p["predicted"] - p["observed"]) for p in points if p["count"]) / len(truth)
    selected = np.argsort(-probabilities, kind="stable")[: max(1, int(np.ceil(len(truth) * 0.1)))]
    emergencies = int(truth.sum())
    return {
        "average_precision": float(average_precision_score(truth, probabilities)) if emergencies else None,
        "roc_auc": float(roc_auc_score(truth, probabilities)) if 0 < emergencies < len(truth) else None,
        "brier": float(brier_score_loss(truth, probabilities)),
        "ece": float(ece),
        "log_loss": float(log_loss(truth, np.clip(probabilities, 1e-7, 1 - 1e-7), labels=[0, 1])),
        "recall_at_top_10pct": float(truth[selected].sum() / emergencies) if emergencies else None,
        "recall_at_probability_0_5": float(truth[probabilities >= 0.5].sum() / emergencies)
        if emergencies
        else None,
        "n_visits": len(truth),
        "n_emergencies": emergencies,
    }
