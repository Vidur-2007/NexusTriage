"""Part B: auditable reasons, native model contributions and bounded sensitivity explanations."""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

from nexus.config import get_settings
from nexus.contracts import Counterfactual, Explanation, IntakeRecord, ShapItem, SimilarCase, TriageResult
from nexus.ml.request_context import original


def explain(result: TriageResult, rerun: Callable[[IntakeRecord], TriageResult]) -> Explanation:
    """Rule trace → lexical evidence → identified model SHAP → exact cost reason."""
    from nexus import ml
    from nexus.explain.counterfactual import counterfactuals
    from nexus.explain.shap_merge import top_items
    from nexus.explain.similar import similar_cases
    from nexus.ml.conformal import joint
    from nexus.ml.features import build_features

    cfg = get_settings()
    reasons = [hit.reason for hit in result.rule_floor.hits]
    reasons.extend(f"{hit.code}: '{hit.phrase}' ({hit.context_rule})" for hit in result.text.flags)
    bundle = ml._bundle(cfg)
    rec = original(result)
    items: list[ShapItem] = []
    changes: list[Counterfactual] = []
    cases: list[SimilarCase] = []
    sets: list[str] = []
    weights = {vote.model: vote.weight for vote in result.model.votes}
    active = [vote for vote in result.model.votes if vote.weight > 0]
    matching_version = bundle is not None and bundle.version == result.model.manifest_version
    if matching_version and bundle is not None and result.model.blend_method != "stub":
        if rec is not None:
            frame = build_features(
                pd.DataFrame(),
                [result.text],
                [result.vitals],
                cfg=cfg,
                records=[rec],
                floors=[result.rule_floor],
            )
            items, scope = top_items(bundle, frame, weights, cfg)
            reasons.extend(
                f"Model ({scope}) {'raised' if item.value > 0 else 'lowered'} emergency risk: "
                f"{item.feature} ({item.value:+.2f} log-odds)"
                for item in items
            )
            changes = counterfactuals(rec, result, rerun, cfg)
        cases = similar_cases(bundle, result, int(cfg.models.get("similar_cases", 5)))
        if bundle.conformal is not None:
            severity = np.array([[result.model.p_level_given_non_emergency[k] for k in ("3", "4", "5")]])
            sets = bundle.conformal.sets(
                joint(np.array([result.model.p_emergency]), severity, ["3", "4", "5"])
            )[0]
    if cases:
        emergencies = sum(case.level in (1, 2) for case in cases)
        reasons.append(f"{emergencies} of {len(cases)} similar past visits were emergencies")
    reasons.append(result.decision.reason)
    if bundle is not None and not matching_version and result.model.blend_method != "stub":
        reasons.append(
            "Model version changed before explanation; learned explanations are unavailable for this result."
        )
    threshold = float(cfg.models.get("agreement_threshold", 0.1))
    agreement = f"{sum(v.p_emergency >= threshold for v in active)} of {len(active)} active models exceed emergency-risk {threshold:g}"
    band = "Low"
    selected_class = "1/2" if result.level in (1, 2) else str(result.level)
    if result.model.blend_method != "stub" and result.level != "ABSTAIN" and selected_class in sets:
        band = "High" if len(sets) == 1 else "Medium" if sets and len(sets) == 2 else "Low"
    return Explanation(
        reasons=reasons,
        shap_top=items,
        counterfactuals=changes,
        similar_cases=cases,
        conformal_set=sets,
        agreement=agreement,
        confidence_band=band,
    )
