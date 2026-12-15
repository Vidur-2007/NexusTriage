"""ContextFlags from conditions, medicines and complaint words, with real strings from the data (owner C)."""

from __future__ import annotations

import pytest

from nexus.config import get_settings
from nexus.text import analyse
from tests.text.conftest import make_rec

CFG = get_settings()


@pytest.mark.parametrize(
    ("conditions", "flags"),
    [
        ("k/c/o DM", {"diabetic"}),
        ("T2DM + HTN", {"diabetic", "hypertensive"}),
        ("sugar ki bimari;BP ki bimari", {"diabetic", "hypertensive"}),
        ("madhumeh", {"diabetic"}),
        ("dama", {"asthma_copd"}),
        ("allergy wali saans", {"asthma_copd"}),
        ("smoker lungs weak", {"asthma_copd"}),
        ("breast cancer chemo chal rahi", {"on_chemotherapy"}),
        ("koi nahi", set()),
        ("no known illness", set()),
        ("N/A", set()),
        ("0", set()),
        ("thyroid problem", set()),
    ],
)
def test_conditions(conditions: str, flags: set[str]) -> None:
    ctx = analyse(make_rec("check up", known_conditions=conditions), CFG).context
    got = {k for k, v in ctx.model_dump().items() if v is True}
    assert got == flags


@pytest.mark.parametrize(
    ("medications", "flags"),
    [
        ("Glucochand-G1", {"diabetic", "on_insulin_or_sulfonylurea"}),
        ("glimepiride 1mg", {"diabetic", "on_insulin_or_sulfonylurea"}),
        ("Insuchand 30/70", {"diabetic", "on_insulin_or_sulfonylurea"}),
        ("insulin 20 units morning", {"diabetic", "on_insulin_or_sulfonylurea"}),
        ("Telmichand-40", {"hypertensive"}),
        ("Tab Amlochand 5", {"hypertensive"}),
        ("saans wala pump", {"asthma_copd"}),
        ("Asthachand inhaler", {"asthma_copd"}),
        ("chemo cycle 3", {"on_chemotherapy"}),
        ("koi dawai nahi", set()),
        ("homeopathy goli", set()),
        ("Thyrochand 75", set()),
    ],
)
def test_medicines(medications: str, flags: set[str]) -> None:
    ctx = analyse(make_rec("check up", current_medications=medications), CFG).context
    assert {k for k, v in ctx.model_dump().items() if v is True} == flags


@pytest.mark.parametrize(
    ("complaint", "flag"),
    [
        ("pet se hoon, khoon aa raha hai", "pregnant"),
        ("9 ghante se pet se hoon, khoon aa raha hai aur 5 mahine ka pet hai", "pregnant"),
        ("prasav ke baad bahut khoon ja raha hai", "postpartum"),
        ("sir delivery ke baad bahut khoon jaa raha h, dizziness hai", "postpartum"),
        ("dhoop mein kaam kar rahi thi aur ajeeb baatein kar rahi hai", "heat_exposure"),
        ("I have mild temperature fro 1 day + on cheotherapy for cancer", "on_chemotherapy"),
        ("khana nahi khaya, sugar ki goli li aur thanda psn aa raha hai", "on_insulin_or_sulfonylurea"),
    ],
)
def test_complaint_context(complaint: str, flag: str) -> None:
    ctx = analyse(make_rec(complaint, pregnant="unknown"), CFG).context
    assert getattr(ctx, flag) is True


def test_pregnant_column_and_age_band() -> None:
    ctx = analyse(make_rec("check up", pregnant="Y"), CFG).context
    assert ctx.pregnant
    assert ctx.age_band == ">=16y"
    infant = analyse(make_rec("bukhar", age_years=0, age_months=2), CFG).context
    assert infant.age_band == "<3m"
