"""Part B emergency ensemble, with explicit priors when model binaries are absent.

Public functions: ``predict(rec, vitals, text, floor) -> ModelOutput`` and the batch
``predict_frame(df) -> list[ModelOutput]`` (master spec Sections 4 and 7).
Phase 1 trains emergency only. Severity priors and A+C routing/flags are explicit
temporary fallbacks. Safety floors and expected-cost choices remain with Part A.
"""

from __future__ import annotations

import hashlib
import logging
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import joblib
import numpy as np
import pandas as pd
import yaml

from nexus.config import Settings, get_settings
from nexus.contracts import CleanVitals, IntakeRecord, ModelOutput, ModelVote, RuleFloor, TextAnalysis
from nexus.ml.artifacts import Bundle, feature_signature
from nexus.ml.features import FeatureFrame, build_features
from nexus.ml.registry import enabled_names
from nexus.ml.request_context import remember
from nexus.ml.tasks import prepare

log = logging.getLogger(__name__)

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
    """Predict one visit using the same feature encoder as training and batch inference."""
    cfg = get_settings()
    bundle = _bundle(cfg)
    if bundle is None:
        return _stub_output(rec.arrival_mode)
    frame = build_features(pd.DataFrame(), [text], [vitals], cfg=cfg, records=[rec], floors=[floor])
    output = _outputs(frame, bundle, cfg)[0]
    remember([rec], [output])
    return output


def predict_frame(df: pd.DataFrame) -> list[ModelOutput]:
    """Predict all visits in one vectorised estimator call per model."""
    if df.empty:
        return []
    cfg = get_settings()
    bundle = _bundle(cfg)
    if bundle is None:
        return [_stub_output(str(mode)) for mode in df["arrival_mode"]]
    from nexus.pipeline import records_from_frame

    outputs = _outputs(build_features(df, cfg=cfg), bundle, cfg)
    remember(records_from_frame(df), outputs)
    return outputs


@lru_cache(maxsize=2)
def _load(path: str, modified: int, config_hash: str) -> Bundle | None:
    del modified, config_hash  # cache invalidation keys
    manifest_path = Path(path)
    manifest: dict[str, Any] = yaml.safe_load(manifest_path.read_text()) or {}
    artifact_name = manifest.get("artifact")
    if not artifact_name:
        return None
    artifact = (manifest_path.parent / artifact_name).resolve()
    if not artifact.is_relative_to(manifest_path.parent.resolve()):
        raise ValueError("Model artifact must be inside the configured models directory")
    if not artifact.is_file():
        log.warning("Model binaries absent; run python -m nexus train. Using stub priors.")
        return None
    if hashlib.sha256(artifact.read_bytes()).hexdigest() != manifest.get("artifact_sha256"):
        raise ValueError("Model artifact checksum mismatch; rebuild models")
    bundle: Bundle = joblib.load(artifact)
    if bundle.signature != feature_signature(get_settings()):
        raise ValueError("Text/vitals feature code or configuration changed; retrain models")
    svd = getattr(bundle.encoder, "svd", None)
    if svd is not None:
        # transform() multiplies by components_.T; Fortran order makes that view C-contiguous, so
        # sparse @ dense no longer copies the whole matrix on every request. Values are unchanged.
        svd.components_ = np.asfortranarray(svd.components_)
    return bundle


def _bundle(cfg: Settings) -> Bundle | None:
    path = cfg.resolved_models_dir / "manifest.yaml"
    if not path.is_file():
        return None
    return _load(str(path), path.stat().st_mtime_ns, cfg.config_hash)


def _outputs(frame: FeatureFrame, bundle: Bundle, cfg: Settings) -> list[ModelOutput]:
    names = enabled_names(cfg.models)
    method = str(cfg.models.get("blend_method", "weighted_average"))
    inputs = prepare(frame, bundle.encoder, bundle.cat_columns)
    probabilities, per_model, weights = bundle.predict(
        frame, names, method, cfg.models.get("blend_weights"), inputs
    )
    active_names = set(names)
    head_values = {
        name: head.predict(inputs, active_names)
        for name, head in bundle.heads.items()
        if active_names.intersection(head.models)
    }
    outputs = []
    for row, p in enumerate(probabilities):
        active_weights = weights
        if method == "safety_max":
            active_weights = np.asarray(per_model[row] == per_model[row].max(), dtype=float)
            active_weights /= active_weights.sum()
        severity = {k: bundle.severity_priors[k] for k in ("3", "4", "5")}
        if "severity" in head_values:
            severity = dict.fromkeys(("3", "4", "5"), 0.0)
            for col, label in enumerate(bundle.heads["severity"].classes):
                severity[label] = float(head_values["severity"][row, col])
        departments = {"General Medicine": 1.0}
        if "department" in head_values:
            departments = {
                label: float(head_values["department"][row, col])
                for col, label in enumerate(bundle.heads["department"].classes)
            }
        votes = [
            ModelVote(model=n, p_emergency=float(per_model[row, i]), weight=float(active_weights[i]))
            for i, n in enumerate(names)
        ]
        if method == "stacking":
            votes = [v.model_copy(update={"weight": 0.0}) for v in votes]
            votes.append(ModelVote(model="stacker", p_emergency=float(p), weight=1.0))
        outputs.append(
            ModelOutput(
                p_emergency=float(p),
                p_level_given_non_emergency=severity,
                dept_probs=departments,
                flag_probs={
                    name.split(":", 1)[1]: float(values[row, 1])
                    for name, values in head_values.items()
                    if name.startswith("flag:")
                },
                votes=votes,
                blend_method=method,
                manifest_version=bundle.version,
            )
        )
    return outputs


__all__ = ["predict", "predict_frame"]
