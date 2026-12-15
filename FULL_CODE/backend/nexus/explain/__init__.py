"""STUB owned by Part B. Replace on branch part-b/ml-xai.

Public function: ``explain(result, rerun) -> Explanation`` (master spec Sections 4 and 7).
Stub behaviour: reasons are the rule-floor hit reasons plus the decision line; SHAP, counterfactuals,
similar cases and conformal set are empty.
"""

from __future__ import annotations

from collections.abc import Callable

from nexus.contracts import Explanation, IntakeRecord, TriageResult


def explain(result: TriageResult, rerun: Callable[[IntakeRecord], TriageResult]) -> Explanation:
    """Stub explanation built from the rule trace only."""
    reasons = [hit.reason for hit in result.rule_floor.hits]
    reasons.append(result.decision.reason)
    return Explanation(
        reasons=reasons,
        shap_top=[],
        counterfactuals=[],
        similar_cases=[],
        conformal_set=[],
        agreement="stub: no trained models yet",
        confidence_band="Low",
    )


__all__ = ["explain"]
