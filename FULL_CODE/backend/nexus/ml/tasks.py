"""Calibrated multiclass and per-code task heads (Part B Phase 2; primer Sections 4/5)."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any, ClassVar

import numpy as np

from nexus.ml.calibrate import Calibrator, cross_calibrate
from nexus.ml.features import FeatureEncoder, FeatureFrame
from nexus.ml.registry import FloatArray, Model, cat_frame


class PreparedInputs(Mapping[str, Any]):
    """Model inputs built on first use and shared: a request pays only for the models it reads.

    ``logreg``, ``lightgbm`` and ``cost_weighted_lightgbm`` share one sparse matrix; CatBoost, the
    XGBoost text SVD and EBM each build their own representation only when a model asks for it.
    """

    _KINDS: ClassVar[dict[str, str]] = {
        "logreg": "sparse",
        "lightgbm": "sparse",
        "cost_weighted_lightgbm": "sparse",
        "catboost": "catboost",
        "xgboost": "dense_text",
        "ebm": "dense",
        "arrival_prior": "arrival",
    }

    def __init__(self, frame: FeatureFrame, encoder: FeatureEncoder, columns: list[str]) -> None:
        self._frame, self._encoder, self._columns = frame, encoder, columns
        self._built: dict[str, Any] = {}

    def _build(self, kind: str) -> Any:
        if kind == "sparse":
            return self._encoder.transform(self._frame)
        if kind == "catboost":
            return cat_frame(self._frame, self._columns)
        if kind == "dense_text":
            return self._encoder.dense(self._frame, text=True)
        if kind == "dense":
            return self._encoder.dense(self._frame)
        return self._frame.table[["arrival_mode"]]

    def __getitem__(self, name: str) -> Any:
        kind = self._KINDS[name]
        if kind not in self._built:
            self._built[kind] = self._build(kind)
        return self._built[kind]

    def __iter__(self) -> Iterator[str]:
        return iter(self._KINDS)

    def __len__(self) -> int:
        return len(self._KINDS)


def prepare(frame: FeatureFrame, encoder: FeatureEncoder, columns: list[str]) -> PreparedInputs:
    """Prepare each representation at most once for all tasks, preserving fitted column order."""
    return PreparedInputs(frame, encoder, columns)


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

    def predict(self, inputs: Mapping[str, Any], active: set[str] | None = None) -> FloatArray:
        """Return a calibrated one-vs-rest, renormalised model average."""
        values = []
        names = [name for name in self.models if active is None or name in active]
        if not names:
            raise ValueError("No enabled models for this task head")
        total = sum(self.weights[name] for name in names)
        if total:
            # A zero-weight model adds exactly nothing to the average; skip its inference.
            names = [name for name in names if self.weights[name] > 0]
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
