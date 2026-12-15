"""Unassessable gate (primer Section 7).

Input: the record, its ``CleanVitals`` and ``TextAnalysis``.
Output: ``GateResult``. A case cannot be assessed exactly when the complaint is one of the 20
uninformative strings AND at most one vital is usable; this reproduces ``train_labels.assessable``.
"""

from __future__ import annotations

from nexus.config import Settings
from nexus.contracts import CleanVitals, GateResult, IntakeRecord, TextAnalysis

_MAX_USABLE_WHEN_UNASSESSABLE = 1


def check_assessable(rec: IntakeRecord, vitals: CleanVitals, text: TextAnalysis, cfg: Settings) -> GateResult:
    """Decide whether the form carries enough information to triage."""
    if text.is_junk and vitals.usable_count <= _MAX_USABLE_WHEN_UNASSESSABLE:
        return GateResult(
            assessable=False,
            reason=f"Cannot assess: no usable complaint and {vitals.usable_count} usable vital(s)",
        )
    if text.is_junk:
        return GateResult(
            assessable=True, reason=f"complaint uninformative, but {vitals.usable_count} usable vitals"
        )
    return GateResult(assessable=True, reason="complaint has clinical content")
