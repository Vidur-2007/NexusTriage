"""STUB owned by Part B. Replace on branch part-b/ml-xai.

Public functions: ``predict(rec, vitals, text, floor) -> ModelOutput`` and the batch
``predict_frame(df) -> list[ModelOutput]`` (master spec Sections 4 and 7).
Stub behaviour: P(emergency) from arrival mode only (0.019 walk-in / 0.16 brought by family /
0.30 ambulance-referred), P(3/4/5 | not emergency) = train priors 0.192 / 0.470 / 0.338,
department General Medicine 1.0, no flag probabilities, ``blend_method="stub"``.
"""

from __future__ import annotations

from typing import Literal

import pandas as pd

from nexus.contracts import CleanVitals, IntakeRecord, ModelOutput, ModelVote, RuleFloor, TextAnalysis

STUB_P_EMERGENCY: dict[str, float] = {
    "walk-in": 0.019,
    "brought by family": 0.16,
    "ambulance-referred": 0.30,
}
STUB_P_LEVEL_GIVEN_NON_EMERGENCY: dict[Literal["3", "4", "5"], float] = {"3": 0.192, "4": 0.470, "5": 0.338}
STUB_MANIFEST_VERSION = "stub"


def _stub_output(arrival_mode: str) -> ModelOutput:
    p = STUB_P_EMERGENCY.get(arrival_mode, STUB_P_EMERGENCY["walk-in"])
    return ModelOutput(
        p_emergency=p,
        p_level_given_non_emergency=dict(STUB_P_LEVEL_GIVEN_NON_EMERGENCY),
        dept_probs={"General Medicine": 1.0},
        flag_probs={},
        votes=[ModelVote(model="stub_prior", p_emergency=p, weight=1.0)],
        blend_method="stub",
        manifest_version=STUB_MANIFEST_VERSION,
    )


def predict(rec: IntakeRecord, vitals: CleanVitals, text: TextAnalysis, floor: RuleFloor) -> ModelOutput:
    """Stub single-record prediction from arrival-mode priors."""
    return _stub_output(rec.arrival_mode)


def predict_frame(df: pd.DataFrame) -> list[ModelOutput]:
    """Stub batch prediction: one ModelOutput per row of an intake frame (pack columns)."""
    return [_stub_output(str(mode)) for mode in df["arrival_mode"]]


__all__ = ["predict", "predict_frame"]
