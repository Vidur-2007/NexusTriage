"""Department routing (primer Section 5; ``departments.yaml``).

Input: record, ``TextAnalysis``, ``ModelOutput`` and the final level.
Output: one of the 13 department names in ``departments.yaml`` (= ``data/departments.csv``), or ""
for ABSTAIN.

Order of precedence:
1. ABSTAIN -> ""; Level 1/2 -> Emergency/Casualty (every L1/L2, whatever the complaint).
2. A specialty-locked complaint (eye/ENT/dental/skin/injury/surgical) -> ``text.dept_hint`` at any age.
3. Infant < 3 months -> Paediatrics.
4. Child < 12 with a medical complaint (C's category ``medical``/``chest_tb``; without a category,
   a medical department from the model) -> Paediatrics.
5. Pregnant (Y) with an obstetric complaint -> Obstetrics & Gynaecology.
6. Otherwise the model's most likely department (never Emergency/Casualty), else the default.
"""

from __future__ import annotations

from nexus.config import DepartmentsConfig, Settings
from nexus.contracts import IntakeRecord, LevelOrAbstain, ModelOutput, TextAnalysis


def _model_choice(model: ModelOutput, valid: set[str], dc: DepartmentsConfig) -> str:
    probs = {d: p for d, p in model.dept_probs.items() if d in valid}
    return max(probs, key=lambda d: (probs[d], d)) if probs else dc.default_department


def _is_medical(text: TextAnalysis, dept: str, dc: DepartmentsConfig) -> bool:
    if text.complaint_category:
        return text.complaint_category in dc.medical_categories
    return dept in dc.medical_departments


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
    locked = text.specialty_locked or text.complaint_category in dc.specialty_locked_categories
    if locked and text.dept_hint in valid:
        return str(text.dept_hint)
    dept = _model_choice(model, valid, dc)
    if rec.age < dc.infant_paediatrics_below_years:
        return dc.paediatrics_department
    if rec.age < dc.paediatric_age_cutoff and _is_medical(text, dept, dc):
        return dc.paediatrics_department
    if rec.pregnant == "Y" and text.complaint_category in dc.obg_categories:
        return dc.obg_department
    return dept
