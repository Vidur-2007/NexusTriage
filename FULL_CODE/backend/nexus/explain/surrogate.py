"""Readable approximation of an emergency-probability alert, not a replacement safety policy."""

from __future__ import annotations

from typing import Any

import numpy as np
from sklearn.metrics import balanced_accuracy_score
from sklearn.tree import DecisionTreeClassifier

from nexus.config import Settings
from nexus.ml.artifacts import Bundle
from nexus.ml.features import FeatureFrame
from nexus.ml.registry import enabled_names


def surrogate_report(bundle: Bundle, fit: FeatureFrame, valid: FeatureFrame, cfg: Settings) -> dict[str, Any]:
    names = enabled_names(cfg.models)
    method = str(cfg.models.get("blend_method", "weighted_average"))
    threshold = float(cfg.models.get("agreement_threshold", 0.1))
    train_p, _, _ = bundle.predict(fit, names, method, cfg.models.get("blend_weights"))
    valid_p, _, _ = bundle.predict(valid, names, method, cfg.models.get("blend_weights"))
    matrix = bundle.encoder.dense(fit)
    tree = DecisionTreeClassifier(
        max_depth=4, min_samples_leaf=max(2, min(30, len(matrix) // 20)), random_state=42
    )
    tree.fit(matrix, train_p >= threshold)
    predicted = tree.predict(bundle.encoder.dense(valid))
    truth = valid_p >= threshold
    labels = bundle.encoder.names(dense=True)
    nodes = []
    for index in range(tree.tree_.node_count):
        count = tree.tree_.value[index, 0]
        value = float(count[list(tree.classes_).index(True)] / count.sum()) if True in tree.classes_ else 0.0
        row: dict[str, Any] = {
            "id": str(index),
            "samples": int(tree.tree_.n_node_samples[index]),
            "value": value,
        }
        if tree.tree_.children_left[index] >= 0:
            row.update(
                feature=labels[tree.tree_.feature[index]],
                threshold=float(tree.tree_.threshold[index]),
                left=str(tree.tree_.children_left[index]),
                right=str(tree.tree_.children_right[index]),
            )
        nodes.append(row)
    return {
        "fidelity": float(np.mean(predicted == truth)),
        "balanced_fidelity": float(balanced_accuracy_score(truth, predicted)),
        "depth": int(tree.get_depth()),
        "operating_point": threshold,
        "nodes": nodes,
        "scope": "Mimics selected-model P(emergency) >= operating_point. Does not mimic safety floors or final cost decisions.",
    }
