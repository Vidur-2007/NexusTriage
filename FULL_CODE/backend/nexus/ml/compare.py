"""Reproducible full-pipeline comparison using A's unchanged CLI and official scorer.

Run ``python -m nexus.ml.compare`` after training. Each candidate uses a temporary
configuration and isolated subprocess. The working configuration is never changed.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from nexus.config import BACKEND_DIR, get_settings
from nexus.ml.registry import enabled_names


def main() -> int:
    """Record individual models and both implemented blends on the development holdout."""
    logging.basicConfig(level=logging.WARNING)
    cfg = get_settings()
    manifest_path = cfg.resolved_models_dir / "manifest.yaml"
    if manifest_path.is_file() and (yaml.safe_load(manifest_path.read_text()) or {}).get("final"):
        raise ValueError("Final models include the holdout; restore a holdout model before comparison")
    base = copy.deepcopy(cfg.models)
    names = enabled_names(base)
    candidates = [("weighted_average", names), ("safety_max", names), *[(name, [name]) for name in names]]
    rows: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(prefix="nexus-candidates-") as temporary:
        config_dir = Path(temporary) / "config"
        shutil.copytree(cfg.config_dir, config_dir)
        config_path = config_dir / "models.yaml"
        for name, active in candidates:
            options = copy.deepcopy(base)
            options.pop("blend_weights", None)
            options["blend_method"] = (
                name if name in ("weighted_average", "safety_max") else "weighted_average"
            )
            for model_name in options["models"]:
                options["models"][model_name]["enabled"] = model_name in active
            config_path.write_text(yaml.safe_dump(options, sort_keys=False), encoding="utf-8")
            logging.warning("Scoring full pipeline with %s", name)
            environment = dict(os.environ, NEXUS_CONFIG_DIR=str(config_dir))
            status = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "nexus",
                    "run",
                    "--split",
                    "holdout",
                    "--notes",
                    f"Part B candidate: {name}",
                ],
                env=environment,
                cwd=BACKEND_DIR,
                check=False,
            )
            if status.returncode:
                raise RuntimeError(f"Candidate scoring failed: {name}")
            ladder = pd.read_csv(cfg.resolved_results_dir / "ladder.csv")
            run = str(ladder.iloc[-1]["run_id"])
            score = json.loads((cfg.resolved_results_dir / run / "score.json").read_text())
            rows.append(
                {
                    "candidate": name,
                    "run_id": run,
                    "primary_score": score["primary_score"],
                    "emergency_recall": score["emergency_recall"],
                    "n_abstain": score["n_abstain"],
                    "n_scored": score["n_scored"],
                    "safety": score["normalised_safety_score"],
                    "department_accuracy": score["department_accuracy"],
                    "red_flag_micro_f1": score["red_flag_micro_f1"],
                }
            )
    pd.DataFrame(rows).to_csv(BACKEND_DIR / "reports" / "comparison.csv", index=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
