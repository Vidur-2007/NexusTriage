"""Calibrated multiclass and per-code task heads (Part B Phase 2; primer Sections 4/5)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from nexus.ml.calibrate import Calibrator, cross_calibrate
from nexus.ml.features import FeatureEncoder, FeatureFrame
from nexus.ml.registry import FloatArray, Model, cat_frame


def prepare(frame: FeatureFrame, encoder: FeatureEncoder, columns: list[str]) -> dict[str, Any]:
    """Prepare each representation once for all tasks, preserving fitted column order."""
    sparse = encoder.transform(frame)
    return {
        "logreg": sparse,
        "lightgbm": sparse,
        "catboost": cat_frame(frame, columns),
        "xgboost": encoder.dense(frame, text=True),
        "ebm": encoder.dense(frame),
        "cost_weighted_lightgbm": sparse,
        "arrival_prior": frame.table[["arrival_mode"]],
    }


def aligned(model: Model, matrix: Any, classes: int) -> FloatArray:
    """Align class columns, including folds where a rare department is absent."""
    values = np.asarray(model.predict_proba(matrix), dtype=float)
    if values.ndim == 1:
        values = values[:, None]
    result = np.zeros((len(values), classes), dtype=float)
    for col, label in enumerate(model.classes_):
        result[:, int(label)] = values[:, col]
    return result


def normalise(values: FloatArray) -> FloatArray:
    """Normalise a categorical distribution with a uniform fallback for all-zero rows."""
    values = np.clip(np.asarray(values, dtype=float), 0, 1)
    total = values.sum(axis=-1, keepdims=True)
    return np.asarray(
        np.divide(values, total, out=np.full_like(values, 1 / values.shape[-1]), where=total > 0), dtype=float
    )


@dataclass
class TaskHead:
    """Models, OOF-fitted calibrators and simplex weights for one supervised task."""

    classes: list[str]
    models: dict[str, Model] = field(default_factory=dict)
    calibrators: dict[str, list[Calibrator]] = field(default_factory=dict)
    weights: dict[str, float] = field(default_factory=dict)

    def predict(self, inputs: dict[str, Any], active: set[str] | None = None) -> FloatArray:
        """Return a calibrated one-vs-rest, renormalised model average."""
        values = []
        names = [name for name in self.models if active is None or name in active]
        if not names:
            raise ValueError("No enabled models for this task head")
        total = sum(self.weights[name] for name in names)
        for name in names:
            model = self.models[name]
            raw = aligned(model, inputs[name], len(self.classes))
            calibrated = np.column_stack([c.predict(raw[:, i]) for i, c in enumerate(self.calibrators[name])])
            weight = self.weights[name] / total if total else 1 / len(names)
            values.append(normalise(calibrated) * weight)
        return normalise(np.sum(values, axis=0))


def finish_head(
    classes: list[str], models: dict[str, Model], raw: dict[str, FloatArray], truth: Any, folds: Any
) -> tuple[TaskHead, FloatArray]:
    """Fit all calibration and blend parameters using OOF predictions inside fit days."""
    from scipy.optimize import minimize
    from sklearn.metrics import log_loss

    calibrated: list[FloatArray] = []
    calibrators = {}
    for name in models:
        columns, fitted = [], []
        for index in range(len(classes)):
            cross, cal = cross_calibrate(raw[name][:, index], (truth == index).astype(int), folds)
            columns.append(cross)
            fitted.append(cal)
        calibrated.append(normalise(np.column_stack(columns)))
        calibrators[name] = fitted
    initial = np.full(len(models), 1 / len(models))
    if len(classes) > 1 and len(models) > 1:
        result = minimize(
            lambda w: log_loss(
                truth, normalise(np.einsum("m,mnc->nc", w, calibrated)), labels=np.arange(len(classes))
            ),
            initial,
            method="SLSQP",
            bounds=[(0, 1)] * len(models),
            constraints={"type": "eq", "fun": lambda w: w.sum() - 1},
        )
        if not result.success:
            raise RuntimeError(f"Task blend optimisation failed: {result.message}")
        initial = np.maximum(result.x, 0)
        initial /= initial.sum()
    head = TaskHead(classes, models, calibrators, dict(zip(models, initial.tolist(), strict=True)))
    return head, normalise(np.einsum("m,mnc->nc", initial, calibrated))
