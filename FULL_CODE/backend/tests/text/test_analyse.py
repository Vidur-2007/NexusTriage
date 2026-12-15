"""analyse() end to end: spans, context rules, candidates, demo cases, speed (Part C spec, tests; owner C)."""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from nexus.config import get_settings
from nexus.pipeline import read_intake_csv, records_from_frame
from nexus.text import JUNK_STRINGS, analyse
from tests.text.conftest import make_rec

CFG = get_settings()


def test_flag_span_points_at_original_words() -> None:
    text = "Pt c/o CHEST PAIN x 2hrs, cold sweat"
    a = analyse(make_rec(text), CFG)
    flag = next(f for f in a.flags if f.code == "RF_CHEST_PAIN_CARDIAC")
    assert flag.span is not None
    assert text[flag.span[0] : flag.span[1]] == "CHEST PAIN"
    assert flag.phrase == "CHEST PAIN"
    assert flag.source == "lexicon"
    assert flag.context_rule.startswith("main:")


def test_devanagari_span() -> None:
    text = "मुझे सीने में दर्द है और ठंडा पसीना आ रहा है"
    a = analyse(make_rec(text, age_years=56, sex="M"), CFG)
    flag = next(f for f in a.flags if f.code == "RF_CHEST_PAIN_CARDIAC")
    assert flag.span is not None
    assert text[flag.span[0] : flag.span[1]].startswith("सीने")
    assert a.language == "hi-deva"


def test_cardiac_equivalent_needs_diabetic_or_older() -> None:
    complaint = "mujhe subah se pet mein gas hai, thanda pasina aa raha hai, chakkar aa rahe hain"
    old = analyse(make_rec(complaint, age_years=66, known_conditions="BP;sugar"), CFG)
    assert "RF_CHEST_PAIN_CARDIAC" in {f.code for f in old.flags}
    assert "cardiac_equivalent" in next(f for f in old.flags).context_rule
    young = analyse(make_rec(complaint, age_years=30), CFG)
    assert "RF_CHEST_PAIN_CARDIAC" not in {f.code for f in young.flags}
    # The trigger is still kept as a candidate (a feature for B), with the reason.
    cand = next(f for f in young.candidate_flags if f.code == "RF_CHEST_PAIN_CARDIAC")
    assert "context" in cand.context_rule
    assert cand.score < 1


def test_chest_pain_from_cough_is_not_cardiac() -> None:
    a = analyse(
        make_rec("humko 3 din se bukhar hai, sukhi khansi hai, khaansne pe seene mein dard", age_years=60),
        CFG,
    )
    assert "RF_CHEST_PAIN_CARDIAC" not in {f.code for f in a.flags}


@pytest.mark.parametrize(
    ("complaint", "age", "expected"),
    [
        ("isko teen din se bukhar hai, masoodon se khoon aata hai aur kamzori hai", 9, "RF_DENGUE_WARNING"),
        ("daant mein dard, masoodon se khoon aata hai", 30, None),  # gum bleeding without fever: dental
        ("12 din se bukhar hai, masoodon se khoon aata hai", 30, None),  # fever outside 2-7 days
        ("5 din se bukhar aur loose motion, pet mein dard", 30, None),  # another fever source
        ("isko bukhar hai aur ajeeb baatein kar rahi hai", 40, "RF_SEPSIS_SIGNS"),  # fever + confusion, 15+
        ("I have mild temperature fro 1 day + on cheotherapy for cancer", 50, "RF_SEPSIS_SIGNS"),
        ("ghar mein jhagda hua tha uske baad, inhone bahut saari goliyan kha li", 25, "RF_SUICIDAL"),
        ("prasav ke baad bahut khoon ja raha hai", 24, "RF_PREGNANCY_BLEEDING"),
    ],
)
def test_context_rules(complaint: str, age: int, expected: str | None) -> None:
    codes = {f.code for f in analyse(make_rec(complaint, age_years=age, pregnant="unknown"), CFG).flags}
    if expected is None:
        assert not codes
    else:
        assert expected in codes


def test_junk_strings_unchanged() -> None:
    assert len(JUNK_STRINGS) == 20
    for junk in ("OPD", "  ?? ", "Dr ko dikhana hai", ""):
        assert analyse(make_rec(junk), CFG).is_junk
    assert not analyse(make_rec("bukhar hai"), CFG).is_junk


def test_contract_fields() -> None:
    a = analyse(make_rec("mujhe 3 din se bukhar hai"), CFG)
    assert a.language == "hinglish"
    assert a.normalised == "mujhe 3 din se bukhar hai"
    assert a.fever_days == 3
    assert a.flags == []


# Master spec Section 12: the text part of all eight demo cases (exact flag sets from the complaint).
DEMO_TEXT = [
    ("OPD-NQZ6G5N3", {"RF_ANAPHYLAXIS"}),
    ("OPD-4SS70U83", {"RF_CHEST_PAIN_CARDIAC"}),
    ("OPD-V8J0EPC7", {"RF_CHILD_DANGER_SIGNS", "RF_HIGH_FEVER_INFANT"}),
    ("OPD-Q8K71VHX", {"RF_SNAKEBITE"}),
    ("OPD-209AAQYY", {"RF_SNAKEBITE"}),
    ("OPD-JTJBNK4A", set()),
    ("OPD-K0VZAJJD", set()),
    ("OPD-SBTCTQO1", set()),
]


@pytest.mark.data
@pytest.mark.parametrize(("visit_id", "codes"), DEMO_TEXT)
def test_demo_case_flags(real_data: Path, visit_id: str, codes: set[str]) -> None:
    df = read_intake_csv(real_data / "intake_train.csv")
    rec = records_from_frame(df[df["visit_id"] == visit_id])[0]
    assert {f.code for f in analyse(rec, CFG).flags} == codes


@pytest.mark.data
def test_demo_case_8_is_a_locked_eye_complaint(real_data: Path) -> None:
    df = read_intake_csv(real_data / "intake_train.csv")
    a = analyse(records_from_frame(df[df["visit_id"] == "OPD-SBTCTQO1"])[0], CFG)
    assert (a.complaint_category, a.specialty_locked, a.dept_hint) == ("eye", True, "Ophthalmology")
    assert a.level1_signs == []


@pytest.mark.data
def test_speed_1000_rows(real_data: Path) -> None:
    df = read_intake_csv(real_data / "intake_train.csv").head(1000)
    records = records_from_frame(df)
    analyse(records[0], CFG)  # compile once
    start = time.perf_counter()
    for rec in records:
        analyse(rec, CFG)
    assert time.perf_counter() - start < 5.0
