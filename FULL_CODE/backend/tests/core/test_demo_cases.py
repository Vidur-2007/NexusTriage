"""Demo cases that rely on rules and vital cleaning only (master spec Section 12; owner A; needs the pack)."""

from __future__ import annotations

from pathlib import Path

import pytest

from nexus.pipeline import read_intake_csv, records_from_frame, triage

CASES = [
    pytest.param("OPD-NQZ6G5N3", 1, id="1-bee-sting-shock-rule-L1"),
    pytest.param("OPD-V8J0EPC7", 2, id="3-infant-tachycardia"),
    pytest.param(
        "OPD-209AAQYY",
        2,
        id="5-snakebite-spo2-999",
        marks=pytest.mark.xfail(
            reason="needs Part C's RF_SNAKEBITE lexicon; ABSTAIN until then", strict=False
        ),
    ),
    pytest.param("OPD-JTJBNK4A", 3, id="6-fahrenheit-amber"),
    pytest.param("OPD-K0VZAJJD", "ABSTAIN", id="7-unassessable"),
]


@pytest.mark.data
@pytest.mark.parametrize(("visit_id", "expected"), CASES)
def test_demo_case(real_data: Path, visit_id: str, expected: object) -> None:
    df = read_intake_csv(real_data / "intake_train.csv")
    rec = records_from_frame(df[df["visit_id"] == visit_id])[0]
    result = triage(rec)
    assert result.level == expected
    if expected in (1, 2):
        assert result.department == "Emergency/Casualty"
