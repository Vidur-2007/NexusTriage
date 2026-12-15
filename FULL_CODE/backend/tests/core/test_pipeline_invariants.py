"""Pipeline invariants over random intake records (Hypothesis; owner A).

Final level never less urgent than the rule floor; Level 1/2 => Emergency/Casualty;
ABSTAIN => department ""; flags are a subset of the 30 codes; departments are valid.
"""

from __future__ import annotations

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from nexus.config import Settings
from nexus.contracts import IntakeRecord
from nexus.pipeline import triage

vital = st.one_of(st.none(), st.floats(min_value=0, max_value=1200, allow_nan=False))


@st.composite
def records(draw: st.DrawFn) -> IntakeRecord:
    infant = draw(st.booleans())
    sex = draw(st.sampled_from(["M", "F", "Other"]))
    return IntakeRecord(
        visit_id="OPD-HYPO0001",
        arrival_ts="2026-08-25T09:00:00",  # type: ignore[arg-type]
        age_years=0 if infant else draw(st.integers(min_value=0, max_value=100)),
        age_months=draw(st.integers(min_value=0, max_value=23)) if infant else None,
        sex=sex,
        pregnant=draw(st.sampled_from(["Y", "N", "unknown", None])) if sex == "F" else None,
        arrival_mode=draw(st.sampled_from(["walk-in", "brought by family", "ambulance-referred"])),
        bp_systolic=draw(vital),
        bp_diastolic=draw(vital),
        pulse_bpm=draw(vital),
        temp_c=draw(vital),
        spo2_pct=draw(vital),
        chief_complaint=draw(st.sampled_from(["", "OPD", "?", "chest pain", "bukhar hai", None])),
    )


@settings(max_examples=200, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(rec=records())
def test_pipeline_invariants(base_settings: Settings, rec: IntakeRecord) -> None:
    r = triage(rec, explain=False)
    if r.level == "ABSTAIN":
        assert r.department == ""
    else:
        assert r.level <= r.rule_floor.max_allowed_level
        assert r.department in base_settings.departments.departments
    if r.level in (1, 2):
        assert r.department == base_settings.departments.emergency_department
    assert set(r.red_flags) <= set(base_settings.rules.red_flag_codes)
    if r.rule_floor.level1_fired and r.gate.assessable:
        assert r.level == 1
