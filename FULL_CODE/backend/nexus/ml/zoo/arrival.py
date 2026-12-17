"""Transparent arrival-only emergency reference, estimated from fitting visits."""

from __future__ import annotations

from typing import Any

import numpy as np


def logit(probabilities: Any) -> Any:
    values = np.clip(probabilities, 1e-7, 1 - 1e-7)
    return np.log(values / (1 - values))


class ArrivalPrior:
    """One-feature empirical risk model; a conservative reference, never a clinical diagnosis."""

    def fit(self, X: Any, y: Any) -> ArrivalPrior:  # noqa: N803
        self.classes_ = np.array([0, 1])
        self.prior = float(np.mean(y))
        modes = np.asarray(X["arrival_mode"])
        self.rates = {str(mode): float(np.mean(np.asarray(y)[modes == mode])) for mode in np.unique(modes)}
        self.base_margin = float(np.mean([logit(self.rates[str(mode)]) for mode in modes]))
        return self

    def predict_proba(self, X: Any) -> Any:  # noqa: N803
        values = np.array([self.rates.get(str(mode), self.prior) for mode in X["arrival_mode"]])
        return np.column_stack([1 - values, values])

    def explain(self, X: Any) -> Any:  # noqa: N803
        return (logit(self.predict_proba(X)[:, 1]) - self.base_margin)[:, None]
