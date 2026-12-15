"""Department routing (primer Section 5; ``departments.yaml``).

Input: record, ``TextAnalysis``, ``ModelOutput`` and the final level.
Output: one of the 13 department names, or "" for ABSTAIN.
Level 1/2 -> Emergency/Casualty. Level 3-5: the model's most likely non-emergency department,
overridden by a specialty-locked complaint (eye/ENT/dental/skin/injury/surgical at any age), then
infants < 3 months and children < 12 with a medical complaint -> Paediatrics, then pregnancy with
an obstetric complaint -> Obstetrics & Gynaecology.
"""

from __future__ import annotations

from nexus.config import Settings
from nexus.contracts import IntakeRecord, LevelOrAbstain, ModelOutput, TextAnalysis


def route(
    rec: IntakeRecord, text: TextAnalysis, model: ModelOutput, level: LevelOrAbstain, cfg: Settings
) -> str:
    """Choose the department for a triaged case."""
    dc = cfg.departments
    if level == "ABSTAIN":
        return ""
    if level in (1, 2):
        return dc.emergency_department
    valid = {d for d in dc.departments if d != dc.emergency_department}
    probs = {d: p for d, p in model.dept_probs.items() if d in valid}
    dept = max(probs, key=lambda d: probs[d]) if probs else dc.default_department
    if text.specialty_locked and text.dept_hint in valid:
        return str(text.dept_hint)
    if rec.age < dc.infant_paediatrics_below_years:
        return dc.paediatrics_department
    if rec.age < dc.paediatric_age_cutoff and dept in dc.medical_departments:
        return dc.paediatrics_department
    if rec.pregnant == "Y" and text.complaint_category == "obg":
        return dc.obg_department
    return dept
