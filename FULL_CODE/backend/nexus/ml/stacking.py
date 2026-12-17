"""OOF-trained emergency stacker; uses no holdout labels (Part B Phase 2)."""

from __future__ import annotations

from typing import Any

import numpy as np

from nexus.ml.features import FeatureFrame
from nexus.ml.registry import FloatArray


def meta_features(probabilities: FloatArray, frame: FeatureFrame) -> FloatArray:
    """Model probabilities plus missing-vital count, lexicon presence and disagreement."""
    return np.column_stack(
        [
            probabilities,
            frame.table["usable_count"].to_numpy(dtype=float),
            (frame.table["flag_count"].to_numpy() > 0).astype(float),
            probabilities.std(axis=1),
        ]
    )


def fit_stacker(probabilities: FloatArray, frame: FeatureFrame, truth: Any) -> Any:
    """Train only on cross-calibrated OOF features; preserve natural class frequencies."""
    from sklearn.dummy import DummyClassifier

    from nexus.ml.registry import create

    model: Any = create("logreg", {"models": {"logreg": {"max_iter": 1000, "C": 1.0}}})
    if len(np.unique(truth)) < 2:
        model = DummyClassifier(strategy="prior")
    return model.fit(meta_features(probabilities, frame), truth)
