"""Observed subgroup outcomes with denominators; descriptive synthetic-data checks, not fairness proof."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from nexus.contracts import TriageResult
from nexus.ml.features import FeatureFrame


def _rates(results: list[TriageResult], truth: pd.DataFrame, mask: Any) -> dict[str, Any]:
    levels = np.array([0 if r.level == "ABSTAIN" else r.level for r in results])
    true = truth.triage_level.to_numpy(dtype=int)
    emergency = truth.true_emergency.to_numpy(dtype=int) == 1
    caught = levels <= 2
    n_emergency = int((mask & emergency).sum())
    recall = float(caught[mask & emergency].mean()) if n_emergency else None
    return {
        "n": int(mask.sum()),
        "n_emergencies": n_emergency,
        "emergency_recall": recall,
        "recall": recall,
        "abstain_rate": float((levels[mask] == 0).mean()) if mask.any() else None,
        "over_triage_rate": float(((levels < true) & (levels > 0))[mask].mean()) if mask.any() else None,
    }


def fairness_report(results: list[TriageResult], truth: pd.DataFrame, frame: FeatureFrame) -> dict[str, Any]:
    overall = _rates(results, truth, np.ones(len(results), dtype=bool))
    dimensions = {
        "age_band": np.array([t.context.age_band for t in frame.analyses]),
        "sex": truth.sex.to_numpy(),
        "language": np.array([t.language for t in frame.analyses]),
        "arrival_mode": truth.arrival_mode.to_numpy(),
        "vitals_missing": np.array(
            [str(4 - v.usable_count) if 4 - v.usable_count < 2 else "2+" for v in frame.vitals]
        ),
    }
    groups = []
    by_dimension = {}
    for dimension, values in dimensions.items():
        rows = []
        for value in sorted(np.unique(values)):
            rates = _rates(results, truth, values == value)
            gap = (
                (overall["emergency_recall"] - rates["emergency_recall"])
                if rates["emergency_recall"] is not None
                else None
            )
            row = dict(
                dimension=dimension,
                group=str(value),
                **rates,
                recall_gap=gap,
                flagged=gap is not None and gap > 0.05,
                small_emergency_sample=rates["n_emergencies"] < 20,
            )
            rows.append(row)
            groups.append(row)
        by_dimension[dimension] = rows
    return {
        "overall": overall,
        "groups": groups,
        "by_dimension": by_dimension,
        "note": "Recall includes nurse referrals (ABSTAIN). No-emergency groups have null recall. Small groups do not establish parity.",
    }
