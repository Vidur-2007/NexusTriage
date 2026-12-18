"""Hindi wording of the scan draft (intake_form.yaml phrase_hi): triage must read it exactly like English."""

from __future__ import annotations

from datetime import datetime
from itertools import combinations
from typing import Any

import pytest

from nexus.config import get_settings
from nexus.contracts import IntakeRecord
from nexus.pipeline import triage
from nexus.scan import FieldGuess
from nexus.scan.reader import build_draft
from nexus.text import analyse

FIELDS = {
    "complaint": "chief_complaint",
    "conditions": "known_conditions",
    "medications": "current_medications",
}


def _record(**text: str | None) -> IntakeRecord:
    female = any(t and ("pregnan" in t or "delivery" in t or "प्रसव" in t) for t in text.values())
    return IntakeRecord(
        visit_id="PHRASE",
        arrival_ts=datetime(2026, 8, 25, 10, 0),
        age_years=28 if female else 40,
        sex="F" if female else "M",
        arrival_mode="walk-in",
        bp_systolic=128,
        bp_diastolic=82,
        pulse_bpm=92,
        temp_c=37.6,
        spo2_pct=97,
        **text,  # type: ignore[arg-type]
    )


def _reading(**text: str | None) -> tuple[Any, ...]:
    """Everything triage takes from the text: flags, candidates, context, category, signs, fever days."""
    a = analyse(_record(**text), get_settings())
    return (
        sorted(f.code for f in a.flags),
        sorted(f.code for f in a.candidate_flags),
        a.context.model_dump(),
        a.complaint_category,
        sorted(a.level1_signs),
        a.fever_days,
        a.dept_hint,
        a.resource_estimate,
    )


def _items() -> list[tuple[str, dict[str, Any]]]:
    return [(g, i) for g, grp in get_settings().intake_form["ticks"].items() for i in grp["items"]]


@pytest.mark.parametrize(
    ("group", "item"),
    [p for p in _items() if "phrase_hi" in p[1]],
    ids=lambda v: v if isinstance(v, str) else v["key"],
)
def test_hindi_phrase_triages_like_english(group: str, item: dict[str, Any]) -> None:
    field = "chief_complaint" if group == "problems" else FIELDS[item["target"]]
    base = {"chief_complaint": "fever"} if field != "chief_complaint" else {}
    en = {**base, field: item["phrase"]}
    hi = {**base, field: item["phrase_hi"]}
    assert _reading(**hi) == _reading(**en)
    a, b = triage(_record(**en), explain=False), triage(_record(**hi), explain=False)
    assert (a.level, a.department, sorted(a.red_flags)) == (b.level, b.department, sorted(b.red_flags))


def _draft(ticked: dict[str, list[str]], days: int | None, lang: str) -> tuple[Any, ...]:
    fields = {"days": FieldGuess(value=None if days is None else str(days))}
    d = build_draft(fields, ticked, get_settings().intake_form, lang)
    return _reading(
        chief_complaint=d.chief_complaint or None,
        known_conditions=d.known_conditions or None,
        current_medications=d.current_medications or None,
    )


@pytest.mark.parametrize("days", [None, 0, 1, 3])
def test_mixed_hindi_and_english_draft_triages_like_english(days: int | None) -> None:
    """Any two problems (one may stay English) with any duration read the same as the all-English draft."""
    problems = [i["key"] for g, i in _items() if g == "problems"]
    for pair in combinations(problems, 2):
        ticked = {"problems": list(pair)}
        assert _draft(ticked, days, "hi") == _draft(ticked, days, "en"), pair


def test_all_conditions_and_medicines_together() -> None:
    ticked: dict[str, list[str]] = {}
    for g, i in _items():
        ticked.setdefault(g, []).append(i["key"])
    ticked["problems"] = ["fever"]
    assert _draft(ticked, 2, "hi") == _draft(ticked, 2, "en")


def test_hindi_draft_wording() -> None:
    fields = {"days": FieldGuess(value="1")}
    d = build_draft(
        fields, {"problems": ["fever", "fits"], "conditions": ["epilepsy"]}, get_settings().intake_form, "hi"
    )
    assert d.chief_complaint == "बुखार, दौरा पड़ना 1 दिन से"
    assert d.known_conditions == "मिर्गी"
    te = build_draft(fields, {"problems": ["fever", "fits"]}, get_settings().intake_form, "te")
    assert te.chief_complaint == "fever, fits for 1 day"


def test_all_hindi_fields_together() -> None:
    ticked: dict[str, list[str]] = {"problems": ["fever", "cough"]}
    for g, i in _items():
        if g != "problems" and "phrase_hi" in i and i["key"] != "delivered":
            ticked.setdefault(g, []).append(i["key"])
    assert _draft(ticked, 4, "hi") == _draft(ticked, 4, "en")
