"""F10 input quality, unusual-input warning and contradictions (docs/specs/features/01-LAPTOP-1-SPEC.md F10)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import get_settings
from nexus.contracts import Explanation, SimilarCase, TriageResult
from nexus.features.l1.quality import POOR_LOW_LEVEL, assess_quality, contradictions
from nexus.pipeline import triage
from tests.conftest import make_record

NO_VITALS = {"bp_systolic": None, "bp_diastolic": None, "pulse_bpm": None, "temp_c": None, "spo2_pct": None}


@pytest.fixture
def cfg() -> dict[str, Any]:
    quality: dict[str, Any] = get_settings().features["quality"]
    return quality


def _ids(fields: dict[str, Any], cfg: dict[str, Any]) -> set[str]:
    record = make_record(**fields)
    return {c.id for c in contradictions(record, triage(record, explain=False), cfg)}


# rule id, a form that should fire it, a near-identical form that should not
CASES = [
    ("C.PREG_MALE", {"sex": "M", "pregnant": "Y"}, {"sex": "F", "pregnant": "Y", "age_years": 25}),
    ("C.PREG_AGE", {"sex": "F", "pregnant": "Y", "age_years": 60}, {"sex": "F", "pregnant": "Y", "age_years": 25}),
    ("C.PREG_AGE", {"sex": "F", "pregnant": "Y", "age_years": 8}, {"sex": "F", "pregnant": "N", "age_years": 8}),
    ("C.MONTHS_AGE", {"age_years": 3, "age_months": 40}, {"age_years": 1, "age_months": 14}),
    ("C.BP_ORDER", {"bp_systolic": 80, "bp_diastolic": 120}, {"bp_systolic": 120, "bp_diastolic": 80}),
    ("C.BP_ORDER", {"bp_systolic": 90, "bp_diastolic": 90}, {"bp_systolic": None, "bp_diastolic": 90}),
    ("C.FEVER_NO_TEMP", {"chief_complaint": "bukhar 3 din se", "temp_c": 36.5},
     {"chief_complaint": "bukhar 3 din se", "temp_c": 38.6}),
    ("C.FEVER_NO_TEMP", {"chief_complaint": "fever and body ache", "temp_c": 36.8},
     {"chief_complaint": "knee pain and body ache", "temp_c": 36.8}),
    ("C.UNCONSCIOUS_WALK", {"chief_complaint": "behosh hai, jawab nahi de raha", "arrival_mode": "walk-in"},
     {"chief_complaint": "behosh hai, jawab nahi de raha", "arrival_mode": "ambulance-referred"}),
    ("C.CHILD_WORDS_ADULT", {"chief_complaint": "mera bachcha ro raha hai", "age_years": 30},
     {"chief_complaint": "mera bachcha ro raha hai", "age_years": 5}),
]  # fmt: skip


@pytest.mark.parametrize(("rule", "fires", "quiet"), CASES, ids=[c[0] for c in CASES])
def test_each_contradiction_fires_and_stays_quiet(
    rule: str, fires: dict[str, Any], quiet: dict[str, Any], cfg: dict[str, Any]
) -> None:
    assert rule in _ids(fires, cfg)
    assert rule not in _ids(quiet, cfg)


def test_every_configured_rule_is_covered_and_messages_fill_in(cfg: dict[str, Any]) -> None:
    assert {r["id"] for r in cfg["contradictions"]} == {c[0] for c in CASES}
    record = make_record(sex="F", pregnant="Y", age_years=60, bp_systolic=80, bp_diastolic=120)
    found = {c.id: c for c in contradictions(record, triage(record, explain=False), cfg)}
    assert found["C.PREG_AGE"].message == "Pregnant marked at age 60"
    assert found["C.BP_ORDER"].message == "Diastolic 120 is not below systolic 80"
    assert found["C.BP_ORDER"].fields == ["bp_systolic", "bp_diastolic"]
    assert _ids({}, cfg) == set()  # a clean form has none


def test_unknown_condition_is_a_config_error(cfg: dict[str, Any]) -> None:
    bad = {**cfg, "contradictions": [{"id": "C.X", "when": {"moon_phase": "full"}, "say": "?"}]}
    record = make_record()
    with pytest.raises(ValueError, match="moon_phase"):
        contradictions(record, triage(record, explain=False), bad)


# --- score bands -----------------------------------------------------------------------------------------


def test_complete_form_is_good(cfg: dict[str, Any]) -> None:
    record = make_record()
    report = assess_quality(record, triage(record), cfg)
    assert (report.score, report.band) == (100.0, "good")
    assert report.items == []


def test_missing_vitals_and_short_complaint_is_check(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="knee pain", pulse_bpm=None, spo2_pct=None)
    report = assess_quality(record, triage(record), cfg)
    assert report.score == 70.0  # 2 vitals x 10, short complaint 10
    assert report.band == "check"
    assert {i.code for i in report.items} == {
        "Q.MISSING.pulse_bpm",
        "Q.MISSING.spo2_pct",
        "Q.COMPLAINT_SHORT",
    }
    assert next(i for i in report.items if i.code == "Q.MISSING.spo2_pct").fields == ["spo2_pct"]


def test_empty_form_is_poor_and_never_changes_the_level(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="OPD", **NO_VITALS)
    result = triage(record)
    report = assess_quality(record, result, cfg)
    assert report.score == 15.0  # 4 vitals x 10, junk 35, unknown language 10
    assert report.band == "poor"
    assert result.level == "ABSTAIN"  # already sent to the nurse: no "check before accepting" line
    assert all(i.code != "Q.POOR_LOW_LEVEL" for i in report.items)


def test_poor_form_with_a_low_level_warns_first(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="pain", pulse_bpm=999, spo2_pct=999, temp_c=None, sex="M", pregnant="Y",
                         **{"bp_systolic": None, "bp_diastolic": None})  # fmt: skip
    result = triage(record).model_copy(update={"level": 4})
    report = assess_quality(record, result, cfg)
    assert report.band == "poor"
    assert report.items[0].message == POOR_LOW_LEVEL
    assert {"Q.IMPLAUSIBLE.pulse_bpm", "Q.IMPLAUSIBLE.spo2_pct", "C.PREG_MALE"} <= {
        i.code for i in report.items
    }


def test_fahrenheit_is_noted_not_penalised(cfg: dict[str, Any]) -> None:
    record = make_record(temp_c=102.7)
    report = assess_quality(record, triage(record), cfg)
    (item,) = report.items
    assert (item.code, item.severity, item.penalty) == ("Q.RECOVERED.temp_c", "info", 0.0)
    assert "39.3" in item.message


# --- unusual input -----------------------------------------------------------------------------------------


def _with_similarity(result: TriageResult, similarity: float | None) -> TriageResult:
    cases = [] if similarity is None else [
        SimilarCase(visit_id="OPD-FIT", complaint="x", level=4, red_flags=[], similarity=similarity)
    ]  # fmt: skip
    ex = Explanation(reasons=[], shap_top=[], counterfactuals=[], similar_cases=cases, conformal_set=[],
                     agreement="", confidence_band="Low")  # fmt: skip
    model = result.model.model_copy(update={"blend_method": "weighted_average"})
    return result.model_copy(update={"explanation": ex, "model": model})


def test_gibberish_is_unusual(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="xqzv blorpt kkkk wwww")
    base = triage(record, explain=False)
    threshold = cfg["ood_similarity_threshold"]
    assert threshold > 0.3  # written by tools/quality_reference.py from the holdout
    low = assess_quality(record, _with_similarity(base, 0.05), cfg)
    assert low.ood.unusual
    assert any(i.code == "Q.OOD" for i in low.items)
    none = assess_quality(record, _with_similarity(base, None), cfg)  # no neighbour at all
    assert (none.ood.similarity, none.ood.unusual) == (0.0, True)
    usual = assess_quality(record, _with_similarity(base, threshold + 0.1), cfg)
    assert not usual.ood.unusual
    unknown = assess_quality(record, base, cfg)  # no explanation (or stub models): nothing to compare with
    assert (unknown.ood.similarity, unknown.ood.unusual) == (None, False)
    assert unknown.ood.note


def test_gibberish_is_unusual_with_the_real_models(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="xqzv blorpt kkkk wwww")
    result = triage(record)
    if result.model.blend_method == "stub":
        pytest.skip("needs the trained model bundle (fitted similar-case index)")
    report = assess_quality(record, result, cfg)
    assert report.ood.unusual, report.ood
    usual = assess_quality(make_record(), triage(make_record()), cfg)
    assert not usual.ood.unusual, usual.ood


# --- API -------------------------------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "quality.db")) as c:
        yield c


def test_endpoint_reads_the_stored_visit_and_leaves_the_queue_alone(client: TestClient) -> None:
    form = make_record(visit_id="OPD-Q0001", bp_systolic=80, bp_diastolic=120).model_dump(mode="json")
    level = client.post("/api/triage", json=form).json()["level"]
    report = client.get("/api/quality/OPD-Q0001").json()
    assert report["band"] in ("good", "check")
    assert [c["id"] for c in report["contradictions"]] == ["C.BP_ORDER"]
    (item,) = [q for q in client.get("/api/queue").json() if q["visit_id"] == "OPD-Q0001"]
    assert str(item["level"]) == str(level)
    assert client.get("/api/quality/OPD-NOPE").status_code == 404


def test_swapped_bp_is_noted_once(cfg: dict[str, Any]) -> None:
    record = make_record(bp_systolic=80, bp_diastolic=120)
    items = {i.code: i for i in assess_quality(record, triage(record), cfg).items}
    assert items["Q.RECOVERED.bp"].message.count("120/80") == 1
    assert "C.BP_ORDER" in items  # the form still contradicts itself, even though cleaning fixed it
