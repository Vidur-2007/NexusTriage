"""Choose a trained candidate by the official full-pipeline development score (Part B)."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from nexus.config import Settings
from nexus.ml.artifacts import Bundle
from nexus.ml.evaluation import outcomes, score_results, tune_flags
from nexus.ml.features import FeatureFrame
from nexus.ml.registry import emergency_probability, enabled_names
from nexus.ml.reports import emergency_metrics
from nexus.ml.stacking import meta_features
from nexus.ml.tasks import prepare


def select(
    bundle: Bundle, valid: pd.DataFrame, frame: FeatureFrame, cfg: Settings
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Holdout selection is reported as development, never independent test validation."""
    from nexus.ml import _outputs, train

    if getattr(train, "DRIVER_SCHEMA", 0) < 2:
        raise RuntimeError(
            "Base models saved. Resume with python -m nexus.ml.train --resume <checkpoint> to apply the corrected independent calibration split."
        )

    names = enabled_names(cfg.models)
    inputs = prepare(frame, bundle.encoder, bundle.cat_columns)
    values = bundle.probabilities(frame, names, inputs)
    weights = np.array([bundle.weights[n] for n in names])
    base_options = dict(cfg.models, blend_method="weighted_average")
    base_options.pop("blend_weights", None)
    base_cfg = cfg.model_copy(update={"models": base_options})
    base = _outputs(frame, bundle, base_cfg)
    candidates: dict[str, Any] = {
        "weighted_average": values @ weights,
        "stacking": emergency_probability(
            bundle.stacker, meta_features(values[:, [names.index(n) for n in bundle.stacker_names]], frame)
        ),
        "safety_max": values.max(axis=1),
    }
    candidates.update({n: values[:, i] for i, n in enumerate(names)})
    if "cost_weighted_lightgbm" in bundle.models:
        candidates["cost_weighted_lightgbm"] = bundle.probabilities(
            frame, ["cost_weighted_lightgbm"], inputs
        )[:, 0]
    rows = []
    for name, probabilities in candidates.items():
        output = [
            model.model_copy(update={"p_emergency": float(p)})
            for model, p in zip(base, probabilities, strict=True)
        ]
        initial = outcomes(valid, frame, output, base_cfg)
        thresholds = tune_flags(initial, valid, base_cfg)
        candidate_options = dict(base_options, flag_thresholds=thresholds)
        candidate_cfg = cfg.model_copy(update={"models": candidate_options})
        score = score_results(outcomes(valid, frame, output, candidate_cfg), valid)
        metrics = emergency_metrics(valid.true_emergency.to_numpy(dtype=int), probabilities)
        rows.append(
            {
                "method": name,
                "primary": score["primary_score"],
                "recall": score["emergency_recall"],
                "ap": metrics["average_precision"],
                "brier": metrics["brier"],
                "ece": metrics["ece"],
                "missed_emergencies": int(valid.true_emergency.sum())
                - round(score["emergency_recall"] * valid.true_emergency.sum()),
                "abstain_rate": score["n_abstain"] / score["n_scored"],
                "n_scored": score["n_scored"],
                "period": f"{str(valid.arrival_ts.min())[:10]} to {str(valid.arrival_ts.max())[:10]}",
                "score": score,
                "eligible": name != "cost_weighted_lightgbm" or name in names,
                "flag_thresholds": thresholds,
            }
        )
    minimum = float(cfg.models.get("min_selection_recall", 0.90))
    eligible = [r for r in rows if r["eligible"] and r["recall"] >= minimum]
    if eligible:
        chosen = max(eligible, key=lambda r: (r["primary"], r["recall"]))
    else:
        chosen = max((r for r in rows if r["eligible"]), key=lambda r: (r["recall"], r["primary"]))
    options = dict(cfg.models)
    options.pop("blend_weights", None)
    if chosen["method"] in names:
        options["blend_method"] = "weighted_average"
        options["blend_weights"] = {n: float(n == chosen["method"]) for n in names}
    else:
        options["blend_method"] = chosen["method"]
    options["selection_candidate"] = chosen["method"]
    options["flag_thresholds"] = chosen["flag_thresholds"]
    for row in rows:
        row["chosen"] = row["method"] == chosen["method"]
    return options, rows
