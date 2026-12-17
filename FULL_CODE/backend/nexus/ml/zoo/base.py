"""Align sparse multiclass labels before fitting third-party learners."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np


@dataclass
class Estimator:
    """One named learner; native SHAP uses ``estimator`` on its actual input representation."""

    name: str
    estimator: Any
    classes_: Any = field(default_factory=lambda: np.array([], dtype=int))

    def __getstate__(self) -> dict[str, Any]:
        """Use CatBoost's native CBM format; repeated private Python pickling can crash."""
        state = dict(self.__dict__)
        if self.name == "catboost" and hasattr(self.estimator, "save_model"):
            with tempfile.TemporaryDirectory(prefix="nexus-cbm-") as temporary:
                path = Path(temporary) / "model.cbm"
                self.estimator.save_model(str(path), format="cbm")
                state["native_cbm"] = path.read_bytes()
                state["estimator"] = None
        return state

    def __setstate__(self, state: dict[str, Any]) -> None:
        """Also accept the first-generation development checkpoint for migration."""
        payload = state.pop("native_cbm", None)
        self.__dict__.update(state)
        if payload is not None:
            from catboost import CatBoostClassifier

            with tempfile.TemporaryDirectory(prefix="nexus-cbm-") as temporary:
                path = Path(temporary) / "model.cbm"
                path.write_bytes(payload)
                self.estimator = CatBoostClassifier().load_model(str(path))

    def fit(self, X: Any, y: Any, **kwargs: Any) -> Estimator:  # noqa: N803
        self.classes_, encoded = np.unique(y, return_inverse=True)
        self.estimator.fit(X, encoded, **kwargs)
        return self

    def predict_proba(self, X: Any) -> Any:  # noqa: N803
        return self.estimator.predict_proba(X)

    def explain(self, X: Any) -> Any:  # noqa: N803
        """Native per-feature contributions on this model's raw-margin scale."""
        if self.name == "logreg":
            return X.multiply(self.estimator.coef_[0]).toarray()
        if self.name == "lightgbm":
            values = self.estimator.booster_.predict(X, pred_contrib=True)
            values = values.toarray() if hasattr(values, "toarray") else np.asarray(values)
            return values[:, :-1]
        if self.name == "catboost":
            from catboost import Pool

            data = Pool(
                X,
                cat_features=self.estimator.get_cat_feature_indices(),
                text_features=self.estimator.get_text_feature_indices(),
            )
            return np.asarray(self.estimator.get_feature_importance(data, type="ShapValues"))[:, :-1]
        if self.name == "xgboost":
            from xgboost import DMatrix

            return self.estimator.get_booster().predict(DMatrix(X), pred_contribs=True)[:, :-1]
        if self.name == "ebm":
            return self.estimator.eval_terms(X)
        if hasattr(self.estimator, "explain"):
            return self.estimator.explain(X)
        raise ValueError(f"No native explanation for {self.name}")
