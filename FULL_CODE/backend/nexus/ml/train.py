"""Reproducible Part B training: grouped OOF, all tasks, selection and independent calibration days."""

from __future__ import annotations

import json
import logging
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from nexus.config import BACKEND_DIR, Settings, get_settings, reload_settings
from nexus.ml.artifacts import Bundle, cached_features, publish, save_manifest, write_json
from nexus.ml.data import load_split
from nexus.ml.fitting import fit_all
from nexus.ml.registry import enabled_names
from nexus.ml.reports import emergency_metrics, reliability

log = logging.getLogger(__name__)
DRIVER_SCHEMA = 2


def fit_bundle(
    train: pd.DataFrame, cfg: Settings, *, version: str, fixed_weights: dict[str, float] | None = None
) -> tuple[Bundle, dict[str, Any]]:
    """Shared tiny-fixture and real-data training entry point; no holdout labels enter fitting."""
    return fit_all(train, cfg, version=version, fixed_weights=fixed_weights)


def _validation(bundle: Bundle, valid: pd.DataFrame, cfg: Settings) -> dict[str, Any]:
    frame = cached_features(valid, cfg)
    names = enabled_names(cfg.models)
    truth = valid.true_emergency.to_numpy(dtype=int)
    blend, probabilities, _ = bundle.predict(
        frame, names, str(cfg.models.get("blend_method", "weighted_average")), cfg.models.get("blend_weights")
    )
    per_model = {name: emergency_metrics(truth, probabilities[:, i]) for i, name in enumerate(names)}
    curves = {name: reliability(truth, probabilities[:, i]) for i, name in enumerate(names)}
    curves["blend"] = reliability(truth, blend)
    write_json(BACKEND_DIR / "reports" / "calibration.json", {"version": bundle.version, "curves": curves})
    return {"per_model": per_model, "blend": emergency_metrics(truth, blend)}


def _partition(train: pd.DataFrame, days: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    dates = pd.to_datetime(train.arrival_ts).dt.date
    unique = sorted(dates.unique())
    if days < 1 or len(unique) <= days + 1:
        raise ValueError("Need at least two fitting days plus independent conformal-calibration days")
    calibration = dates.isin(unique[-days:])
    return train.loc[~calibration].reset_index(drop=True), train.loc[calibration].reset_index(drop=True)


def _select_and_tune(bundle: Bundle, valid: pd.DataFrame, cfg: Settings) -> tuple[Settings, Any]:
    from nexus.ml import _outputs
    from nexus.ml.evaluation import outcomes, tune_flags
    from nexus.ml.selection import select

    frame = cached_features(valid, cfg)
    options, comparison = select(bundle, valid, frame, cfg)
    options["selection_days"] = sorted(str(d) for d in pd.to_datetime(valid.arrival_ts).dt.date.unique())
    selected = cfg.model_copy(update={"models": options})
    initial = outcomes(valid, frame, _outputs(frame, bundle, selected), selected)
    options["flag_thresholds"] = tune_flags(initial, valid, selected)
    (cfg.config_dir / "models.yaml").write_text(yaml.safe_dump(options, sort_keys=False), encoding="utf-8")
    current = reload_settings()
    (BACKEND_DIR / "reports").mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{k: v for k, v in row.items() if k != "score"} for row in comparison]).to_csv(
        BACKEND_DIR / "reports" / "comparison.csv", index=False
    )
    return current, comparison


def _manifest(
    bundle: Bundle,
    cfg: Settings,
    train: pd.DataFrame,
    calibration: pd.DataFrame,
    audit: dict[str, Any],
    final: bool,
) -> dict[str, Any]:
    weights = cfg.models.get("blend_weights") or bundle.weights
    return {
        "version": bundle.version,
        "trained": True,
        "stage": "phases-1-3",
        "final": final,
        "blend_method": cfg.models.get("blend_method", "weighted_average"),
        "weights": weights,
        "oof_weights": bundle.weights,
        "options": cfg.models,
        "config_hash": cfg.config_hash,
        "feature_signature": bundle.signature,
        "training_rows": len(train),
        "training_start": str(train.arrival_ts.min()),
        "training_end": str(train.arrival_ts.max()),
        "calibration_rows": len(calibration),
        "calibration_days": sorted(str(d) for d in pd.to_datetime(calibration.arrival_ts).dt.date.unique())
        if len(calibration)
        else [],
        "models": [{"name": n, "weight": weights[n], "task": "emergency"} for n in enabled_names(cfg.models)],
        "task_status": {
            "emergency": "trained",
            "severity": "trained",
            "department": "trained",
            "red_flags": "trained where fit positives >= min_flag_positives; rare codes use lexicon",
        },
        "holdout_metrics": {},
        "audit": audit,
    }


def main(*, final: bool = False, checkpoint: Path | None = None) -> int:
    """Train and publish with honest held-out calibration; final refit makes no holdout claim."""
    logging.basicConfig(level=logging.INFO)
    cfg = get_settings()
    selected = _final_selection(cfg) if final else None
    started = time.perf_counter()
    labelled, valid = load_split(cfg, final=final)
    training, calibration = (
        (labelled, labelled.iloc[:0])
        if final
        else _partition(labelled, int(cfg.models.get("calibration_days", 3)))
    )
    version = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + ("-final" if final else "-holdout")
    import joblib

    pretrained_seconds = 0.0
    if checkpoint is None:
        bundle, audit = fit_bundle(
            training, cfg, version=version, fixed_weights=selected["weights"] if selected else None
        )
        joblib.dump(bundle, cfg.resolved_models_dir / "cache" / f"{version}-trained.joblib", compress=3)
    else:
        bundle = joblib.load(checkpoint)
        from nexus.ml.artifacts import feature_signature

        if bundle.signature != feature_signature(cfg):
            raise ValueError("Checkpoint features differ from current code/configuration")
        audit = bundle.audit
        version = bundle.version
        began = datetime.strptime(version.split("-")[0], "%Y%m%dT%H%M%S%fZ").replace(tzinfo=UTC)
        pretrained_seconds = max(0.0, checkpoint.stat().st_mtime - began.timestamp())
        if (cfg.resolved_models_dir / version).exists():
            version += "-r" + datetime.now(UTC).strftime("%H%M%S")
            bundle.version = version
    comparison: Any = []
    if not final:
        cfg, comparison = _select_and_tune(bundle, calibration, cfg)
        days = pd.to_datetime(valid.arrival_ts).dt.date
        first_days = sorted(days.unique())[: int(cfg.models.get("conformal_later_days", 2))]
        calibration = valid.loc[days.isin(first_days)].reset_index(drop=True)
    from nexus.ml.postprocess import complete_reports, prepare_explanations

    prepare_explanations(bundle, training, calibration, cfg)
    manifest = _manifest(bundle, cfg, training, calibration, audit, final)
    report: dict[str, Any] = {
        "version": version,
        "final": final,
        "audit": audit,
        "task_status": manifest["task_status"],
    }
    if selected:
        manifest["selection_version"] = selected["version"]
        manifest["selection_holdout_metrics"] = selected["holdout_metrics"]
        manifest["conformal_note"] = (
            "Final refit uses all labels; no independent calibration remains and sets are disabled."
        )
    if not final:
        report["emergency"] = _validation(bundle, valid, cfg)
        complete_reports(bundle, training, calibration, valid, cfg, manifest, report, comparison)
    publish(bundle, manifest, cfg)
    if not final:
        from nexus.cli import main as cli_main

        status = cli_main(["run", "--split", "holdout", "--notes", f"Part B completed Phases 1-3: {version}"])
        if status:
            raise RuntimeError("Full pipeline validation failed after model publication")
        ladder = pd.read_csv(cfg.resolved_results_dir / "ladder.csv")
        score = json.loads(
            (cfg.resolved_results_dir / str(ladder.iloc[-1]["run_id"]) / "score.json").read_text()
        )
        manifest["holdout_metrics"] = score
        report["official_full_pipeline"] = score
        save_manifest(manifest, cfg)
        status = cli_main(["bench", "--n", "200"])
        if status:
            raise RuntimeError("API latency benchmark failed")
        latency = json.loads((cfg.resolved_results_dir / "latency.json").read_text())
        report["latency"] = latency
        manifest["latency"] = latency
        write_json(BACKEND_DIR / "reports" / "latency.json", latency)
        from nexus.ml.model_card import write_card

        fairness = json.loads((BACKEND_DIR / "reports" / "fairness.json").read_text())
        write_card(manifest, report, fairness)
        save_manifest(manifest, cfg)
    report["training_seconds"] = round(pretrained_seconds + time.perf_counter() - started, 3)
    write_json(BACKEND_DIR / "reports" / ("final_training.json" if final else "validation.json"), report)
    log.warning("Training completed in %.1fs; %s", time.perf_counter() - started, version)
    return 0


def _final_selection(cfg: Settings) -> dict[str, Any]:
    path = cfg.resolved_models_dir / "manifest.yaml"
    if not path.is_file():
        raise ValueError("Run holdout training and validation before --final")
    selected: dict[str, Any] = yaml.safe_load(path.read_text()) or {}
    if selected.get("final") or not selected.get("holdout_metrics"):
        raise ValueError("--final needs a validated holdout manifest; restore that manifest first")
    if selected.get("options") != cfg.models:
        raise ValueError("Model options changed since validation; validate them before --final")
    if set(selected.get("weights", {})) != set(enabled_names(cfg.models)):
        raise ValueError("Final refit model names must match the validated blend")
    return selected


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Part B training / postprocessing resume")
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    raise SystemExit(main(final=args.final, checkpoint=args.resume))
