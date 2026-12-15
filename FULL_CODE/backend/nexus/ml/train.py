"""Emergency training: day-grouped OOF, isotonic calibration and a learned blend.

Part B Phase 1. Later task models replace the explicitly labelled severity priors and
empty flag model. The time holdout never fits preprocessing, calibration or weights.
"""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime
from typing import Any

import numpy as np
import pandas as pd
import yaml
from sklearn.dummy import DummyClassifier
from sklearn.model_selection import GroupKFold

from nexus.config import BACKEND_DIR, Settings, get_settings
from nexus.ml.artifacts import Bundle, cached_features, feature_signature, publish, save_manifest, write_json
from nexus.ml.blend import learn_weights
from nexus.ml.calibrate import cross_calibrate
from nexus.ml.data import load_split
from nexus.ml.features import FeatureEncoder, FeatureFrame
from nexus.ml.registry import FloatArray, Model, cat_frame, create, emergency_probability, enabled_names
from nexus.ml.reports import emergency_metrics, reliability

log = logging.getLogger(__name__)


def _fit(name: str, frame: FeatureFrame, matrix: Any, truth: Any, options: dict[str, Any]) -> Model:
    model: Any = create(name, options) if len(np.unique(truth)) > 1 else DummyClassifier(strategy="prior")
    values = cat_frame(frame) if name == "catboost" else matrix
    if name == "catboost" and not isinstance(model, DummyClassifier):
        categories = [
            c
            for c in values
            if c not in ("complaint", "history")
            and (values[c].dtype == object or pd.api.types.is_string_dtype(values[c]))
        ]
        model.fit(values, truth, cat_features=categories)
    else:
        model.fit(values, truth)
    return model  # type: ignore[no-any-return]


def _oof(frame: FeatureFrame, truth: Any, groups: Any, options: dict[str, Any]) -> tuple[FloatArray, Any]:
    names = enabled_names(options)
    count = min(int(options.get("folds", 5)), len(np.unique(groups)))
    if count < 2:
        raise ValueError("Training needs at least two distinct days for grouped OOF")
    raw = np.empty((len(truth), len(names)), dtype=float)
    fold_ids = np.empty(len(truth), dtype=int)
    for fold, (fit, valid) in enumerate(GroupKFold(n_splits=count).split(frame.table, truth, groups)):
        log.warning("OOF fold %d/%d: %d fit, %d validation rows", fold + 1, count, len(fit), len(valid))
        training, validation = frame.take(fit), frame.take(valid)
        encoder = FeatureEncoder(options.get("features", {})).fit(training)
        fit_matrix, valid_matrix = encoder.transform(training), encoder.transform(validation)
        for column, name in enumerate(names):
            start = time.perf_counter()
            model = _fit(name, training, fit_matrix, truth[fit], options)
            values = (
                cat_frame(validation, list(training.table.columns)) if name == "catboost" else valid_matrix
            )
            raw[valid, column] = emergency_probability(model, values)
            log.warning("  %s finished in %.1fs", name, time.perf_counter() - start)
        fold_ids[valid] = fold
    return raw, fold_ids


def fit_bundle(
    train: pd.DataFrame, cfg: Settings, *, version: str, fixed_weights: dict[str, float] | None = None
) -> tuple[Bundle, dict[str, Any]]:
    """Fit a bundle and record OOF provenance for audits and meaningful fixture tests."""
    options = cfg.models
    names = enabled_names(options)
    frame = cached_features(train, cfg)
    truth = train["true_emergency"].to_numpy(dtype=int)
    groups = pd.to_datetime(train["arrival_ts"]).dt.date.to_numpy()
    raw, fold_ids = _oof(frame, truth, groups, options)
    calibrated = np.empty_like(raw)
    calibrators = {}
    for column, name in enumerate(names):
        calibrated[:, column], calibrators[name] = cross_calibrate(raw[:, column], truth, fold_ids)
    weights = (
        np.asarray([fixed_weights[n] for n in names], dtype=float)
        if fixed_weights is not None
        else learn_weights(calibrated, truth)
    )
    encoder = FeatureEncoder(options.get("features", {})).fit(frame)
    matrix = encoder.transform(frame)
    models = {name: _fit(name, frame, matrix, truth, options) for name in names}
    counts = train.loc[train["triage_level"].isin([3, 4, 5]), "triage_level"].value_counts()
    total = float(counts.sum())
    priors = {str(level): float(counts.get(level, 0) / total) if total else 1 / 3 for level in (3, 4, 5)}
    bundle = Bundle(
        version,
        encoder,
        models,
        calibrators,
        dict(zip(names, weights.tolist(), strict=True)),
        list(frame.table.columns),
        feature_signature(cfg),
        priors,
    )
    audit = {
        "folds": [
            {
                "fold": int(f),
                "validation_days": sorted(str(d) for d in np.unique(groups[fold_ids == f])),
                "validation_rows": int((fold_ids == f).sum()),
            }
            for f in np.unique(fold_ids)
        ],
        "calibration": "isotonic on fit-period grouped OOF; weights use cross-fitted calibration",
        "preprocessing": "vocabulary, IDF and scaling refitted inside each fold",
    }
    return bundle, audit


def _validation(bundle: Bundle, valid: pd.DataFrame, cfg: Settings) -> dict[str, Any]:
    frame = cached_features(valid, cfg)
    names = enabled_names(cfg.models)
    truth = valid["true_emergency"].to_numpy(dtype=int)
    blended, probabilities, _ = bundle.predict(
        frame, names, str(cfg.models.get("blend_method", "weighted_average")), cfg.models.get("blend_weights")
    )
    per_model = {name: emergency_metrics(truth, probabilities[:, i]) for i, name in enumerate(names)}
    calibration = {name: reliability(truth, probabilities[:, i]) for i, name in enumerate(names)}
    calibration["blend"] = reliability(truth, blended)
    write_json(
        BACKEND_DIR / "reports" / "calibration.json", {"version": bundle.version, "curves": calibration}
    )
    return {"per_model": per_model, "blend": emergency_metrics(truth, blended)}


def main(*, final: bool = False) -> int:
    """Train from configured data; final mode cannot produce an independent holdout score."""
    logging.basicConfig(level=logging.INFO)
    cfg = get_settings()
    start = time.perf_counter()
    selection = _final_selection(cfg) if final else None
    train, valid = load_split(cfg, final=final)
    version = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + ("-final" if final else "-holdout")
    bundle, audit = fit_bundle(
        train, cfg, version=version, fixed_weights=selection["weights"] if selection else None
    )
    active_weights = cfg.models.get("blend_weights") or bundle.weights
    manifest: dict[str, Any] = {
        "version": version,
        "trained": True,
        "stage": "phase-1-emergency",
        "blend_method": cfg.models.get("blend_method", "weighted_average"),
        "weights": active_weights,
        "oof_weights": bundle.weights,
        "models": [{"name": n, "weight": w, "task": "emergency"} for n, w in active_weights.items()],
        "feature_signature": bundle.signature,
        "config_hash": cfg.config_hash,
        "training_rows": len(train),
        "training_start": str(train["arrival_ts"].min()),
        "training_end": str(train["arrival_ts"].max()),
        "final": final,
        "task_status": {
            "emergency": "trained",
            "severity": "training priors",
            "department": "A+C routing",
            "red_flags": "A+C rules/lexicon",
        },
        "holdout_metrics": {},
        "options": cfg.models,
        "audit": audit,
    }
    if selection:
        manifest["selection_version"] = selection["version"]
        manifest["selection_holdout_metrics"] = selection["holdout_metrics"]
    report: dict[str, Any] = {
        "version": version,
        "final": final,
        "audit": audit,
        "task_status": manifest["task_status"],
    }
    if not final:
        report["emergency"] = _validation(bundle, valid, cfg)
    publish(bundle, manifest, cfg)
    if not final:
        from nexus.cli import main as cli_main

        cli_main(["run", "--split", "holdout", "--notes", f"Part B Phase 1 emergency ensemble {version}"])
        ladder = pd.read_csv(cfg.resolved_results_dir / "ladder.csv")
        run_id = str(ladder.iloc[-1]["run_id"])
        score = json.loads((cfg.resolved_results_dir / run_id / "score.json").read_text())
        report["official_full_pipeline"] = score
        manifest["holdout_metrics"] = score
        save_manifest(manifest, cfg)
    report["training_seconds"] = round(time.perf_counter() - start, 3)
    write_json(BACKEND_DIR / "reports" / ("final_training.json" if final else "validation.json"), report)
    log.warning("Training completed in %.1fs; version %s", time.perf_counter() - start, version)
    return 0


def _final_selection(cfg: Settings) -> dict[str, Any]:
    """Freeze validated model choices for the final refit instead of silently retuning them."""
    path = cfg.resolved_models_dir / "manifest.yaml"
    if not path.is_file():
        raise ValueError("Run holdout training and validation before --final")
    selected: dict[str, Any] = yaml.safe_load(path.read_text()) or {}
    if selected.get("final") or not selected.get("holdout_metrics"):
        raise ValueError("--final needs a validated holdout manifest; restore that manifest first")
    if selected.get("options") != cfg.models:
        raise ValueError("Model options changed since validation; validate them before --final")
    if set(selected.get("weights", {})) != set(enabled_names(cfg.models)):
        raise ValueError("Final refit model names must match the validated blend")
    return selected
