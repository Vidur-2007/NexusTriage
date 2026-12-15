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
    assert {v.model for v in out[0].votes} == {"logreg", "lightgbm"}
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
    options["blend_weights"] = {"logreg": 0, "lightgbm": 0, "catboost": 1}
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


def test_candidate_comparison_restores_configuration_after_failure(base_settings, tmp_path, monkeypatch):
    import yaml

    from nexus.ml import compare

    original = yaml.safe_dump(base_settings.models)
    path = tmp_path / "models.yaml"
    path.write_text(original)
    cfg = base_settings.model_copy(update={"config_dir": tmp_path})
    monkeypatch.setattr(compare, "get_settings", lambda: cfg)
    from types import SimpleNamespace

    monkeypatch.setattr(compare.subprocess, "run", lambda *args, **kwargs: SimpleNamespace(returncode=1))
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
