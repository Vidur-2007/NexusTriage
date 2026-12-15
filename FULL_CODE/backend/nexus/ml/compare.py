"""Recompute candidate metrics on the reserved internal selection days without changing config."""

from __future__ import annotations

import pandas as pd
import yaml

from nexus.config import BACKEND_DIR, get_settings
from nexus.ml import _bundle
from nexus.ml.artifacts import cached_features
from nexus.ml.data import load_split
from nexus.ml.selection import select
from nexus.ml.train import _partition


def main() -> int:
    """Uses exactly the production training driver's selection split and official evaluator."""
    cfg = get_settings()
    manifest_path = cfg.resolved_models_dir / "manifest.yaml"
    if manifest_path.is_file() and (yaml.safe_load(manifest_path.read_text()) or {}).get("final"):
        raise ValueError("Final models include the holdout; restore a holdout model before comparison")
    bundle = _bundle(cfg)
    if bundle is None:
        raise ValueError("Train models before running a candidate comparison")
    labelled, _ = load_split(cfg)
    _, development = _partition(labelled, int(cfg.models.get("calibration_days", 3)))
    _, rows = select(bundle, development, cached_features(development, cfg), cfg)
    report_dir = BACKEND_DIR / "reports"
    report_dir.mkdir(parents=True, exist_ok=True)
    pd.DataFrame([{k: v for k, v in row.items() if k != "score"} for row in rows]).to_csv(
        report_dir / "comparison.csv", index=False
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
