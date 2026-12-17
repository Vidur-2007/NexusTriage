"""Day-grouped multi-task fitting and class alignment (Part B Phases 1–2)."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.model_selection import GroupKFold

from nexus.config import Settings
from nexus.ml.artifacts import Bundle, cached_features, feature_signature
from nexus.ml.blend import learn_weights
from nexus.ml.calibrate import cross_calibrate
from nexus.ml.features import FeatureEncoder, FeatureFrame
from nexus.ml.registry import Model, create, enabled_names
from nexus.ml.stacking import fit_stacker
from nexus.ml.tasks import TaskHead, aligned, finish_head, prepare
from nexus.ml.zoo.base import Estimator

log = logging.getLogger(__name__)


@dataclass
class Task:
    classes: list[str]
    truth: Any
    mask: Any
    names: list[str]


def _specs(train: pd.DataFrame, cfg: Settings) -> dict[str, Task]:
    names = enabled_names(cfg.models)
    count = len(train)
    level = train.triage_level.to_numpy(dtype=int)
    tasks = {
        "emergency": Task(
            ["0", "1"], train.true_emergency.to_numpy(dtype=int), np.ones(count, dtype=bool), names
        )
    }
    if not cfg.models.get("tasks_enabled", True):
        return tasks
    task_names = [n for n in names if n not in ("ebm", "arrival_prior", "cost_weighted_lightgbm")]
    tasks["severity"] = Task(["3", "4", "5"], np.maximum(level - 3, 0), level >= 3, task_names)
    departments = [d for d in cfg.departments.departments if d != cfg.departments.emergency_department]
    codes = {d: i for i, d in enumerate(departments)}
    tasks["department"] = Task(
        departments,
        train.department.map(codes).fillna(0).to_numpy(dtype=int),
        (level >= 3) & train.assessable.eq(1).to_numpy(),
        task_names,
    )
    flags = train.red_flags.fillna("").map(lambda value: set(str(value).split(";")))
    flag_names = [n for n in names if n in ("logreg", "lightgbm")]
    if not flag_names:
        raise ValueError("Red-flag training requires enabled logreg or lightgbm")
    for code in cfg.rules.red_flag_codes:
        truth = flags.map(lambda values, c=code: int(c in values)).to_numpy(dtype=int)
        if truth.sum() >= int(cfg.models.get("min_flag_positives", 10)):
            tasks[f"flag:{code}"] = Task(["0", "1"], truth, np.ones(count, dtype=bool), flag_names)
    if cfg.models.get("experiments", {}).get("cost_weighted", False):
        tasks["cost_weighted"] = Task(
            ["0", "1"], train.true_emergency.to_numpy(dtype=int), np.ones(count, dtype=bool), ["lightgbm"]
        )
    return tasks


def _cost(task: str, name: str, cfg: Settings) -> float | None:
    """Missed-emergency sample weight for the cost-weighted LightGBM (blend member or experiment)."""
    return cfg.costs.missed_emergency if task == "cost_weighted" or name == "cost_weighted_lightgbm" else None


def _save_oof(
    train: pd.DataFrame, task: Task, folds: Any, calibrated: Any, weights: Any, version: str, cfg: Settings
) -> None:
    """Keep the fit-period out-of-fold emergency probabilities (models/cache, never committed), so
    decision-layer changes can be judged on thousands of unseen-day visits instead of the holdout."""
    import joblib

    directory = cfg.resolved_models_dir / "cache"
    directory.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {
            "visit_id": train.visit_id.to_numpy(),
            "truth": task.truth,
            "fold": folds,
            "models": task.names,
            "calibrated": calibrated,
            "blend": calibrated @ np.asarray(weights, dtype=float),
        },
        directory / f"{version}-oof.joblib",
        compress=3,
    )


def _slice(matrix: Any, indices: Any) -> Any:
    return matrix.iloc[indices] if isinstance(matrix, pd.DataFrame) else matrix[indices]


def fit_estimator(
    name: str,
    inputs: Mapping[str, Any],
    indices: Any,
    truth: Any,
    options: dict[str, Any],
    *,
    cost: float | None = None,
) -> Estimator:
    """Single-class folds use an explicit dummy; all other learners preserve class identity."""
    values = _slice(inputs[name], indices)
    native: Any = create(name, options) if len(np.unique(truth)) > 1 else DummyClassifier(strategy="prior")
    model = Estimator(name, native)
    kwargs: dict[str, Any] = {}
    if name == "catboost" and not isinstance(native, DummyClassifier):
        kwargs["cat_features"] = [
            c
            for c in values
            if c not in ("complaint", "history")
            and (values[c].dtype == object or pd.api.types.is_string_dtype(values[c]))
        ]
    if cost is not None:
        kwargs["sample_weight"] = np.where(truth == 1, cost, 1.0)
    return model.fit(values, truth, **kwargs)


def _raw_oof(frame: FeatureFrame, tasks: dict[str, Task], groups: Any, cfg: Settings) -> tuple[Any, Any]:
    folds = min(int(cfg.models.get("folds", 5)), len(np.unique(groups)))
    if folds < 2:
        raise ValueError("Training needs at least two distinct days for grouped OOF")
    raw = {
        task: {n: np.empty((len(frame.table), len(s.classes))) for n in s.names} for task, s in tasks.items()
    }
    fold_ids = np.empty(len(frame.table), dtype=int)
    for fold, (fit, valid) in enumerate(GroupKFold(n_splits=folds).split(frame.table, groups=groups)):
        log.warning("Grouped fold %s/%s (%s fitting rows)", fold + 1, folds, len(fit))
        encoder = FeatureEncoder(cfg.models.get("features", {})).fit(frame.take(fit))
        inputs = prepare(frame, encoder, list(frame.table.columns))
        for task, spec in tasks.items():
            indices = fit[spec.mask[fit]]
            if not len(indices):
                raise ValueError(f"No fitting rows for {task} in fold {fold}")
            for name in spec.names:
                log.warning("  fitting %s / %s", task, name)
                model = fit_estimator(
                    name,
                    inputs,
                    indices,
                    spec.truth[indices],
                    cfg.models,
                    cost=_cost(task, name, cfg),
                )
                raw[task][name][valid] = aligned(model, _slice(inputs[name], valid), len(spec.classes))
        fold_ids[valid] = fold
    return raw, fold_ids


def fit_all(
    train: pd.DataFrame, cfg: Settings, *, version: str, fixed_weights: dict[str, float] | None = None
) -> tuple[Bundle, dict[str, Any]]:
    """Fit every task with fold-local vocabularies; calibration sees only its task's valid labels."""
    frame = cached_features(train, cfg)
    tasks = _specs(train, cfg)
    groups = pd.to_datetime(train.arrival_ts).dt.date.to_numpy()
    raw, folds = _raw_oof(frame, tasks, groups, cfg)
    encoder = FeatureEncoder(cfg.models.get("features", {})).fit(frame)
    inputs = prepare(frame, encoder, list(frame.table.columns))
    heads: dict[str, TaskHead] = {}
    emergency = tasks["emergency"]
    calibrated, calibrators, models = [], {}, {}
    for task, spec in tasks.items():
        indices = np.flatnonzero(spec.mask)
        fitted: dict[str, Model] = {
            n: fit_estimator(
                n,
                inputs,
                indices,
                spec.truth[indices],
                cfg.models,
                cost=_cost(task, n, cfg),
            )
            for n in spec.names
        }
        if task == "emergency":
            for name in spec.names:
                cross, calibrators[name] = cross_calibrate(raw[task][name][:, 1], spec.truth, folds)
                calibrated.append(cross)
            models = fitted
        elif task == "cost_weighted":
            _, calibrators["cost_weighted_lightgbm"] = cross_calibrate(
                raw[task]["lightgbm"][:, 1], spec.truth, folds
            )
            models["cost_weighted_lightgbm"] = fitted["lightgbm"]
        else:
            head, _ = finish_head(
                spec.classes,
                fitted,
                {n: raw[task][n][indices] for n in spec.names},
                spec.truth[indices],
                folds[indices],
            )
            heads[task] = head
    calibrated_array = np.column_stack(calibrated)
    weights = (
        np.asarray([fixed_weights[n] for n in emergency.names])
        if fixed_weights
        else learn_weights(calibrated_array, emergency.truth)
    )
    _save_oof(train, emergency, folds, calibrated_array, weights, version, cfg)
    counts = train.loc[train.triage_level.isin([3, 4, 5]), "triage_level"].value_counts()
    total = float(counts.sum())
    priors = {str(k): float(counts.get(k, 0) / total) if total else 1 / 3 for k in (3, 4, 5)}
    audit = {
        "folds": [
            {
                "fold": int(f),
                "validation_days": sorted(str(d) for d in np.unique(groups[folds == f])),
                "validation_rows": int((folds == f).sum()),
            }
            for f in np.unique(folds)
        ],
        "preprocessing": "Vocabulary, IDF, scaling and SVD refitted within every grouped fold",
        "calibration": "Fit-period OOF isotonic; cross-fitted calibration for learning blend weights",
        "task_positive_counts": {
            k: int(s.truth[s.mask].sum()) for k, s in tasks.items() if k.startswith("flag:")
        },
    }
    bundle = Bundle(
        version,
        encoder,
        models,
        calibrators,
        dict(zip(emergency.names, weights.tolist(), strict=True)),
        list(frame.table.columns),
        feature_signature(cfg),
        priors,
        heads=heads,
        stacker=fit_stacker(calibrated_array, frame, emergency.truth),
        stacker_names=emergency.names,
        audit=audit,
    )
    directory = cfg.resolved_models_dir / "cache"
    directory.mkdir(parents=True, exist_ok=True)
    from nexus.ml.artifacts import write_json

    write_json(directory / f"{version}-oof-audit.json", audit)
    return bundle, audit
