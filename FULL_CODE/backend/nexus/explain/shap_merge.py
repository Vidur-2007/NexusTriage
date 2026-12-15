"""Native per-model SHAP on raw margins; no false additivity claim for calibrated probability blends."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from scipy import sparse

from nexus.config import Settings
from nexus.contracts import ShapItem
from nexus.ml.artifacts import Bundle
from nexus.ml.features import FeatureFrame
from nexus.ml.tasks import prepare
from nexus.text.normalise import normalise_with_offsets


@dataclass
class Contributions:
    names: list[str]
    values: Any
    base: Any
    margin: Any


def native(bundle: Bundle, name: str, frame: FeatureFrame) -> Contributions:
    """Tree/linear/EBM contributions sum to that model's raw margin, before calibration."""
    model: Any
    if name == "stacker":
        from nexus.ml.stacking import meta_features

        matrix = meta_features(bundle.probabilities(frame, bundle.stacker_names), frame)
        model = bundle.stacker
        names = [f"{n} calibrated probability" for n in bundle.stacker_names] + [
            "usable vitals",
            "any lexicon evidence",
            "model disagreement",
        ]
        return Contributions(
            names,
            matrix * model.coef_[0],
            np.full(len(matrix), model.intercept_[0]),
            model.decision_function(matrix),
        )
    adapter = bundle.models[name]
    model = getattr(adapter, "estimator", adapter)
    inputs = prepare(frame, bundle.encoder, bundle.cat_columns)
    matrix = inputs[name]
    if name == "catboost":
        from catboost import Pool

        pool = Pool(
            matrix,
            cat_features=model.get_cat_feature_indices(),
            text_features=model.get_text_feature_indices(),
        )
        values = np.asarray(model.get_feature_importance(pool, type="ShapValues"), dtype=float)
        return Contributions(
            list(matrix.columns),
            values[:, :-1],
            values[:, -1],
            np.asarray(model.predict(pool, prediction_type="RawFormulaVal"), dtype=float),
        )
    if name in ("lightgbm", "cost_weighted_lightgbm"):
        values = model.booster_.predict(matrix, pred_contrib=True)
        dense = values.toarray() if sparse.issparse(values) else np.asarray(values)
        return Contributions(
            bundle.encoder.names(),
            dense[:, :-1],
            dense[:, -1],
            np.asarray(model.booster_.predict(matrix, raw_score=True)),
        )
    if name == "xgboost":
        from xgboost import DMatrix

        data = DMatrix(matrix)
        values = np.asarray(model.get_booster().predict(data, pred_contribs=True), dtype=float)
        return Contributions(
            bundle.encoder.names(dense=True, text=True),
            values[:, :-1],
            values[:, -1],
            np.asarray(model.get_booster().predict(data, output_margin=True), dtype=float),
        )
    if name == "ebm":
        values = np.asarray(model.eval_terms(matrix), dtype=float)
        names = [bundle.encoder.names(dense=True)[indices[0]] for indices in model.term_features_]
        return Contributions(
            names,
            values,
            np.full(len(frame.table), float(np.asarray(model.intercept_).ravel()[0])),
            np.asarray(model.decision_function(matrix), dtype=float),
        )
    if name == "logreg":
        values = matrix.multiply(model.coef_[0]).toarray()
        return Contributions(
            bundle.encoder.names(),
            values,
            np.full(len(frame.table), float(model.intercept_[0])),
            np.asarray(model.decision_function(matrix), dtype=float),
        )
    raise ValueError(f"Native contributions unavailable for {name}")


def _label(name: str, frame: FeatureFrame, cfg: Settings) -> tuple[str, tuple[int, int] | None]:
    text = frame.analyses[0]
    if name.startswith(("char:", "word:")):
        term = name.split(":", 1)[1]
        normalised, offsets = normalise_with_offsets(text.original, cfg)
        start = normalised.find(term)
        if start >= 0 and offsets and start + len(term) <= len(offsets):
            span = (offsets[start], offsets[start + len(term) - 1] + 1)
            return f"complaint phrase '{text.original[span[0] : span[1]]}'", span
        return f"text feature '{term}'", None
    if name == "complaint":
        return "overall complaint text", (0, len(text.original)) if text.original else None
    if name == "history" or name.startswith("history:"):
        return "recorded conditions and medicines" if name == "history" else name.replace(
            "history:", "history phrase: "
        ), None
    if name.startswith("text_svd_"):
        return "overall complaint text component " + name.rsplit("_", 1)[1], None
    if name in frame.table.columns:
        value = frame.table.iloc[0][name]
        title = name.replace("_", " ")
        if name.startswith(("flag_RF_", "candidate_RF_")):
            return f"{title}: {'detected' if pd.notna(value) and value else 'not detected'}", None
        if pd.isna(value):
            return f"no usable {title} recorded", None
        return f"{title}: {value}", None
    return name.replace("_", " ").replace("=", ": "), None


def top_items(
    bundle: Bundle, frame: FeatureFrame, weights: dict[str, float], cfg: Settings
) -> tuple[list[ShapItem], str]:
    """Use one identified component's exact SHAP, rather than inventing SHAP for nonlinear calibration."""
    available = [
        name for name in weights if (name in bundle.models or name == "stacker") and weights[name] > 0
    ]
    if not available:
        return [], "No active trained model"
    name = max(available, key=lambda n: weights[n])
    values = native(bundle, name, frame)
    row = np.asarray(values.values[0])
    indices = np.argsort(-np.abs(row))[:3]
    items = []
    for index in indices:
        if abs(row[index]) < 1e-12:
            continue
        label, span = _label(values.names[index], frame, cfg)
        items.append(ShapItem(feature=f"{name}: {label}", value=float(row[index]), span=span))
    return items, f"{name} raw log-odds contributions; calibration/blending are separate"
