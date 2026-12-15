"""Red-flag merge (primer Section 4; owner A)."""

from __future__ import annotations

from typing import Any

from nexus import text as text_stage
from nexus.config import Settings
from nexus.contracts import FlagHit, ModelOutput, TextAnalysis
from nexus.flags import merge
from nexus.vitals import clean_vitals
from tests.conftest import make_record


def model(**flag_probs: float) -> ModelOutput:
    return ModelOutput(
        p_emergency=0.5,
        p_level_given_non_emergency={"3": 0.2, "4": 0.5, "5": 0.3},
        dept_probs={"General Medicine": 1.0},
        flag_probs=flag_probs,
        votes=[],
        blend_method="stub",
        manifest_version="test",
    )


def setup(cfg: Settings, flags: tuple[str, ...] = (), **rec_kw: Any) -> tuple[TextAnalysis, Any]:
    rec = make_record(**rec_kw)
    t = text_stage.analyse(rec, cfg).model_copy(
        update={"flags": [FlagHit(code=c, source="lexicon") for c in flags]}
    )
    return t, clean_vitals(rec, cfg)


def with_thresholds(cfg: Settings, thresholds: dict[str, float]) -> Settings:
    return cfg.model_copy(update={"models": {"flag_thresholds": thresholds}})


def test_lexicon_flags_sorted_unique(base_settings: Settings) -> None:
    t, v = setup(base_settings, ("RF_SNAKEBITE", "RF_ANAPHYLAXIS", "RF_SNAKEBITE"))
    assert merge(t, model(), v, 2, base_settings) == ["RF_ANAPHYLAXIS", "RF_SNAKEBITE"]


def test_vital_flag_infant_fever(base_settings: Settings) -> None:
    t, v = setup(base_settings, age_years=0, age_months=1, temp_c=101.3)  # °F -> 38.5
    assert merge(t, model(), v, 2, base_settings) == ["RF_HIGH_FEVER_INFANT"]
    t3m, v3m = setup(base_settings, age_years=0, age_months=3, temp_c=38.5)
    assert merge(t3m, model(), v3m, 2, base_settings) == []
    tc, vc = setup(base_settings, age_years=0, age_months=1, temp_c=37.9)
    assert merge(tc, model(), vc, 2, base_settings) == []


def test_model_flags_use_thresholds(base_settings: Settings) -> None:
    t, v = setup(base_settings)
    probs = model(RF_SEPSIS_SIGNS=0.6, RF_DKA_SIGNS=0.3)
    assert merge(t, probs, v, 2, base_settings) == ["RF_SEPSIS_SIGNS"]  # policy default 0.5
    tuned = with_thresholds(base_settings, {"RF_SEPSIS_SIGNS": 0.7, "RF_DKA_SIGNS": 0.25})
    assert merge(t, probs, v, 2, tuned) == ["RF_DKA_SIGNS"]


def test_flags_dropped_on_level_3_to_5_kept_on_abstain(base_settings: Settings) -> None:
    t, v = setup(base_settings, ("RF_SNAKEBITE",))
    for level in (3, 4, 5):
        assert merge(t, model(), v, level, base_settings) == []
    assert merge(t, model(), v, "ABSTAIN", base_settings) == ["RF_SNAKEBITE"]
    assert merge(t, model(), v, 1, base_settings) == ["RF_SNAKEBITE"]
    keep = base_settings.model_copy(
        update={"policy": base_settings.policy.model_copy(update={"drop_flags_when_level_ge_3": False})}
    )
    assert merge(t, model(), v, 4, keep) == ["RF_SNAKEBITE"]


def test_unknown_codes_never_emitted(base_settings: Settings) -> None:
    t, v = setup(base_settings, ("RF_NOT_A_CODE",))
    assert merge(t, model(RF_ALSO_FAKE=0.99), v, 2, base_settings) == []
