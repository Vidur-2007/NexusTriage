"""Native per-model SHAP on raw margins; no false additivity claim for calibrated probability blends."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
from scipy import sparse

from nexus.config import Settings
from nexus.contracts import ShapItem
from nexus.ml.artifacts import Bundle
from nexus.ml.features import FeatureEncoder, FeatureFrame
from nexus.ml.tasks import prepare
from nexus.text.normalise import normalise_with_offsets


@dataclass
class Contributions:
    names: list[str]
    values: Any
    base: Any
    margin: Any


@lru_cache(maxsize=8)
def _names(encoder: FeatureEncoder, dense: bool, text: bool) -> tuple[str, ...]:
    """Feature names of a loaded (frozen) encoder; rebuilding them costs ~100 ms per request."""
    return tuple(encoder.names(dense=dense, text=text))


def native(
    bundle: Bundle, name: str, frame: FeatureFrame, inputs: Mapping[str, Any] | None = None
) -> Contributions:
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
    inputs = inputs if inputs is not None else prepare(frame, bundle.encoder, bundle.cat_columns)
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
            list(_names(bundle.encoder, False, False)),
            dense[:, :-1],
            dense[:, -1],
            np.asarray(model.booster_.predict(matrix, raw_score=True)),
        )
    if name == "xgboost":
        from xgboost import DMatrix

        data = DMatrix(matrix)
        values = np.asarray(model.get_booster().predict(data, pred_contribs=True), dtype=float)
        return Contributions(
            list(_names(bundle.encoder, True, True)),
            values[:, :-1],
            values[:, -1],
            np.asarray(model.get_booster().predict(data, output_margin=True), dtype=float),
        )
    if name == "ebm":
        values = np.asarray(model.eval_terms(matrix), dtype=float)
        dense_names = _names(bundle.encoder, True, False)
        names = [dense_names[indices[0]] for indices in model.term_features_]
        return Contributions(
            names,
            values,
            np.full(len(frame.table), float(np.asarray(model.intercept_).ravel()[0])),
            np.asarray(model.decision_function(matrix), dtype=float),
        )
    if name == "logreg":
        values = matrix.multiply(model.coef_[0]).toarray()
        return Contributions(
            list(_names(bundle.encoder, False, False)),
            values,
            np.full(len(frame.table), float(model.intercept_[0])),
            np.asarray(model.decision_function(matrix), dtype=float),
        )
    if hasattr(model, "explain") and hasattr(matrix, "columns"):
        values = np.asarray(model.explain(matrix), dtype=float)
        zeros = np.zeros(len(frame.table))
        return Contributions(list(matrix.columns), values, zeros, values.sum(axis=1))
    raise ValueError(f"Native contributions unavailable for {name}")


VITALS = {
    "bp_systolic": ("systolic BP", " mmHg"),
    "bp_diastolic": ("diastolic BP", " mmHg"),
    "pulse_bpm": ("pulse", " bpm"),
    "temp_c": ("temperature", " °C"),
    "spo2_pct": ("SpO2", "%"),
}
CONTEXT = {
    "diabetic": "diabetic",
    "on_insulin_or_sulfonylurea": "on insulin or a sulfonylurea",
    "hypertensive": "hypertensive",
    "asthma_copd": "asthma/COPD",
    "on_chemotherapy": "on chemotherapy",
    "pregnant": "pregnant",
    "postpartum": "postpartum",
    "heat_exposure": "heat exposure",
}
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def _count(value: Any, one: str, many: str, none: str) -> str:
    n = int(value)
    return none if n == 0 else f"{n} {one if n == 1 else many}"


def _plain(name: str, value: Any) -> str | None:
    """Nurse-readable wording for one structured feature value (master spec: no jargon on screen)."""
    if name in VITALS:
        title, unit = VITALS[name]
        return f"no usable {title} recorded" if pd.isna(value) else f"{title} {float(value):g}{unit}"
    if name.endswith("_state") and name[: -len("_state")] in VITALS:
        return f"{VITALS[name[: -len('_state')]][0]} reading: {value}"
    if name.startswith("context_") and name[len("context_") :] in CONTEXT:
        label = CONTEXT[name[len("context_") :]]
        return label if pd.notna(value) and bool(value) else f"not {label}"
    if pd.isna(value):
        return None
    counts = {
        "flag_count": ("red-flag phrase matched", "red-flag phrases matched", "no red-flag phrase matched"),
        "candidate_count": (
            "possible red-flag phrase",
            "possible red-flag phrases",
            "no possible red-flag phrase",
        ),
        "level1_signs_count": (
            "Level-1 sign in complaint",
            "Level-1 signs in complaint",
            "no Level-1 sign in complaint",
        ),
        "danger_hits": ("danger-zone finding", "danger-zone findings", "no danger-zone findings"),
        "amber_hits": ("amber-zone vital", "amber-zone vitals", "no amber-zone vitals"),
        "usable_count": ("usable vital recorded", "usable vitals recorded", "no usable vitals recorded"),
        "negation_count": ("negated symptom", "negated symptoms", "no negated symptoms"),
    }
    if name in counts:
        return _count(value, *counts[name])
    if name == "max_allowed_level":
        level = int(value)
        return "no safety-rule floor" if level >= 5 else f"safety rules require Level {level} or more urgent"
    if name == "arrival_mode":
        modes = {"walk-in": "walked in", "ambulance-referred": "brought by ambulance (referred)"}
        return modes.get(str(value), str(value))
    if name == "age":
        return f"age {float(value):g} years"
    if name == "fever_days":
        return f"fever for {float(value):g} day(s)"
    if name == "language":
        return "complaint language not recognised" if value == "unknown" else f"complaint language: {value}"
    if name == "complaint_category":
        return f"complaint type: {value}"
    if name == "resource_estimate":
        return f"expected resources: {value}"
    if name == "context_age_band":
        return f"age band {value}"
    if name == "hour":
        return f"arrived around {int(value):02d}:00"
    if name == "weekday":
        return f"arrived on a {WEEKDAYS[int(value) % 7]}"
    if name == "is_sunday_session":
        return "Sunday session" if bool(value) else "weekday session"
    if name == "pregnant":
        return f"pregnancy recorded as {value}"
    if name == "sex":
        return f"sex {value}"
    return None


def _label(name: str, frame: FeatureFrame, cfg: Settings) -> tuple[str, tuple[int, int] | None]:
    text = frame.analyses[0]
    if name.startswith(("char:", "word:")):
        term = name.split(":", 1)[1]
        normalised, offsets = normalise_with_offsets(text.original, cfg)
        start = normalised.find(term)
        # Short character fragments ("an", "d ") would highlight meaningless letters; keep words only.
        if len(term.strip()) >= 4 and start >= 0 and offsets and start + len(term) <= len(offsets):
            span = (offsets[start], offsets[start + len(term) - 1] + 1)
            return f"words '{text.original[span[0] : span[1]]}'", span
        return f"letters '{term.strip()}' in the complaint", None
    if name == "complaint":
        return "overall complaint text", (0, len(text.original)) if text.original else None
    if name == "history" or name.startswith("history:"):
        return "recorded conditions and medicines" if name == "history" else name.replace(
            "history:", "conditions/medicines mention "
        ), None
    if name.startswith("text_svd_"):
        return "overall meaning of the complaint", None
    if name in frame.table.columns:
        value = frame.table.iloc[0][name]
        if name.startswith(("flag_RF_", "candidate_RF_")):
            code = name.split("_", 1)[1]
            kind = "red flag" if name.startswith("flag_") else "possible red flag"
            return f"{kind} {code} {'detected' if pd.notna(value) and value else 'not detected'}", None
        plain = _plain(name, value)
        if plain is not None:
            return plain, None
        title = name.replace("_", " ")
        return (f"no usable {title} recorded" if pd.isna(value) else f"{title}: {value}"), None
    if "=" in name:
        column, value = name.split("=", 1)
        plain = _plain(column, value)
        if plain is not None:
            return plain, None
    return name.replace("_", " ").replace("=", ": "), None


def top_items(
    bundle: Bundle, frame: FeatureFrame, weights: dict[str, float], cfg: Settings
) -> tuple[list[ShapItem], str]:
    """Blend-weighted sum of each active model's native log-odds contributions (Part B spec, shap_merge).

    Contributions from different feature spaces are merged by their nurse-readable label, so
    "SpO2 87%" from LightGBM and from CatBoost add up as one line.
    """
    active = {
        name: weight
        for name, weight in weights.items()
        if (name in bundle.models or name == "stacker") and weight > 0
    }
    if not active:
        return [], "No active trained model"
    total = sum(active.values())
    per_model_top = int(cfg.models.get("shap_candidates_per_model", 12))
    merged: dict[str, float] = {}
    spans: dict[str, tuple[int, int] | None] = {}
    inputs = prepare(frame, bundle.encoder, bundle.cat_columns)
    for name, weight in active.items():
        values = native(bundle, name, frame, inputs)
        row = np.asarray(values.values[0], dtype=float)
        for index in np.argsort(-np.abs(row))[:per_model_top]:
            if abs(row[index]) < 1e-12:
                continue
            label, span = _label(values.names[index], frame, cfg)
            merged[label] = merged.get(label, 0.0) + weight / total * float(row[index])
            spans.setdefault(label, span)
    ranked = sorted(merged.items(), key=lambda item: -abs(item[1]))[:3]
    items = [
        ShapItem(feature=label, value=value, span=spans[label])
        for label, value in ranked
        if abs(value) >= 1e-12
    ]
    scope = next(iter(active)) if len(active) == 1 else f"blend of {len(active)} models"
    return items, scope
