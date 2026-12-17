"""Nonnegative probability blending, learned from fit-period predictions only."""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy.optimize import minimize
from sklearn.metrics import log_loss

from nexus.ml.registry import FloatArray


def learn_weights(probabilities: FloatArray, truth: Any) -> FloatArray:
    """Minimise binary log loss on the simplex; fail visibly if optimisation fails."""
    n = probabilities.shape[1]
    initial = np.full(n, 1 / n)
    if n == 1:
        return initial
    result = minimize(
        lambda w: log_loss(truth, np.clip(probabilities @ w, 1e-7, 1 - 1e-7), labels=[0, 1]),
        initial,
        method="SLSQP",
        bounds=[(0, 1)] * n,
        constraints={"type": "eq", "fun": lambda w: w.sum() - 1},
    )
    if not result.success:
        raise RuntimeError(f"Blend optimisation failed: {result.message}")
    weights = np.maximum(np.asarray(result.x, dtype=float), 0)
    return np.asarray(weights / weights.sum(), dtype=float)


def combine(probabilities: FloatArray, weights: FloatArray, method: str = "weighted_average") -> FloatArray:
    """Combine calibrated probabilities without applying decision costs or safety rules."""
    if method == "safety_max":
        return np.asarray(probabilities.max(axis=1), dtype=float)
    if method != "weighted_average":
        raise ValueError(f"Unsupported blend method: {method}")
    if np.any(weights < 0) or not np.isclose(weights.sum(), 1):
        raise ValueError("Blend weights must be nonnegative and sum to one")
    return np.asarray(probabilities @ weights, dtype=float)
