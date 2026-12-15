"""Negation and fever duration (Part C spec, tests; owner C)."""

from __future__ import annotations

import pytest

from nexus.config import get_settings
from nexus.text import analyse
from nexus.text.duration import durations
from nexus.text.lexicon import make_doc
from tests.text.conftest import make_rec

CFG = get_settings()


def _codes(complaint: str, **kw: object) -> set[str]:
    return {f.code for f in analyse(make_rec(complaint, **kw), CFG).flags}


def test_hindi_post_negation_drops_fever() -> None:
    a = analyse(make_rec("bukhar nahi hai, masoodon se khoon aata hai brush karte waqt"), CFG)
    assert a.fever_days is None
    assert "RF_DENGUE_WARNING" not in {f.code for f in a.flags}
    assert "bukhar" in a.negated


def test_english_pre_negation_drops_chest_pain() -> None:
    a = analyse(make_rec("no chest pain, only acidity"), CFG)
    assert "RF_CHEST_PAIN_CARDIAC" not in {f.code for f in a.flags}
    assert "chest pain" in a.negated


def test_pseudo_negation_keeps_fever() -> None:
    # "bukhar utar nahi raha" = the fever will not come down: still a fever.
    a = analyse(make_rec("4 din se bukhar utar nahi raha, masoodon se khoon aa raha hai"), CFG)
    assert a.fever_days == 4
    assert "RF_DENGUE_WARNING" in {f.code for f in a.flags}


def test_cue_inside_phrase_is_not_negation() -> None:
    assert "RF_CHILD_DANGER_SIGNS" in _codes(
        "baby ko dast lag gaye hain aur paani bhi nahi pee raha", age_years=1
    )


def test_clause_break_stops_negation() -> None:
    # "nahi" belongs to the next clause ("koi fark nahi"), not to the chest pain.
    assert "RF_CHEST_PAIN_CARDIAC" in _codes(
        "seene mein dard hai, thanda pasina, ghar pe nuskhe kiye, nahi gaya"
    )


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("mujhe 3 din se bukhar hai", 3),
        ("4 days fever", 4),
        ("c/o fever x3d", 3),
        ("C/O high fever x 2d, body pain", 2),
        ("teen din se bukhar", 3),
        ("humko chaar din se bukhar aa raha hai", 4),
        ("13 din se bukhar utar nahi raha", 13),
        ("kal se bukhar hai", 1),
        ("kal raat se tez bukhar", 1),
        ("parso se bukhar hai", 2),
        ("subah se bukhar hai", 0.5),
        ("fever since morning", 0.5),
        ("ek hafte se bukhar", 7),
        ("2 weeks fever", 14),
        ("10 din se taap hai", 10),
        ("naaku 6 roojula nunchi jvaram ga undi", 6),
        ("moonu naal kaichal", 3),
        ("amar 5 din dhore jor hoyeche", 5),
        ("majhya bhavala 2 divsapasun thandi wajun taap yetoy", 2),
        ("मुझे 5 दिन से बुखार आ रहा है", 5),
        ("having temperature from 6 days + belly pain", 6),
    ],
)
def test_fever_days(text: str, days: float) -> None:
    assert analyse(make_rec(text), CFG).fever_days == days


def test_no_fever_no_duration() -> None:
    assert analyse(make_rec("3 din se khansi hai"), CFG).fever_days is None
    assert analyse(make_rec("bukhar hai"), CFG).fever_days is None


def test_hours_are_fractions_of_a_day() -> None:
    found = durations(make_doc("6 ghante se seene mein dard", CFG), CFG)
    assert found == [(0, 0.25)]
