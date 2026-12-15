"""Rule floor: one case per rule in rules.yaml, just inside and just outside its threshold (owner A).

Infant ages are given in months (``age_years=0, age_months=n``), as the intake form records them.
"""

from __future__ import annotations

from typing import Any

import pytest

from nexus import text
from nexus.config import Settings
from nexus.contracts import FlagHit
from nexus.rules import rule_floor
from nexus.vitals import clean_vitals
from tests.conftest import make_record


def infant(months: int, **kw: Any) -> dict[str, Any]:
    return {"age_years": 0, "age_months": months, **kw}


def child(years: int, **kw: Any) -> dict[str, Any]:
    return {"age_years": years, **kw}


def preg(**kw: Any) -> dict[str, Any]:
    return {"age_years": 25, "sex": "F", "pregnant": "Y", **kw}


RESP = {"flags": ["RF_RESP_DISTRESS"]}

# rule_id -> (inside, [outside, ...]); each case is record overrides plus optional "flags"/"signs".
CASES: dict[str, tuple[dict[str, Any], list[dict[str, Any]]]] = {
    "A.SPO2_LT_85": ({"spo2_pct": 84}, [{"spo2_pct": 85}]),
    "A.SBP_LT_80": ({"bp_systolic": 79, "bp_diastolic": 50, "age_years": 10},
                    [{"bp_systolic": 80, "bp_diastolic": 50}, child(9, bp_systolic=79, bp_diastolic=50)]),
    "A.SPO2_LT_90_RESP": ({"spo2_pct": 89, **RESP}, [{"spo2_pct": 90, **RESP}, {"spo2_pct": 89}]),
    "A.SBP_PALS_LT_1M": (infant(0, bp_systolic=59, bp_diastolic=30),
                         [infant(0, bp_systolic=60, bp_diastolic=30), infant(1, bp_systolic=59, bp_diastolic=30)]),
    "A.SBP_PALS_1_12M": (infant(6, bp_systolic=69, bp_diastolic=30),
                         [infant(6, bp_systolic=70, bp_diastolic=30), infant(0, bp_systolic=69, bp_diastolic=30)]),
    "A.SBP_PALS_1_10Y": (child(5, bp_systolic=79, bp_diastolic=40),
                         [child(5, bp_systolic=80, bp_diastolic=40), child(10, bp_systolic=79, bp_diastolic=40)]),
    "A.HR_LT_60_UNDER_8": (child(7, pulse_bpm=59), [child(7, pulse_bpm=60), child(8, pulse_bpm=59)]),
    "A.LEVEL1_SIGN": ({"signs": ["unresponsive"]}, [{}]),
    "B.RED_FLAG": ({"flags": ["RF_SNAKEBITE"]}, [{}]),
    "B.SPO2_LT_92": ({"spo2_pct": 91}, [{"spo2_pct": 92}]),
    "B.TEMP_LE_35": ({"temp_c": 35.0}, [{"temp_c": 35.1}]),
    "B.HR_LT3M_GT_180": (infant(2, pulse_bpm=181), [infant(2, pulse_bpm=180), infant(3, pulse_bpm=181)]),
    "B.HR_3M_3Y_GT_160": (infant(3, pulse_bpm=161), [infant(3, pulse_bpm=160), child(3, pulse_bpm=161)]),
    "B.HR_3_8Y_GT_140": (child(3, pulse_bpm=141), [child(3, pulse_bpm=140), child(8, pulse_bpm=141)]),
    "B.HR_8_16Y_GT_120": (child(8, pulse_bpm=121), [child(8, pulse_bpm=120), child(16, pulse_bpm=121)]),
    "B.HR_8_16Y_LE_40": (child(15, pulse_bpm=40), [child(15, pulse_bpm=41), child(7, pulse_bpm=40)]),
    "B.HR_ADULT_GE_131": ({"pulse_bpm": 131}, [{"pulse_bpm": 130}, child(15, pulse_bpm=131)]),
    "B.HR_ADULT_LE_40": ({"pulse_bpm": 40, "age_years": 16}, [{"pulse_bpm": 41}]),
    "B.SBP_LE_90": ({"bp_systolic": 90, "bp_diastolic": 60}, [{"bp_systolic": 91, "bp_diastolic": 60}]),
    "B.SBP_GE_220": ({"bp_systolic": 220, "bp_diastolic": 110}, [{"bp_systolic": 219, "bp_diastolic": 110}]),
    "B.PREG_SBP_GE_160": (preg(bp_systolic=160, bp_diastolic=90),
                          [preg(bp_systolic=159, bp_diastolic=90), preg(pregnant="N", bp_systolic=160)]),
    "B.PREG_DBP_GE_110": (preg(bp_systolic=150, bp_diastolic=110), [preg(bp_systolic=150, bp_diastolic=109)]),
    "B.INFANT_FEVER_GE_38": (infant(2, temp_c=38.0), [infant(2, temp_c=37.9), infant(3, temp_c=38.0)]),
    "B.INFANT_TEMP_LT_36": (infant(2, temp_c=35.9), [infant(2, temp_c=36.0), infant(3, temp_c=35.9)]),
    "B.DOUBT_ESCALATE": ({"spo2_pct": 8.8}, [{"spo2_pct": 9.5}, {"spo2_pct": 999}]),
    "C.SPO2_92_93": ({"spo2_pct": 93}, [{"spo2_pct": 94}, {"spo2_pct": 91}]),
    "C.TEMP_GE_39_1": ({"temp_c": 39.1}, [{"temp_c": 39.0}, infant(2, temp_c=39.1)]),
    "C.HR_ADULT_111_130": ({"pulse_bpm": 111}, [{"pulse_bpm": 110}, {"pulse_bpm": 131}]),
    "C.PREG_SBP_140_159": (preg(bp_systolic=140, bp_diastolic=80), [preg(bp_systolic=139, bp_diastolic=80)]),
    "C.PREG_DBP_90_109": (preg(bp_systolic=120, bp_diastolic=90), [preg(bp_systolic=120, bp_diastolic=89)]),
    "D.INFANT_NEVER_L5": (infant(2), [infant(3)]),
}  # fmt: skip


def fired(cfg: Settings, case: dict[str, Any]) -> set[str]:
    case = dict(case)
    flags, signs = case.pop("flags", []), case.pop("signs", [])
    rec = make_record(**case)
    analysis = text.analyse(rec, cfg).model_copy(
        update={"flags": [FlagHit(code=c, source="lexicon") for c in flags], "level1_signs": signs}
    )
    return {h.rule_id for h in rule_floor(rec, clean_vitals(rec, cfg), analysis, cfg).hits}


def test_every_rule_has_a_case(base_settings: Settings) -> None:
    assert {r.id for r in base_settings.rules.rules} == set(CASES)


@pytest.mark.parametrize("rule_id", sorted(CASES))
def test_rule_inside_and_outside(base_settings: Settings, rule_id: str) -> None:
    inside, outsides = CASES[rule_id]
    assert rule_id in fired(base_settings, inside)
    for outside in outsides:
        assert rule_id not in fired(base_settings, outside), outside


def test_floor_level_and_reason(base_settings: Settings) -> None:
    rec = make_record(age_years=5, bp_systolic=79, bp_diastolic=40)
    floor = rule_floor(rec, clean_vitals(rec, base_settings), text.analyse(rec, base_settings), base_settings)
    assert floor.level1_fired
    assert floor.max_allowed_level == 1
    pals = next(h for h in floor.hits if h.rule_id == "A.SBP_PALS_1_10Y")
    assert "< 80" in pals.reason


def test_no_rule_fires_on_a_healthy_adult(base_settings: Settings) -> None:
    rec = make_record()
    floor = rule_floor(rec, clean_vitals(rec, base_settings), text.analyse(rec, base_settings), base_settings)
    assert floor.hits == []
    assert floor.max_allowed_level == 5


def test_doubt_rule_respects_policy(base_settings: Settings) -> None:
    cfg = base_settings.model_copy(
        update={"policy": base_settings.policy.model_copy(update={"escalate_on_doubt": False})}
    )
    assert "B.DOUBT_ESCALATE" not in fired(cfg, {"spo2_pct": 8.8})
