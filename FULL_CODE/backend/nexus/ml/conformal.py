"""Split-conformal sets using reserved fit-period days (Part B Phase 3)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from nexus.ml.registry import FloatArray

CLASSES = ("1/2", "3", "4", "5")


@dataclass
class Conformal:
    """Finite-sample corrected split-conformal threshold; temporal exchangeability is unproven."""

    alpha: float = 0.1
    threshold: float = 1.0
    n_calibration: int = 0

    def fit(self, probabilities: FloatArray, truth: Any) -> Conformal:
        """Calibration rows must be excluded from every base-model and calibrator fit."""
        if not 0 < self.alpha < 1 or not len(truth):
            raise ValueError("Conformal calibration needs nonempty data and 0 < alpha < 1")
        scores = 1 - probabilities[np.arange(len(truth)), np.asarray(truth, dtype=int)]
        rank = int(np.ceil((len(scores) + 1) * (1 - self.alpha)))
        self.threshold = float(np.sort(scores)[rank - 1]) if rank <= len(scores) else 1.0
        self.n_calibration = len(scores)
        return self

    def sets(self, probabilities: FloatArray) -> list[list[str]]:
        """An empty set is retained honestly rather than forcing a claimed-coverage class."""
        return [
            [label for label, p in zip(CLASSES, row, strict=True) if 1 - p <= self.threshold]
            for row in probabilities
        ]


def joint(emergency: FloatArray, severity: FloatArray, classes: list[str]) -> FloatArray:
    """Map conditional severity and emergency probability onto E/3/4/5."""
    values = np.zeros((len(emergency), 4), dtype=float)
    values[:, 0] = emergency
    for col, label in enumerate(classes):
        values[:, int(label) - 2] = (1 - emergency) * severity[:, col]
    return values
