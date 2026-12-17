"""Small offline integration tests for Part B; no official pack or model download required."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from nexus import ml
from nexus.config import Settings
from nexus.ml.artifacts import Bundle, feature_signature, publish
from nexus.ml.blend import combine, learn_weights
from nexus.ml.calibrate import Calibrator, cross_calibrate
from nexus.ml.data import load_split
from nexus.ml.features import FeatureEncoder, build_features
from nexus.ml.registry import enabled_names
from nexus.ml.train import fit_bundle
from nexus.pipeline import records_from_frame


@pytest.fixture(scope="module")
def trained(
    synthetic_data_dir: Path, base_settings: Settings, tmp_path_factory: pytest.TempPathFactory
) -> tuple[Bundle, Settings, pd.DataFrame, dict[str, Any]]:
    options = copy.deepcopy(base_settings.models)
    options.pop("blend_weights", None)
    for model in options["models"].values():
        model["enabled"] = True
    options["folds"] = 2
    options["threads"] = 1
    options["features"] = {
        "min_df": 1,
        "char_max_features": 800,
        "word_max_features": 300,
        "history_max_features": 100,
    }
    options["models"]["logreg"]["max_iter"] = 1000
    options["models"]["lightgbm"].update(n_estimators=8, min_child_samples=3)
    options["models"]["catboost"].update(iterations=8, depth=3)
    options["models"]["xgboost"].update(n_estimators=8, max_depth=3)
    options["models"]["ebm"].update(max_rounds=8, outer_bags=1, smoothing_rounds=0)
    options["experiments"] = {"cost_weighted": False}
    options["features"]["svd_components"] = 4
    cfg = base_settings.model_copy(
        update={
            "data_dir": synthetic_data_dir,
            "models_dir": tmp_path_factory.mktemp("tiny-models"),
            "models": options,
        }
    )
    train, valid = load_split(cfg)
    bundle, audit = fit_bundle(train, cfg, version="fixture")
    publish(bundle, {"version": bundle.version}, cfg)
    return bundle, cfg, valid, audit


def test_feature_and_prediction_parity(trained, monkeypatch):
    bundle, cfg, valid, _ = trained
    monkeypatch.setattr(ml, "get_settings", lambda: cfg)
    ml._load.cache_clear()
    batch = ml.predict_frame(valid.head(8))
    frame = build_features(valid.head(8), cfg=cfg)
    encoder = bundle.encoder
    for i, record in enumerate(records_from_frame(valid.head(8))):
        single = build_features(
            pd.DataFrame(),
            [frame.analyses[i]],
            [frame.vitals[i]],
            cfg=cfg,
            records=[record],
            floors=[frame.floors[i]],
        )
        np.testing.assert_allclose(encoder.transform(single).toarray(), encoder.transform(frame)[i].toarray())
        prediction = ml.predict(record, frame.vitals[i], frame.analyses[i], frame.floors[i])
        assert prediction.p_emergency == pytest.approx(batch[i].p_emergency)
        assert sum(prediction.p_level_given_non_emergency.values()) == pytest.approx(1)
        assert prediction.manifest_version == "fixture"


def test_oof_days_are_disjoint_and_before_holdout(trained):
    _, _, _, audit = trained
    folds = [set(f["validation_days"]) for f in audit["folds"]]
    assert len(folds) == 2
    assert not folds[0] & folds[1]
    assert max(set.union(*folds)) <= "2026-08-22"


def test_yaml_disable_changes_votes_without_code_change(trained, monkeypatch):
    _, cfg, valid, _ = trained
    options = copy.deepcopy(cfg.models)
    options["models"]["catboost"]["enabled"] = False
    active = cfg.model_copy(update={"models": options})
    monkeypatch.setattr(ml, "get_settings", lambda: active)
    ml._load.cache_clear()
    out = ml.predict_frame(valid.head(2))
    assert {v.model for v in out[0].votes} == {
        "logreg",
        "lightgbm",
        "xgboost",
        "cost_weighted_lightgbm",
        "ebm",
    }
    assert sum(v.weight for v in out[0].votes) == pytest.approx(1)


def test_safety_max_votes_identify_the_models_that_supplied_the_maximum(trained, monkeypatch):
    _, cfg, valid, _ = trained
    options = copy.deepcopy(cfg.models)
    options["blend_method"] = "safety_max"
    active = cfg.model_copy(update={"models": options})
    monkeypatch.setattr(ml, "get_settings", lambda: active)
    ml._load.cache_clear()
    for output in ml.predict_frame(valid.head(4)):
        assert output.p_emergency == pytest.approx(max(v.p_emergency for v in output.votes))
        assert sum(v.weight for v in output.votes) == pytest.approx(1)
        assert all(v.weight == 0 for v in output.votes if v.p_emergency < output.p_emergency)


def test_configured_single_model_selection_matches_that_models_probability(trained, monkeypatch):
    _, cfg, valid, _ = trained
    options = copy.deepcopy(cfg.models)
    options["blend_method"] = "weighted_average"
    options["blend_weights"] = {name: float(name == "catboost") for name in options["models"]}
    active = cfg.model_copy(update={"models": options})
    monkeypatch.setattr(ml, "get_settings", lambda: active)
    ml._load.cache_clear()
    for output in ml.predict_frame(valid.head(4)):
        cat = next(vote for vote in output.votes if vote.model == "catboost")
        assert output.p_emergency == pytest.approx(cat.p_emergency)
        assert cat.weight == 1


def test_missing_binaries_fall_back_and_empty_batch_works(base_settings, tmp_path, monkeypatch):
    cfg = base_settings.model_copy(update={"models_dir": tmp_path})
    (tmp_path / "manifest.yaml").write_text("artifact: missing/bundle.joblib\n")
    monkeypatch.setattr(ml, "get_settings", lambda: cfg)
    assert ml.predict_frame(pd.DataFrame()) == []
    from tests.conftest import make_record

    frame = pd.DataFrame([make_record().model_dump(mode="json")])
    assert ml.predict_frame(frame)[0].blend_method == "stub"


def test_text_encoder_does_not_learn_holdout_vocabulary(trained):
    _, cfg, valid, _ = trained
    frame = build_features(valid.head(10), cfg=cfg)
    encoder = FeatureEncoder(cfg.models["features"]).fit(frame)
    before = dict(encoder.word.vocabulary_)
    changed = build_features(valid.head(1).assign(chief_complaint="uniquelyunseenvalidationtoken"), cfg=cfg)
    encoder.transform(changed)
    assert encoder.word.vocabulary_ == before
    assert "uniquelyunseenvalidationtoken" not in before


def test_calibration_and_blend_invariants():
    raw = np.linspace(0, 1, 60)
    truth = (raw > 0.6).astype(int)
    calibrated = Calibrator().fit(raw, truth).predict(np.linspace(-1, 2, 100))
    assert np.all(np.diff(calibrated) >= 0)
    assert np.all((calibrated >= 0) & (calibrated <= 1))
    cross, fitted = cross_calibrate(raw, truth, np.arange(60) % 3)
    assert np.isfinite(cross).all()
    assert fitted.predict(raw).shape == raw.shape
    probabilities = np.column_stack([raw, raw**2])
    weights = learn_weights(probabilities, truth)
    assert np.all(weights >= 0)
    assert weights.sum() == pytest.approx(1)
    maximum = combine(probabilities, weights, "safety_max")
    assert np.all(maximum[:, None] >= probabilities)
    with pytest.raises(ValueError, match="nonnegative"):
        combine(probabilities, np.array([-1.0, 2.0]))


def test_label_join_is_by_id_and_rejects_missing_labels(synthetic_data_dir, base_settings, tmp_path):
    intake = pd.read_csv(synthetic_data_dir / "intake_train.csv")
    labels = pd.read_csv(synthetic_data_dir / "train_labels.csv").sample(frac=1, random_state=42)
    intake.to_csv(tmp_path / "intake_train.csv", index=False)
    labels.to_csv(tmp_path / "train_labels.csv", index=False)
    cfg = base_settings.model_copy(update={"data_dir": tmp_path})
    train, holdout = load_split(cfg)
    assert set(train.visit_id).isdisjoint(holdout.visit_id)
    expected = labels.set_index("visit_id")["true_emergency"]
    assert train["true_emergency"].tolist() == expected.loc[train.visit_id].tolist()
    labels.iloc[:-1].to_csv(tmp_path / "train_labels.csv", index=False)
    with pytest.raises(ValueError, match="exactly one label"):
        load_split(cfg)


def test_feature_cache_signature_ignores_model_toggles(base_settings):
    original = feature_signature(base_settings)
    changed = base_settings.model_copy(update={"models": {"models": {}}})
    assert feature_signature(changed) == original
    with pytest.raises(ValueError, match="at least one"):
        enabled_names(changed.models)


def test_feature_signature_ignores_line_endings(base_settings, tmp_path):
    def copy_config(name: str, newline: bytes) -> Settings:
        target = tmp_path / name
        for path in base_settings.config_dir.rglob("*.yaml"):
            out = target / path.relative_to(base_settings.config_dir)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", newline))
        return base_settings.model_copy(update={"config_dir": target})

    lf, crlf = copy_config("lf", b"\n"), copy_config("crlf", b"\r\n")
    assert b"\r\n" in (crlf.config_dir / "rules.yaml").read_bytes()
    assert feature_signature(lf) == feature_signature(crlf)
    # Content changes must still invalidate the bundle.
    rules = crlf.config_dir / "rules.yaml"
    rules.write_bytes(rules.read_bytes() + b"# edited\r\n")
    assert feature_signature(lf) != feature_signature(crlf)


def test_corrupt_artifact_is_rejected(trained, tmp_path, monkeypatch):
    import yaml

    _, cfg, valid, _ = trained
    source = yaml.safe_load((cfg.resolved_models_dir / "manifest.yaml").read_text())
    (tmp_path / "bad.joblib").write_bytes(b"not a model")
    source["artifact"] = "bad.joblib"
    (tmp_path / "manifest.yaml").write_text(yaml.safe_dump(source))
    corrupted = cfg.model_copy(update={"models_dir": tmp_path})
    monkeypatch.setattr(ml, "get_settings", lambda: corrupted)
    ml._load.cache_clear()
    with pytest.raises(ValueError, match="checksum"):
        ml.predict_frame(valid.head(1))


def test_final_split_contains_all_labelled_days_but_has_no_holdout(synthetic_data_dir, base_settings):
    cfg = base_settings.model_copy(update={"data_dir": synthetic_data_dir})
    train, valid = load_split(cfg, final=True)
    assert len(train) == 200
    assert valid.empty


def test_final_mode_requires_validated_frozen_selection(trained, tmp_path):
    import yaml

    from nexus.ml.train import _final_selection

    bundle, cfg, _, _ = trained
    final_cfg = cfg.model_copy(update={"models_dir": tmp_path})
    with pytest.raises(ValueError, match="before --final"):
        _final_selection(final_cfg)
    selection = {
        "version": "selected",
        "options": cfg.models,
        "holdout_metrics": {"primary_score": 0.5},
        "weights": bundle.weights,
        "final": False,
    }
    (tmp_path / "manifest.yaml").write_text(yaml.safe_dump(selection))
    assert _final_selection(final_cfg)["weights"] == bundle.weights
    changed = copy.deepcopy(cfg.models)
    changed["models"]["lightgbm"]["n_estimators"] += 1
    with pytest.raises(ValueError, match="options changed"):
        _final_selection(final_cfg.model_copy(update={"models": changed}))


def test_candidate_comparison_restores_configuration_after_failure(trained, tmp_path, monkeypatch):
    import yaml

    from nexus.ml import compare

    bundle, fixture_cfg, _, _ = trained
    original = yaml.safe_dump(fixture_cfg.models)
    path = tmp_path / "models.yaml"
    path.write_text(original)
    cfg = fixture_cfg.model_copy(update={"config_dir": tmp_path})
    monkeypatch.setattr(compare, "get_settings", lambda: cfg)
    monkeypatch.setattr(compare, "_bundle", lambda settings: bundle)

    def failed_selection(*args, **kwargs):
        raise RuntimeError("Candidate scoring failed")

    monkeypatch.setattr(compare, "select", failed_selection)
    with pytest.raises(RuntimeError, match="Candidate scoring failed"):
        compare.main()
    assert path.read_text() == original


def test_comparison_rejects_models_fitted_on_the_holdout(base_settings, tmp_path, monkeypatch):
    from nexus.ml import compare

    (tmp_path / "manifest.yaml").write_text("final: true\n")
    cfg = base_settings.model_copy(update={"models_dir": tmp_path})
    monkeypatch.setattr(compare, "get_settings", lambda: cfg)
    with pytest.raises(ValueError, match="include the holdout"):
        compare.main()


def test_all_task_outputs_are_normalised_and_flag_heads_are_learned(trained):
    from nexus.ml.tasks import prepare

    bundle, cfg, valid, _ = trained
    frame = build_features(valid.head(6), cfg=cfg)
    inputs = prepare(frame, bundle.encoder, bundle.cat_columns)
    assert {"severity", "department"} <= bundle.heads.keys()
    assert any(name.startswith("flag:") for name in bundle.heads)
    for head in bundle.heads.values():
        values = head.predict(inputs)
        assert np.isfinite(values).all()
        assert np.all((values >= 0) & (values <= 1))
        np.testing.assert_allclose(values.sum(axis=1), 1)


@pytest.mark.parametrize("name", ["logreg", "lightgbm", "catboost", "xgboost", "ebm", "stacker"])
def test_native_shap_additivity_for_each_model(trained, name):
    from nexus.explain.shap_merge import native

    bundle, cfg, valid, _ = trained
    frame = build_features(valid.head(2), cfg=cfg)
    contributions = native(bundle, name, frame)
    np.testing.assert_allclose(
        np.asarray(contributions.values).sum(axis=1) + contributions.base, contributions.margin, atol=1e-3
    )
    assert len(contributions.names) == contributions.values.shape[1]


def test_offline_candidate_evaluation_matches_actual_pipeline(trained, monkeypatch):
    from nexus import pipeline
    from nexus.ml.evaluation import outcomes, score_results

    bundle, cfg, valid, _ = trained
    monkeypatch.setattr(ml, "get_settings", lambda: cfg)
    monkeypatch.setattr(pipeline, "get_settings", lambda: cfg)
    ml._load.cache_clear()
    intake = valid.head(12)
    frame = build_features(intake, cfg=cfg)
    outputs = ml._outputs(frame, bundle, cfg)
    candidate = outcomes(intake, frame, outputs, cfg)
    actual = pipeline.triage_frame(intake)
    assert [(r.level, r.department, r.red_flags) for r in candidate] == [
        (r.level, r.department, r.red_flags) for r in actual
    ]
    assert score_results(candidate, intake) == score_results(actual, intake)


def test_reserved_conformal_days_are_disjoint(synthetic_data_dir, base_settings):
    from nexus.ml.train import _partition

    cfg = base_settings.model_copy(update={"data_dir": synthetic_data_dir})
    train, _ = load_split(cfg)
    fitting, calibration = _partition(train, 3)
    assert set(fitting.visit_id).isdisjoint(calibration.visit_id)
    assert pd.to_datetime(fitting.arrival_ts).max() < pd.to_datetime(calibration.arrival_ts).min()
    assert len(fitting) + len(calibration) == len(train)


def test_conformal_quantile_and_empty_sets_are_honest():
    from nexus.ml.conformal import Conformal

    probabilities = np.array([[0.9, 0.1, 0, 0], [0.8, 0.2, 0, 0], [0.7, 0.3, 0, 0], [0.6, 0.4, 0, 0]])
    conformal = Conformal(alpha=0.5).fit(probabilities, np.zeros(4, dtype=int))
    assert conformal.threshold == pytest.approx(0.3)
    assert conformal.sets(np.array([[0.1, 0.1, 0.1, 0.7]])) == [["5"]]
    assert conformal.sets(np.array([[0.25, 0.25, 0.25, 0.25]])) == [[]]


def test_stacking_single_batch_parity(trained, monkeypatch):
    _bundle, cfg, valid, _ = trained
    options = copy.deepcopy(cfg.models)
    options["blend_method"] = "stacking"
    active = cfg.model_copy(update={"models": options})
    monkeypatch.setattr(ml, "get_settings", lambda: active)
    ml._load.cache_clear()
    frame = build_features(valid.head(3), cfg=cfg)
    batch = ml.predict_frame(valid.head(3))
    for i, record in enumerate(records_from_frame(valid.head(3))):
        one = ml.predict(record, frame.vitals[i], frame.analyses[i], frame.floors[i])
        assert one.p_emergency == pytest.approx(batch[i].p_emergency)
        assert next(v for v in one.votes if v.model == "stacker").weight == 1


def test_rule_floor_counterfactual_and_explanation_trace(trained, monkeypatch):
    from nexus import explain, pipeline
    from nexus.ml.postprocess import prepare_explanations
    from tests.conftest import make_record

    bundle, cfg, valid, _ = trained
    train, _ = load_split(cfg)
    prepare_explanations(bundle, train, valid.head(10), cfg)
    monkeypatch.setattr(ml, "get_settings", lambda: cfg)
    monkeypatch.setattr(explain, "get_settings", lambda: cfg)
    monkeypatch.setattr(pipeline, "get_settings", lambda: cfg)
    ml._load.cache_clear()
    # Reuse the prepared in-memory artifact so conformal and neighbors are available.
    monkeypatch.setattr(ml, "_bundle", lambda settings: bundle)
    record = make_record(chief_complaint="knee pain for 2 months", spo2_pct=88)
    result = pipeline.triage(record)
    assert result.level <= result.rule_floor.max_allowed_level
    assert result.explanation.shap_top
    assert result.explanation.reasons[0] == result.rule_floor.hits[0].reason
    assert any(result.decision.reason == reason for reason in result.explanation.reasons)
    for change in result.explanation.counterfactuals:
        if isinstance(change.new_level, int) and change.new_level > result.rule_floor.max_allowed_level:
            assert "Rule floor changed" in change.note
    fit_ids = set(train.visit_id)
    assert all(case.visit_id in fit_ids for case in result.explanation.similar_cases)
    cases = result.explanation.similar_cases
    if cases:
        count = sum(case.level in (1, 2) for case in cases)
        line = f"{count} of {len(cases)} similar past visits were emergencies"
        assert result.explanation.reasons[-2:] == [line, result.decision.reason]


def test_global_surrogate_and_shape_reports_are_real(trained):
    from nexus.explain.surrogate import surrogate_report
    from nexus.ml.postprocess import _shape_reports

    bundle, cfg, valid, _ = trained
    train, _ = load_split(cfg)
    fit, holdout = build_features(train, cfg=cfg), build_features(valid, cfg=cfg)
    surrogate = surrogate_report(bundle, fit, holdout, cfg)
    assert 0 <= surrogate["fidelity"] <= 1
    assert surrogate["depth"] <= 4
    assert surrogate["nodes"]
    ebm, pdp = _shape_reports(bundle, fit, holdout)
    assert ebm["shapes"]
    assert pdp
    assert all(len(curve["x"]) == len(curve["y"]) for curve in pdp)


def test_complete_phase3_reports_generate_from_measured_fixture(trained, tmp_path, monkeypatch):
    import json

    from nexus.ml import model_card, postprocess
    from nexus.ml import train as training
    from nexus.ml.selection import select

    bundle, cfg, valid, audit = trained
    fitting, _ = load_split(cfg)
    calibration, development = valid.head(10), valid.iloc[10:].reset_index(drop=True)
    options, comparison = select(bundle, development, build_features(development, cfg=cfg), cfg)
    selected = cfg.model_copy(update={"models": options})
    postprocess.prepare_explanations(bundle, fitting, calibration, selected)
    (tmp_path / "docs").mkdir()
    monkeypatch.setattr(model_card, "FULL_CODE_DIR", tmp_path)
    monkeypatch.setattr(postprocess, "BACKEND_DIR", tmp_path)
    monkeypatch.setattr(training, "BACKEND_DIR", tmp_path)
    manifest = training._manifest(bundle, selected, fitting, calibration, audit, False)
    report = {"version": bundle.version, "emergency": training._validation(bundle, development, selected)}
    postprocess.complete_reports(
        bundle, fitting, calibration, development, selected, manifest, report, comparison
    )
    assert (tmp_path / "docs" / "model-card.md").is_file()
    for name in ("fairness", "conformal", "surrogate", "ebm", "pdp", "validation", "missed_emergencies"):
        value = json.loads((tmp_path / "reports" / f"{name}.json").read_text())
        assert value["version"] == bundle.version
    assert report["tasks"]["severity"]["per_model"]
    assert report["tasks"]["department"]["per_model"]
    assert "shap_summary" in manifest


def test_training_cli_and_checkpoint_resume_end_to_end(trained, synthetic_data_dir, tmp_path, monkeypatch):
    import json
    import shutil

    import yaml

    from nexus.config import reload_settings
    from nexus.ml import model_card, postprocess
    from nexus.ml import train as training

    _, fixture_cfg, _, _ = trained
    config_dir = tmp_path / "config"
    shutil.copytree(fixture_cfg.config_dir, config_dir)
    (config_dir / "models.yaml").write_text(yaml.safe_dump(fixture_cfg.models))
    (tmp_path / "docs").mkdir()
    monkeypatch.setenv("NEXUS_CONFIG_DIR", str(config_dir))
    monkeypatch.setenv("NEXUS_DATA_DIR", str(synthetic_data_dir))
    monkeypatch.setenv("NEXUS_MODELS_DIR", str(tmp_path / "models"))
    monkeypatch.setenv("NEXUS_RESULTS_DIR", str(tmp_path / "results"))
    monkeypatch.setattr(training, "BACKEND_DIR", tmp_path)
    monkeypatch.setattr(postprocess, "BACKEND_DIR", tmp_path)
    monkeypatch.setattr(model_card, "FULL_CODE_DIR", tmp_path)
    reload_settings()
    ml._load.cache_clear()
    try:
        assert training.main() == 0
        manifest = yaml.safe_load((tmp_path / "models" / "manifest.yaml").read_text())
        assert manifest["stage"] == "phases-1-3"
        assert max(manifest["options"]["selection_days"]) < min(manifest["calibration_days"])
        report = json.loads((tmp_path / "reports" / "validation.json").read_text())
        assert report["conformal"]["n_evaluation"] < report["official_full_pipeline"]["n_scored"]
        assert set(report["conformal"]["evaluation_days"]).isdisjoint(manifest["calibration_days"])
        checkpoint = next((tmp_path / "models" / "cache").glob("*-trained.joblib"))

        def cannot_refit(*args, **kwargs):
            raise AssertionError("Resume must reuse fitted models")

        monkeypatch.setattr(training, "fit_bundle", cannot_refit)
        assert training.main(checkpoint=checkpoint) == 0
    finally:
        monkeypatch.undo()
        reload_settings()
        ml._load.cache_clear()


def test_disabling_models_applies_to_every_task_head(trained, monkeypatch):
    from nexus.ml.tasks import prepare

    bundle, cfg, valid, _ = trained
    options = copy.deepcopy(cfg.models)
    for name, setting in options["models"].items():
        setting["enabled"] = name == "logreg"
    active = cfg.model_copy(update={"models": options})
    monkeypatch.setattr(ml, "get_settings", lambda: active)
    ml._load.cache_clear()
    frame = build_features(valid.head(4), cfg=cfg)
    inputs = prepare(frame, bundle.encoder, bundle.cat_columns)
    output = ml._outputs(frame, bundle, active)
    expected = bundle.heads["severity"].predict(inputs, {"logreg"})
    actual = np.array([[row.p_level_given_non_emergency[k] for k in ("3", "4", "5")] for row in output])
    np.testing.assert_allclose(actual, expected)
    assert {v.model for v in output[0].votes} == {"logreg"}


def test_native_catboost_artifact_survives_repeated_save_load_cycles(trained, tmp_path):
    import joblib

    from nexus.ml.tasks import prepare

    bundle, cfg, valid, _ = trained
    frame = build_features(valid.head(3), cfg=cfg)
    inputs = prepare(frame, bundle.encoder, bundle.cat_columns)
    model = bundle.models["catboost"]
    expected = model.predict_proba(inputs["catboost"])
    for generation in range(3):
        path = tmp_path / f"cat-{generation}.joblib"
        joblib.dump(model, path)
        model = joblib.load(path)
        np.testing.assert_allclose(model.predict_proba(inputs["catboost"]), expected)


def test_arrival_prior_is_an_explainable_registered_reference():
    from nexus.ml.registry import create, enabled_names
    from nexus.ml.zoo.base import Estimator

    options = {"models": {"arrival_prior": {"enabled": True}}}
    assert enabled_names(options) == ["arrival_prior"]
    X = pd.DataFrame({"arrival_mode": ["walk-in", "walk-in", "ambulance-referred", "ambulance-referred"]})  # noqa: N806
    model = Estimator("arrival_prior", create("arrival_prior", options)).fit(X, np.array([0, 0, 1, 0]))
    proba = model.predict_proba(X)[:, 1]
    np.testing.assert_allclose(proba, [0.0, 0.0, 0.5, 0.5])
    unseen = model.predict_proba(pd.DataFrame({"arrival_mode": ["brought by family"]}))[:, 1]
    assert unseen[0] == pytest.approx(0.25)
    contributions = model.explain(X)
    assert contributions.shape == (4, 1)
    assert contributions[2, 0] > contributions[0, 0]


def test_explanation_labels_are_plain_words_for_nurses():
    from nexus.explain.shap_merge import _plain

    assert _plain("flag_count", 1) == "1 red-flag phrase matched"
    assert _plain("danger_hits", 0) == "no danger-zone findings"
    assert _plain("spo2_pct", float("nan")) == "no usable SpO2 recorded"
    assert _plain("temp_c", 39.3) == "temperature 39.3 °C"
    assert _plain("arrival_mode", "ambulance-referred") == "brought by ambulance (referred)"
    assert _plain("max_allowed_level", 2) == "safety rules require Level 2 or more urgent"
    assert _plain("context_on_insulin_or_sulfonylurea", True) == "on insulin or a sulfonylurea"
    assert _plain("unknown_column", 3) is None


def test_shap_merge_is_the_blend_weighted_sum_by_label(trained):
    from nexus.explain.shap_merge import _label, native, top_items

    bundle, cfg, valid, _ = trained
    options = dict(cfg.models, shap_candidates_per_model=10_000)
    wide = cfg.model_copy(update={"models": options})
    frame = build_features(valid.head(1).reset_index(drop=True), cfg=cfg)
    single, scope = top_items(bundle, frame, {"lightgbm": 2.0}, wide)
    assert scope == "lightgbm"
    assert [i.value for i in single] == pytest.approx(
        [i.value for i in top_items(bundle, frame, {"lightgbm": 1.0}, wide)[0]]
    )
    expected: dict[str, float] = {}
    for name, weight in (("lightgbm", 0.25), ("logreg", 0.75)):
        values = native(bundle, name, frame)
        for index, value in enumerate(np.asarray(values.values[0], dtype=float)):
            label = _label(values.names[index], frame, wide)[0]
            expected[label] = expected.get(label, 0.0) + weight * value
    items, scope = top_items(bundle, frame, {"lightgbm": 1.0, "logreg": 3.0}, wide)
    assert scope == "blend of 2 models"
    assert items
    for item in items:
        assert item.value == pytest.approx(expected[item.feature])
