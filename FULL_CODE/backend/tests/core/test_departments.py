"""Department routing (primer Section 5; owner A)."""

from __future__ import annotations

from typing import Any

import pytest

from nexus import text as text_stage
from nexus.config import Settings
from nexus.contracts import LevelOrAbstain, ModelOutput, TextAnalysis
from nexus.departments import route
from tests.conftest import make_record


def model(**dept_probs: float) -> ModelOutput:
    return ModelOutput(
        p_emergency=0.02,
        p_level_given_non_emergency={"3": 0.2, "4": 0.5, "5": 0.3},
        dept_probs=dept_probs or {"General Medicine": 1.0},
        flag_probs={},
        votes=[],
        blend_method="stub",
        manifest_version="test",
    )


def analysis(cfg: Settings, rec_kw: dict[str, Any], **update: Any) -> tuple[Any, TextAnalysis]:
    rec = make_record(**rec_kw)
    # Start from a neutral category so each case sets only what it tests (Part C's real analyse() now
    # puts the fixture complaint "knee pain for 2 months" in the locked injury category -> Orthopaedics).
    base = {"complaint_category": "", "specialty_locked": False, "dept_hint": None}
    return rec, text_stage.analyse(rec, cfg).model_copy(update={**base, **update})


GM = {"General Medicine": 0.7, "Dermatology": 0.3}
CASES: list[tuple[str, dict[str, Any], dict[str, Any], dict[str, float], LevelOrAbstain, str]] = [
    ("abstain is blank", {}, {}, GM, "ABSTAIN", ""),
    ("L1 -> casualty", {}, {}, GM, 1, "Emergency/Casualty"),
    ("L2 -> casualty, even eye", {}, {"specialty_locked": True, "dept_hint": "Ophthalmology"}, GM, 2,
     "Emergency/Casualty"),
    ("model argmax", {}, {}, {"Orthopaedics": 0.6, "General Medicine": 0.4}, 4, "Orthopaedics"),
    ("never casualty from model", {}, {}, {"Emergency/Casualty": 0.9, "ENT": 0.1}, 5, "ENT"),
    ("unknown model dept -> default", {}, {}, {"Neurology": 1.0}, 4, "General Medicine"),
    ("specialty lock at any age", {"age_years": 6},
     {"specialty_locked": True, "dept_hint": "Dental", "complaint_category": "dental"}, GM, 5, "Dental"),
    ("category lock without flag", {"age_years": 40},
     {"complaint_category": "eye", "dept_hint": "Ophthalmology"}, GM, 5, "Ophthalmology"),
    ("lock ignores invalid hint", {}, {"specialty_locked": True, "dept_hint": "Emergency/Casualty"}, GM, 4,
     "General Medicine"),
    ("infant < 3 months", {"age_years": 0, "age_months": 2}, {"complaint_category": "skin"}, GM, 4,
     "Paediatrics"),
    ("child medical category", {"age_years": 11}, {"complaint_category": "medical"}, GM, 4, "Paediatrics"),
    ("child chest/TB", {"age_years": 7}, {"complaint_category": "chest_tb"},
     {"Pulmonology/Chest & TB": 1.0}, 3, "Paediatrics"),
    ("age 12 is adult", {"age_years": 12}, {"complaint_category": "medical"}, GM, 4, "General Medicine"),
    ("child, no category, medical model dept", {"age_years": 5}, {}, GM, 4, "Paediatrics"),
    ("child, no category, non-medical model dept", {"age_years": 5}, {}, {"Orthopaedics": 1.0}, 4,
     "Orthopaedics"),
    ("pregnant obstetric complaint", {"age_years": 25, "sex": "F", "pregnant": "Y"},
     {"complaint_category": "obg"}, GM, 4, "Obstetrics & Gynaecology"),
    ("pregnant, non-obstetric complaint", {"age_years": 25, "sex": "F", "pregnant": "Y"},
     {"complaint_category": "medical"}, GM, 4, "General Medicine"),
]  # fmt: skip


@pytest.mark.parametrize(("name", "rec_kw", "text_update", "probs", "level", "expected"), CASES)
def test_route(
    base_settings: Settings,
    name: str,
    rec_kw: dict[str, Any],
    text_update: dict[str, Any],
    probs: dict[str, float],
    level: LevelOrAbstain,
    expected: str,
) -> None:
    rec, t = analysis(base_settings, rec_kw, **text_update)
    assert route(rec, t, model(**probs), level, base_settings) == expected, name


def test_every_routed_department_is_valid(base_settings: Settings) -> None:
    valid = set(base_settings.departments.departments) | {""}
    for _, rec_kw, text_update, probs, level, _ in CASES:
        rec, t = analysis(base_settings, rec_kw, **text_update)
        assert route(rec, t, model(**probs), level, base_settings) in valid
