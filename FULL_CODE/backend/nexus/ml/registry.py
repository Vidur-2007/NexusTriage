"""Config-controlled emergency model registry (Part B spec, model zoo)."""

from __future__ import annotations

import inspect
from typing import Any, Protocol

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from nexus.ml.features import FeatureFrame

FloatArray = NDArray[np.float64]


class Model(Protocol):
    """Common estimator surface; model-specific input preparation is handled outside."""

    classes_: Any
    name: str

    def fit(self, X: Any, y: Any) -> Any: ...  # noqa: N803
    def predict_proba(self, X: Any) -> Any: ...  # noqa: N803
    def explain(self, X: Any) -> Any: ...  # noqa: N803


def enabled_names(options: dict[str, Any]) -> list[str]:
    """Reject unknown enabled models instead of silently pretending they were trained."""
    names = [name for name, item in options.get("models", {}).items() if item.get("enabled", False)]
    unknown = set(names) - {
        "logreg",
        "lightgbm",
        "catboost",
        "xgboost",
        "ebm",
        "arrival_prior",
        "cost_weighted_lightgbm",
    }
    if unknown:
        raise ValueError(f"Unsupported enabled models: {sorted(unknown)}")
    if not names:
        raise ValueError("Enable at least one model in config/models.yaml")
    return names


def create(name: str, options: dict[str, Any]) -> Any:
    """Construct the native learner; the named Estimator adapter supplies the Model protocol."""
    params = {k: v for k, v in options["models"][name].items() if k != "enabled"}
    seed, threads = int(options.get("seed", 42)), int(options.get("threads", 4))
    if name == "arrival_prior":
        from nexus.ml.zoo.arrival import ArrivalPrior

        return ArrivalPrior()
    if name == "logreg":
        from sklearn.linear_model import LogisticRegression

        if "C" in params and "alpha" in inspect.signature(LogisticRegression).parameters:
            params["alpha"] = 1 / params.pop("C")
        return LogisticRegression(random_state=seed, **params)
    if name in ("lightgbm", "cost_weighted_lightgbm"):
        # cost_weighted_lightgbm: same learner, fitted with missed-emergency sample weights (fitting.py)
        from lightgbm import LGBMClassifier

        return LGBMClassifier(random_state=seed, n_jobs=threads, verbosity=-1, **params)
    if name == "catboost":
        from catboost import CatBoostClassifier

        model = CatBoostClassifier(
            random_seed=seed,
            thread_count=threads,
            verbose=False,
            allow_writing_files=False,
            text_features=["complaint", "history"],
            **params,
        )
        return model
    if name == "xgboost":
        from xgboost import XGBClassifier

        return XGBClassifier(tree_method="hist", random_state=seed, n_jobs=threads, **params)
    if name == "ebm":
        from interpret.glassbox import ExplainableBoostingClassifier

        return ExplainableBoostingClassifier(random_state=seed, n_jobs=threads, **params)
    raise ValueError(f"Unknown model: {name}")


def cat_frame(frame: FeatureFrame, columns: list[str] | None = None) -> pd.DataFrame:
    """Preserve native complaint text, categorical values and explicit missingness states."""
    table = frame.table if columns is None else frame.table.reindex(columns=columns)
    text = [col for col in table if table[col].dtype == object or pd.api.types.is_string_dtype(table[col])]
    numbers = [col for col in table if col not in set(text)]
    # One block operation per kind instead of one per column (about 100 columns per request).
    parts = [
        table[numbers].astype(float).fillna(-999.0),
        table[text].fillna("unknown").astype(str),
    ]
    return pd.concat(parts, axis=1)[list(table.columns)]


def emergency_probability(model: Model, matrix: Any) -> FloatArray:
    """Extract the emergency class explicitly; class ordering must never be assumed."""
    classes = list(model.classes_)
    values = np.asarray(model.predict_proba(matrix), dtype=float)
    if 1 not in classes:
        return np.zeros(len(values), dtype=float)
    return np.asarray(values[:, classes.index(1)], dtype=float)
