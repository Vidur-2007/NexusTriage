"""Fit-only explanation artifacts, reserved-day conformal calibration and measured Phase 3 reports."""

from __future__ import annotations

from typing import Any, cast

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, f1_score
from sklearn.neighbors import NearestNeighbors

from nexus.config import BACKEND_DIR, Settings
from nexus.ml.artifacts import Bundle, cached_features, write_json
from nexus.ml.conformal import Conformal, joint
from nexus.ml.evaluation import outcomes, score_results
from nexus.ml.fairness import fairness_report
from nexus.ml.model_card import write_card
from nexus.ml.registry import enabled_names
from nexus.ml.reports import reliability
from nexus.ml.tasks import aligned, normalise, prepare


def prepare_explanations(
    bundle: Bundle, train: pd.DataFrame, calibration: pd.DataFrame, cfg: Settings
) -> None:
    """No holdout visits enter the neighbor index or conformal quantile fit."""
    from nexus.ml import _outputs

    frame = cached_features(train, cfg)
    matrix = bundle.encoder.char.transform(frame.table.complaint)
    bundle.neighbors = NearestNeighbors(metric="cosine", algorithm="brute", n_jobs=1).fit(matrix)
    bundle.fit_samples = [
        {
            "visit_id": str(row.visit_id),
            "complaint": str(row.chief_complaint) if pd.notna(row.chief_complaint) else "",
            "level": int(cast(Any, row.triage_level)),
            "red_flags": [c for c in str(row.red_flags).split(";") if c],
        }
        for row in train.itertuples()
    ]
    if len(calibration):
        calibration_frame = cached_features(calibration, cfg)
        output = _outputs(calibration_frame, bundle, cfg)
        emergency = np.array([o.p_emergency for o in output])
        severity = np.array([[o.p_level_given_non_emergency[k] for k in ("3", "4", "5")] for o in output])
        truth = np.where(
            calibration.triage_level.to_numpy(dtype=int) <= 2,
            0,
            calibration.triage_level.to_numpy(dtype=int) - 2,
        )
        bundle.conformal = Conformal(float(cfg.models.get("conformal_alpha", 0.1))).fit(
            joint(emergency, severity, ["3", "4", "5"]), truth
        )
        bundle.conformal_records = {
            "rows": len(calibration),
            "days": sorted(str(d) for d in pd.to_datetime(calibration.arrival_ts).dt.date.unique()),
        }


def _task_report(bundle: Bundle, valid: pd.DataFrame, frame: Any) -> dict[str, Any]:
    inputs = prepare(frame, bundle.encoder, bundle.cat_columns)
    report: dict[str, Any] = {}
    for name in ("severity", "department"):
        if name not in bundle.heads:
            continue
        head = bundle.heads[name]
        probabilities = head.predict(inputs)
        predicted = np.array(head.classes)[probabilities.argmax(axis=1)]
        mask = valid.triage_level.ge(3).to_numpy()
        if name == "department":
            mask = mask & valid.assessable.eq(1).to_numpy()
        truth = (
            valid.triage_level.astype(str).to_numpy() if name == "severity" else valid.department.to_numpy()
        )
        item = {
            "n": int(mask.sum()),
            "accuracy": float(accuracy_score(truth[mask], predicted[mask])),
            "macro_f1": float(f1_score(truth[mask], predicted[mask], average="macro", zero_division=0)),
            "weights": head.weights,
        }
        if name == "severity":
            t, p = truth[mask].astype(int), predicted[mask].astype(int)
            item["mean_level_cost"] = float(np.where(p > t, 2 * (p - t), np.minimum(t - p, 4)).mean())
        per_model = {}
        for model_name, learner in head.models.items():
            raw = aligned(learner, inputs[model_name], len(head.classes))
            calibrated = normalise(
                np.column_stack([c.predict(raw[:, i]) for i, c in enumerate(head.calibrators[model_name])])
            )
            labels = np.array(head.classes)[calibrated.argmax(axis=1)]
            metrics: dict[str, Any] = {
                "accuracy": float(accuracy_score(truth[mask], labels[mask])),
                "macro_f1": float(f1_score(truth[mask], labels[mask], average="macro", zero_division=0)),
                "calibration": {
                    label: reliability((truth[mask] == label).astype(int), calibrated[mask, i])
                    for i, label in enumerate(head.classes)
                },
            }
            if name == "severity":
                t, p = truth[mask].astype(int), labels[mask].astype(int)
                metrics["mean_level_cost"] = float(np.where(p > t, 2 * (p - t), np.minimum(t - p, 4)).mean())
            per_model[model_name] = metrics
        item["per_model"] = per_model
        report[name] = item
    return report


def _conformal_report(bundle: Bundle, output: Any, valid: pd.DataFrame) -> dict[str, Any]:
    if bundle.conformal is None:
        return {"available": False}
    probabilities = joint(
        np.array([o.p_emergency for o in output]),
        np.array([[o.p_level_given_non_emergency[k] for k in ("3", "4", "5")] for o in output]),
        ["3", "4", "5"],
    )
    sets = bundle.conformal.sets(probabilities)
    truth = ["1/2" if int(k) <= 2 else str(k) for k in valid.triage_level]
    dates = pd.to_datetime(valid.arrival_ts).dt.date.astype(str)
    evaluation = ~dates.isin(bundle.conformal_records["days"]).to_numpy()
    coverage = np.array([t in s for t, s in zip(truth, sets, strict=True)])
    sizes = np.array([len(s) for s in sets])
    if not evaluation.any():
        raise ValueError("Conformal coverage needs evaluation visits outside the calibration days")
    return {
        "available": True,
        "alpha": bundle.conformal.alpha,
        "threshold": bundle.conformal.threshold,
        "coverage": float(coverage[evaluation].mean()),
        "avg_set_size": float(sizes[evaluation].mean()),
        "n_evaluation": int(evaluation.sum()),
        "evaluation_days": sorted(dates[evaluation].unique().tolist()),
        "calibration": bundle.conformal_records,
        "note": "Calibration dates are after C's lexicon-mining period and are excluded from Part B model/threshold selection. Coverage excludes calibration dates. Temporal exchangeability is unproven; this is development evidence, not a clinical guarantee.",
    }


def _shape_reports(bundle: Bundle, fit: Any, valid: Any) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    names = bundle.encoder.names(dense=True)
    dense = bundle.encoder.dense(fit)
    sample = np.arange(min(200, len(fit.table)))
    fields = ("spo2_pct", "pulse_bpm", "age", "temp_c")
    ebm = getattr(bundle.models.get("ebm"), "estimator", None)
    shapes = []
    pdp = []
    sparse_matrix = bundle.encoder.transform(fit.take(sample))
    sparse_names = bundle.encoder.names()
    structured_offset = len(sparse_names) - len(names)
    for field in fields:
        if field not in names:
            continue
        index = names.index(field)
        observed = dense[:, index]
        observed = observed[observed > 0] if field != "age" else observed
        if not len(observed):
            continue
        grid = np.unique(np.quantile(observed, np.linspace(0.02, 0.98, 12)))
        if ebm is not None:
            baseline = np.tile(np.median(dense, axis=0), (len(grid), 1))
            baseline[:, index] = grid
            term = next(
                (i for i, features in enumerate(ebm.term_features_) if tuple(features) == (index,)), None
            )
            if term is not None:
                shapes.append(
                    {
                        "feature": field,
                        "x": grid.tolist(),
                        "y": np.asarray(ebm.eval_terms(baseline))[:, term].tolist(),
                    }
                )
        if "lightgbm" in bundle.models:
            learner = bundle.models["lightgbm"]
            probabilities = []
            for value in grid:
                changed = sparse_matrix.tolil(copy=True)
                changed[:, structured_offset + index] = value / bundle.encoder.scaler.scale_[index]
                probabilities.append(float(np.asarray(learner.predict_proba(changed.tocsr()))[:, 1].mean()))
            pdp.append({"feature": field, "x": grid.tolist(), "y": probabilities})
    return {"shapes": shapes, "scope": "EBM native additive raw-log-odds terms, on structured features"}, pdp


def _shap_summary(bundle: Bundle, frame: Any, cfg: Settings) -> list[dict[str, Any]]:
    from nexus.explain.shap_merge import native

    weights = cfg.models.get("blend_weights") or bundle.weights
    name = (
        "stacker" if cfg.models.get("blend_method") == "stacking" else max(weights, key=lambda n: weights[n])
    )
    contributions = native(bundle, name, frame.take(np.arange(min(32, len(frame.table)))))
    means = np.mean(np.abs(contributions.values), axis=0)
    return [
        {
            "feature": f"{name}: {contributions.names[i]}",
            "mean_abs": float(means[i]),
            "scope": "Native component raw log-odds; not SHAP of a calibrated probability mixture",
        }
        for i in np.argsort(-means)[:12]
    ]


def complete_reports(
    bundle: Bundle,
    train: pd.DataFrame,
    calibration: pd.DataFrame,
    valid: pd.DataFrame,
    cfg: Settings,
    manifest: dict[str, Any],
    report: dict[str, Any],
    comparison: Any,
) -> None:
    """Populate actual metrics, model-card evidence and D's already-defined manifest fields."""
    from nexus.explain.surrogate import surrogate_report
    from nexus.ml import _outputs

    fit, frame = cached_features(train, cfg), cached_features(valid, cfg)
    output = _outputs(frame, bundle, cfg)
    results = outcomes(valid, frame, output, cfg)
    score = score_results(results, valid)
    fairness = fairness_report(results, valid, frame)
    report.update(
        tasks=_task_report(bundle, valid, frame),
        conformal=_conformal_report(bundle, output, valid),
        official_full_pipeline=score,
    )
    report["flag_models"] = {
        name.split(":", 1)[1]: {
            "weights": head.weights,
            "threshold": cfg.models["flag_thresholds"].get(name.split(":", 1)[1]),
        }
        for name, head in bundle.heads.items()
        if name.startswith("flag:")
    }
    report["baseline_comparison"] = {
        "primary": 0.702954,
        "recall": 0.953488,
        "missed_emergencies": 10,
        "additional_misses": score["n_missed_emergencies"] - 10,
    }
    report["selection_recall_requirement_met"] = score["emergency_recall"] >= float(
        cfg.models.get("min_selection_recall", 0.90)
    )
    manifest["comparison"] = [{k: v for k, v in r.items() if k != "score"} for r in comparison]
    manifest["holdout_metrics"] = score
    manifest["conformal"] = report["conformal"]
    manifest["surrogate"] = surrogate_report(bundle, fit, frame, cfg)
    manifest["ebm"], manifest["pdp"] = _shape_reports(bundle, fit, frame)
    manifest["shap_summary"] = _shap_summary(bundle, frame, cfg)
    from nexus.decide import choose

    names = enabled_names(cfg.models)
    emergency_indices = np.flatnonzero(valid.true_emergency.to_numpy(dtype=int))
    component_recalls: dict[str, float | None] = dict.fromkeys(names)
    if len(emergency_indices):
        probabilities = bundle.probabilities(frame.take(emergency_indices), names)
        for col, name in enumerate(names):
            caught = 0
            for row, index in enumerate(emergency_indices):
                case = results[int(index)]
                model = case.model.model_copy(update={"p_emergency": float(probabilities[row, col])})
                caught += choose(case.rule_floor, model, case.gate, cfg).level in (1, 2, "ABSTAIN")
            component_recalls[name] = caught / len(emergency_indices)
    for model in manifest["models"]:
        metrics = report["emergency"]["per_model"][model["name"]]
        model["holdout"] = {
            "ap": metrics["average_precision"],
            "brier": metrics["brier"],
            "recall": component_recalls[model["name"]],
            "recall_definition": "Full reporting-week pipeline recall using this emergency component, with the same rules and task heads",
        }
    method = cfg.models.get("blend_method", "weighted_average")
    if method == "safety_max":
        for model in manifest["models"]:
            model["weight"] = 1.0
            model["weight_role"] = "Eligible for the probability maximum; not an additive weight"
    if method == "stacking":
        for model in manifest["models"]:
            model["weight"] = 0.0
        blend = report["emergency"]["blend"]
        manifest["models"].append(
            {
                "name": "stacker",
                "task": "emergency",
                "weight": 1.0,
                "holdout": {
                    "ap": blend["average_precision"],
                    "brier": blend["brier"],
                    "recall": score["emergency_recall"],
                },
            }
        )
    manifest["weight_semantics"] = {
        "weighted_average": "Nonnegative mixture weights",
        "safety_max": "Per-model markers identify eligibility for max; request-level votes identify its actual maximizer",
        "stacking": "Base probabilities feed the stacker; its meta-feature coefficients are not constant probability-mixture weights",
    }[method]
    report["missed_emergencies"] = [
        {
            "visit_id": r.visit_id,
            "complaint": r.text.original,
            "arrival_mode": str(valid.iloc[i].arrival_mode),
            "usable_vitals": r.vitals.usable_count,
            "p_emergency": r.model.p_emergency,
            "level": r.level,
            "rule_floor": r.rule_floor.max_allowed_level,
            "reason": r.decision.reason,
        }
        for i, r in enumerate(results)
        if int(valid.iloc[i].true_emergency) and r.level not in (1, 2, "ABSTAIN")
    ]
    for name, payload in {
        "fairness": fairness,
        "conformal": report["conformal"],
        "surrogate": manifest["surrogate"],
        "ebm": manifest["ebm"],
        "pdp": manifest["pdp"],
    }.items():
        write_json(
            BACKEND_DIR / "reports" / f"{name}.json",
            dict(version=bundle.version, **payload)
            if isinstance(payload, dict)
            else {"version": bundle.version, "curves": payload},
        )
    write_json(
        BACKEND_DIR / "reports" / "missed_emergencies.json",
        {"version": bundle.version, "visits": report["missed_emergencies"]},
    )
    write_json(BACKEND_DIR / "reports" / "validation.json", report)
    write_card(manifest, report, fairness)
