"""Phase 0 smoke tests: one per pipeline stage, runnable with no data pack (owner A).

Stub-stage tests check the contract only (types, ranges), so they keep passing when B and C
replace their stubs with real code.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

from nexus import cli, explain, ml, sim, text
from nexus.config import FULL_CODE_DIR, TOOLS_DIR, Settings, compute_config_hash, load_raw_config
from nexus.contracts import ModelOutput, RuleFloor, TextAnalysis, TriageResult
from nexus.decide import case_cost, choose
from nexus.departments import route
from nexus.flags import merge
from nexus.gate import check_assessable
from nexus.output import validate_submission, write_submission
from nexus.pipeline import read_intake_csv, triage, triage_frame
from nexus.rules import rule_floor
from nexus.vitals import clean_vitals
from tests.conftest import make_record


def _load_official_evaluator() -> object:
    spec = importlib.util.spec_from_file_location("evaluate_official", TOOLS_DIR / "evaluate_official.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ----------------------------------------------------------------------------- config
def test_config_loads_and_hash_is_stable(base_settings: Settings) -> None:
    raw = load_raw_config(base_settings.config_dir)
    assert compute_config_hash(raw) == base_settings.config_hash
    assert len(base_settings.config_hash) == 12
    assert len(base_settings.departments.departments) == 13
    assert len(base_settings.rules.red_flag_codes) == 30


def test_costs_and_codes_match_official_evaluator(base_settings: Settings) -> None:
    ev = _load_official_evaluator()
    c = base_settings.costs
    assert c.missed_emergency == ev.COST_MISSED_EMERGENCY  # type: ignore[attr-defined]
    assert c.under_per_level == ev.COST_UNDER_PER_LEVEL  # type: ignore[attr-defined]
    assert c.over_per_level == ev.COST_OVER_PER_LEVEL  # type: ignore[attr-defined]
    assert c.over_cap == ev.COST_OVER_CAP  # type: ignore[attr-defined]
    assert c.abstain_assessable == ev.COST_ABSTAIN_ASSESSABLE  # type: ignore[attr-defined]
    assert c.reference_level == ev.REFERENCE_LEVEL  # type: ignore[attr-defined]
    assert base_settings.rules.red_flag_codes == ev.RED_FLAG_CODES  # type: ignore[attr-defined]
    assert set(base_settings.departments.departments) == set(ev.DEPARTMENTS)  # type: ignore[attr-defined]


# ----------------------------------------------------------------------------- A: vitals, gate, rules
def test_vitals_cleaning_table(base_settings: Settings) -> None:
    v = clean_vitals(make_record(temp_c=102.7, bp_systolic=0, bp_diastolic=0, spo2_pct=999), base_settings)
    assert v.readings["temp_c"].state == "recovered"
    assert v.readings["temp_c"].value == pytest.approx(39.3, abs=0.05)
    assert v.readings["bp_systolic"].state == "missing"
    assert v.readings["spo2_pct"].state == "implausible"
    assert v.usable_count == 2  # pulse + recovered temp
    swapped = clean_vitals(make_record(bp_systolic=70, bp_diastolic=120), base_settings)
    assert swapped.readings["bp_systolic"].value == 120


def test_gate_abstains_only_on_junk_without_vitals(base_settings: Settings) -> None:
    rec = make_record(
        chief_complaint="OPD", bp_systolic=None, bp_diastolic=None, pulse_bpm=None, spo2_pct=None
    )
    v, t = clean_vitals(rec, base_settings), text.analyse(rec, base_settings)
    assert not check_assessable(rec, v, t, base_settings).assessable
    rec2 = make_record(chief_complaint="OPD")
    v2, t2 = clean_vitals(rec2, base_settings), text.analyse(rec2, base_settings)
    assert check_assessable(rec2, v2, t2, base_settings).assessable


def test_rule_floor_bee_sting_case_is_level_1(base_settings: Settings) -> None:
    rec = make_record(chief_complaint="bee sting", bp_systolic=66, bp_diastolic=40, spo2_pct=87)
    floor = rule_floor(rec, clean_vitals(rec, base_settings), text.analyse(rec, base_settings), base_settings)
    assert floor.level1_fired
    assert floor.max_allowed_level == 1
    assert "A.SBP_LT_80" in {h.rule_id for h in floor.hits}


def test_rule_floor_infant_fever_emits_flag(base_settings: Settings) -> None:
    rec = make_record(age_years=0, age_months=2, temp_c=38.4, bp_systolic=None, bp_diastolic=None)
    v, t = clean_vitals(rec, base_settings), text.analyse(rec, base_settings)
    floor = rule_floor(rec, v, t, base_settings)
    assert floor.max_allowed_level == 2
    assert merge(t, ml.predict(rec, v, t, floor), v, 2, base_settings) == ["RF_HIGH_FEVER_INFANT"]


# ----------------------------------------------------------------------------- stubs (contract only)
def test_text_analyse_contract(base_settings: Settings) -> None:
    t = text.analyse(make_record(chief_complaint="  PT LANG NOT UNDERSTOOD "), base_settings)
    assert isinstance(t, TextAnalysis)
    assert t.is_junk
    assert t.context.age_band == ">=16y"
    assert not text.analyse(make_record(), base_settings).is_junk


def test_text_junk_list_has_the_20_strings() -> None:
    assert len(text.JUNK_STRINGS) == 20  # type: ignore[attr-defined]


def test_ml_predict_contract(base_settings: Settings, synthetic_data_dir: Path) -> None:
    rec = make_record()
    v, t = clean_vitals(rec, base_settings), text.analyse(rec, base_settings)
    out = ml.predict(rec, v, t, RuleFloor(max_allowed_level=5, hits=[], level1_fired=False))
    assert isinstance(out, ModelOutput)
    assert 0.0 <= out.p_emergency <= 1.0
    assert set(out.p_level_given_non_emergency) == {"3", "4", "5"}
    df = read_intake_csv(synthetic_data_dir / "intake_train.csv")
    assert len(ml.predict_frame(df)) == len(df)


def test_explain_contract() -> None:
    result = triage(make_record(spo2_pct=88), explain=False)
    exp = explain.explain(result, lambda r: triage(r, explain=False))
    assert exp.confidence_band in {"High", "Medium", "Low"}
    assert exp.reasons


def test_sim_contract(base_settings: Settings, synthetic_data_dir: Path) -> None:
    log = pd.read_csv(synthetic_data_dir / "arrival_log.csv")
    res = sim.simulate(log, dict.fromkeys(log["visit_id"].head(20), "2"), base_settings)
    assert res.n_patients == len(log)
    assert res.emergency_wait_median_min >= 0


# ----------------------------------------------------------------------------- A: decide, route, flags
def test_cost_matrix_matches_official_case_cost(base_settings: Settings) -> None:
    ev = _load_official_evaluator()
    for p in range(1, 6):
        for t, emerg in ((2, 1), (3, 0), (4, 0), (5, 0)):
            truth = "E" if emerg else str(t)
            assert case_cost(str(p), truth, base_settings.costs) == ev.case_cost(t, p, emerg, 1)  # type: ignore[arg-type,attr-defined]
    assert case_cost("ABSTAIN", "4", base_settings.costs) == ev.case_cost(4, 0, 0, 1)  # type: ignore[attr-defined]


def test_decide_with_stub_priors(base_settings: Settings) -> None:
    gate_ok = check_assessable(make_record(), clean_vitals(make_record(), base_settings),
                               text.analyse(make_record(), base_settings), base_settings)  # fmt: skip
    open_floor = RuleFloor(max_allowed_level=5, hits=[], level1_fired=False)

    def decide_for(mode: str) -> object:
        rec = make_record(arrival_mode=mode)
        v, t = clean_vitals(rec, base_settings), text.analyse(rec, base_settings)
        return choose(open_floor, ml.predict(rec, v, t, open_floor), gate_ok, base_settings).level

    if (ml.__doc__ or "").startswith("STUB"):  # exact values only hold for the Phase 0 priors
        assert decide_for("walk-in") == 4
        assert decide_for("brought by family") == "ABSTAIN"
    floor2 = RuleFloor(max_allowed_level=2, hits=[], level1_fired=False)
    rec = make_record()
    model = ml.predict(rec, clean_vitals(rec, base_settings), text.analyse(rec, base_settings), floor2)
    assert choose(floor2, model, gate_ok, base_settings).level == 2


def test_route_and_flags(base_settings: Settings) -> None:
    rec = make_record(age_years=6)
    v, t = clean_vitals(rec, base_settings), text.analyse(rec, base_settings)
    model = ml.predict(rec, v, t, RuleFloor(max_allowed_level=5, hits=[], level1_fired=False))
    assert route(rec, t, model, 1, base_settings) == "Emergency/Casualty"
    assert route(rec, t, model, "ABSTAIN", base_settings) == ""
    assert route(rec, t, model, 4, base_settings) in base_settings.departments.departments
    assert merge(t, model, v, 4, base_settings) == []


# ----------------------------------------------------------------------------- A: pipeline, output, CLI
def test_pipeline_single_record() -> None:
    result = triage(make_record(chief_complaint="OPD", bp_systolic=None, bp_diastolic=None,
                                pulse_bpm=None, spo2_pct=None))  # fmt: skip
    assert result.level == "ABSTAIN"
    assert result.department == ""
    assert result.explanation is not None
    assert result.latency_ms < 1000
    assert {"pipeline", "config", "models"} <= set(result.versions)


def test_pipeline_frame_respects_floor_and_departments(synthetic_env: Settings) -> None:
    df = read_intake_csv(synthetic_env.data_path("intake_train"))
    for r in triage_frame(df):
        if r.level != "ABSTAIN":
            assert r.level <= r.rule_floor.max_allowed_level
        if r.level in (1, 2):
            assert r.department == "Emergency/Casualty"
        assert set(r.red_flags) <= set(synthetic_env.rules.red_flag_codes)


def test_output_passes_official_loader(synthetic_env: Settings, tmp_path: Path) -> None:
    intake = synthetic_env.data_path("intake_test")
    path = write_submission(triage_frame(read_intake_csv(intake)), tmp_path / "H1_predictions.csv")
    assert validate_submission(path, intake, synthetic_env) == []
    sub = _load_official_evaluator().load_submission(str(path))  # type: ignore[attr-defined]
    assert len(sub) == 60


def test_validator_catches_bad_rows(synthetic_env: Settings, tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    bad.write_text(
        "visit_id,triage_level,department,red_flags,confidence\n"
        "A,7,General Medicine,,\nA,2,Nowhere,RF_FAKE,1.5\nB,3,,,\n",
        encoding="utf-8",
    )
    problems = " | ".join(validate_submission(bad, None, synthetic_env))
    for expected in ("triage_level", "duplicate", "department", "red-flag", "confidence"):
        assert expected in problems


def test_cli_run_holdout_end_to_end(synthetic_env: Settings) -> None:
    assert cli.main(["run", "--split", "holdout"]) == 0
    runs = [p for p in synthetic_env.resolved_results_dir.iterdir() if p.is_dir()]
    assert len(runs) == 1
    score = json.loads((runs[0] / "score.json").read_text(encoding="utf-8"))
    assert -0.6 <= score["primary_score"] <= 1.0
    ladder = pd.read_csv(synthetic_env.resolved_results_dir / "ladder.csv")
    assert ladder.loc[0, "split"] == "holdout"


# ----------------------------------------------------------------------------- API examples (D's mocks)
def test_api_examples_match_contracts() -> None:
    examples = sorted((FULL_CODE_DIR / "docs" / "api" / "examples").glob("triage_*.json"))
    assert examples
    for path in examples:
        TriageResult.model_validate(json.loads(path.read_text(encoding="utf-8")))
