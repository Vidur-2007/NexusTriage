"""Versioned model bundles, deterministic evidence cache and atomic publication (Part B)."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import yaml

from nexus.config import BACKEND_DIR, Settings
from nexus.ml.blend import combine
from nexus.ml.calibrate import Calibrator
from nexus.ml.features import FeatureEncoder, FeatureFrame, build_features
from nexus.ml.registry import FloatArray, Model, emergency_probability
from nexus.ml.tasks import TaskHead, prepare


def feature_signature(cfg: Settings) -> str:
    """Invalidate deterministic evidence when its code or non-model configuration changes.

    Line endings are normalised (CRLF -> LF) before hashing, so a Windows checkout with
    ``core.autocrlf`` and a Linux or macOS clone of the same commit give the same signature.
    """
    digest = hashlib.sha256()
    sources = [Path(__file__).with_name("features.py")]
    sources.extend((BACKEND_DIR / "nexus" / "text").rglob("*.py"))
    sources.extend(BACKEND_DIR / "nexus" / f"{name}.py" for name in ("vitals", "rules", "contracts"))
    for path in sorted(sources):
        digest.update(_text_bytes(path))
    for path in sorted(cfg.config_dir.rglob("*.yaml")):
        relative = path.relative_to(cfg.config_dir)
        if path.stem in ("vitals", "rules") or relative.parts[0] in ("text", "lexicon"):
            digest.update(_text_bytes(path))
    return digest.hexdigest()


def _text_bytes(path: Path) -> bytes:
    """File bytes with CRLF line endings converted to LF, independent of the checkout."""
    return path.read_bytes().replace(b"\r\n", b"\n")


def cached_features(df: pd.DataFrame, cfg: Settings) -> FeatureFrame:
    """Cache raw evidence only; fitted text encoders are never shared across folds."""
    digest = hashlib.sha256(feature_signature(cfg).encode())
    digest.update(df.to_json(orient="split", date_format="iso").encode())
    path = cfg.resolved_models_dir / "cache" / f"{digest.hexdigest()}.joblib"
    if path.is_file():
        result: FeatureFrame = joblib.load(path)
        return result
    result = build_features(df, cfg=cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(result, path, compress=3)
    return result


@dataclass
class Bundle:
    """Trusted local artifacts; joblib files must never come from untrusted uploads."""

    version: str
    encoder: FeatureEncoder
    models: dict[str, Model]
    calibrators: dict[str, Calibrator]
    weights: dict[str, float]
    cat_columns: list[str]
    signature: str
    severity_priors: dict[str, float]
    heads: dict[str, TaskHead] = field(default_factory=dict)
    stacker: Any = None
    stacker_names: list[str] = field(default_factory=list)
    conformal: Any = None
    neighbors: Any = None
    fit_samples: list[dict[str, Any]] = field(default_factory=list)
    conformal_records: Any = None
    audit: dict[str, Any] = field(default_factory=dict)

    def probabilities(
        self, frame: FeatureFrame, names: list[str], inputs: Mapping[str, Any] | None = None
    ) -> FloatArray:
        """Calibrated emergency probabilities for each enabled, trained estimator."""
        unknown = set(names) - self.models.keys()
        if unknown:
            raise ValueError(f"Models not present in artifact; retrain first: {sorted(unknown)}")
        prepared = inputs or prepare(frame, self.encoder, self.cat_columns)
        result = []
        for name in names:
            values = prepared[name]
            raw = emergency_probability(self.models[name], values)
            result.append(self.calibrators[name].predict(raw))
        return np.asarray(np.column_stack(result), dtype=float)

    def predict(
        self,
        frame: FeatureFrame,
        names: list[str],
        method: str,
        weights_override: dict[str, float] | None = None,
        inputs: Mapping[str, Any] | None = None,
    ) -> tuple[FloatArray, FloatArray, FloatArray]:
        """Return blend, individual scores and weights; renormalise disabled votes."""
        probabilities = self.probabilities(frame, names, inputs)
        weights = np.asarray([(weights_override or self.weights)[n] for n in names], dtype=float)
        if not np.isfinite(weights).all() or np.any(weights < 0):
            raise ValueError("Model weights must be finite and nonnegative")
        weights = weights / weights.sum() if weights.sum() else np.full(len(names), 1 / len(names))
        if method == "stacking":
            from nexus.ml.stacking import meta_features

            if self.stacker is None or not set(self.stacker_names).issubset(names):
                raise ValueError("Stacker model list changed; retrain or select weighted_average")
            columns = [names.index(name) for name in self.stacker_names]
            return (
                emergency_probability(self.stacker, meta_features(probabilities[:, columns], frame)),
                probabilities,
                weights,
            )
        return combine(probabilities, weights, method), probabilities, weights


def publish(bundle: Bundle, manifest: dict[str, Any], cfg: Settings) -> None:
    """Publish manifest last so readers never see a partially written model bundle."""
    directory = cfg.resolved_models_dir / bundle.version
    directory.mkdir(parents=True, exist_ok=False)
    artifact = directory / "bundle.joblib"
    joblib.dump(bundle, artifact, compress=3)
    manifest["artifact"] = artifact.relative_to(cfg.resolved_models_dir).as_posix()
    manifest["artifact_sha256"] = hashlib.sha256(artifact.read_bytes()).hexdigest()
    save_manifest(manifest, cfg)


def save_manifest(manifest: dict[str, Any], cfg: Settings) -> None:
    """Atomically replace metadata; no model binaries or dataset contents enter Git."""
    path = cfg.resolved_models_dir / "manifest.yaml"
    temporary = path.with_suffix(".yaml.tmp")
    temporary.write_text(yaml.safe_dump(manifest, sort_keys=False), encoding="utf-8")
    os.replace(temporary, path)


def write_json(path: Path, payload: Any) -> None:
    """Write portable strict JSON; reject NaN metrics rather than exporting invalid reports."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8"
    )
