"""Isotonic probability calibration on fit-period OOF predictions (Part B spec)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from sklearn.isotonic import IsotonicRegression

from nexus.ml.registry import FloatArray


@dataclass
class Calibrator:
    """Monotone binary calibrator, with an explicit constant fallback for tiny fixtures."""

    estimator: Any = None
    prior: float = 0.0

    def fit(self, probabilities: FloatArray, truth: Any) -> Calibrator:
        """Fit only on out-of-fold scores from the fitting period."""
        self.prior = float(np.mean(truth))
        self.estimator = None
        if len(np.unique(probabilities)) > 1 and len(np.unique(truth)) > 1:
            self.estimator = IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1)
            self.estimator.fit(probabilities, truth)
        return self

    def predict(self, probabilities: FloatArray) -> FloatArray:
        """Return finite probabilities in [0, 1], including scores outside the fit range."""
        if self.estimator is None:
            return np.full(len(probabilities), self.prior, dtype=float)
        return np.asarray(self.estimator.predict(probabilities), dtype=float)


def cross_calibrate(raw: FloatArray, truth: Any, fold_ids: Any) -> tuple[FloatArray, Calibrator]:
    """Learn blend weights using calibration predictions that exclude their own labels."""
    result = np.empty(len(raw), dtype=float)
    for fold in np.unique(fold_ids):
        valid = fold_ids == fold
        calibrator = Calibrator().fit(raw[~valid], truth[~valid])
        result[valid] = calibrator.predict(raw[valid])
    return result, Calibrator().fit(raw, truth)
