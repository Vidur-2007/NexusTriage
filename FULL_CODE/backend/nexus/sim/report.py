"""``python -m nexus.sim.report``: FCFS vs Nexus queue waits, saved to ``reports/simulation.json``.

Part C spec "Queue simulation". Every scenario queues the same arrivals (``arrival_log.csv``,
2 doctors from 08:00, the organisers' consult times); only the calling order changes:

- ``fcfs``: arrival order (reproduces ``fcfs_consult_start_ts``).
- ``true_labels``: Nexus priority from the true levels: the upper bound of what triage can achieve.
- ``predictions``: Nexus priority from our pipeline's levels (ABSTAIN in the "nurse now" lane): realistic.

Waits are always reported against the TRUE level, so "emergency" means a true Level 1-2 patient
however the pipeline ranked them. Each Nexus scenario is run without and with aging.
"""

from __future__ import annotations

import argparse
import json
import logging
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd

from nexus.config import BACKEND_DIR, Settings, get_settings
from nexus.pipeline import read_intake_csv, triage_frame
from nexus.sim.queue_model import Policy, QueueConfig, run_queue

log = logging.getLogger(__name__)
REPORT_PATH = BACKEND_DIR / "reports" / "simulation.json"
_LEVELS = ["1", "2", "3", "4", "5"]


def _r(x: Any) -> float:
    return round(float(x), 2)


def _metrics(served: pd.DataFrame, truth: dict[str, str], fcfs: pd.DataFrame | None) -> dict[str, Any]:
    """Waits by TRUE level; ``fcfs`` (same visits) gives the extra wait of mild patients."""
    waits = served.set_index("visit_id")["wait_min"]
    level = waits.index.map(lambda v: truth.get(v, "")).to_series(index=waits.index)
    emerg = waits[level.isin(["1", "2"])]
    out: dict[str, Any] = {
        "n_patients": len(waits),
        "n_emergency": len(emerg),
        "emergency_wait_median_min": _r(emerg.median()),
        "emergency_wait_p90_min": _r(emerg.quantile(0.9)),
        "emergency_wait_mean_min": _r(emerg.mean()),
        "all_wait_median_min": _r(waits.median()),
        "all_wait_p90_min": _r(waits.quantile(0.9)),
        "all_wait_mean_min": _r(waits.mean()),
        "wait_by_true_level": {
            lv: {
                "n": int((level == lv).sum()),
                "median_min": _r(waits[level == lv].median()),
                "p90_min": _r(waits[level == lv].quantile(0.9)),
                "max_min": _r(waits[level == lv].max()),
            }
            for lv in _LEVELS
            if (level == lv).any()
        },
    }
    if fcfs is not None:
        base = fcfs.set_index("visit_id")["wait_min"].reindex(waits.index)
        l5 = level == "5"
        extra = waits[l5] - base[l5]
        out["level5_cost_vs_fcfs"] = {
            "median_wait_fcfs_min": _r(base[l5].median()),
            "median_wait_min": _r(waits[l5].median()),
            "extra_median_min": _r(waits[l5].median() - base[l5].median()),
            "extra_p90_min": _r(waits[l5].quantile(0.9) - base[l5].quantile(0.9)),
            "mean_extra_per_patient_min": _r(extra.mean()),
            "share_waiting_longer": _r((extra > 0).mean()),
        }
    return out


def _scenarios(
    arrivals: pd.DataFrame, truth: dict[str, str], cfg: Settings, predicted: dict[str, str] | None
) -> dict[str, Any]:
    plain = QueueConfig.from_sim(cfg.sim, aging=False)
    aged = QueueConfig.from_sim(cfg.sim, aging=True)
    fcfs = run_queue(arrivals, truth, plain, "fcfs")
    out: dict[str, Any] = {"fcfs": _metrics(fcfs, truth, None)}
    runs: dict[str, dict[str, str]] = {"true_labels": truth}
    if predicted is not None:
        runs["predictions"] = predicted
    policy: Policy = "nexus"
    for name, levels in runs.items():
        out[name] = {
            "nexus": _metrics(run_queue(arrivals, levels, plain, policy), truth, fcfs),
            "nexus_aging": _metrics(run_queue(arrivals, levels, aged, policy), truth, fcfs),
        }
    return out


def _in_split(arrivals: pd.DataFrame, cfg: Settings, split: str) -> pd.DataFrame:
    rng = cfg.paths.splits[split]
    d = pd.to_datetime(arrivals["opd_date"]).dt.date
    return arrivals[(d >= rng.start) & (d <= rng.end)]


def _predict(cfg: Settings, visit_ids: set[str]) -> tuple[dict[str, str], dict[str, str]]:
    df = read_intake_csv(cfg.data_path("intake_train"))
    results = triage_frame(df[df["visit_id"].isin(visit_ids)], explain=False)
    versions = results[0].versions if results else {}
    return {r.visit_id: str(r.level) for r in results}, versions


def build_report(cfg: Settings) -> dict[str, Any]:
    """FCFS vs Nexus on the holdout week (true labels and predictions) and on the fit period."""
    arrivals = pd.read_csv(cfg.data_path("arrival_log"), dtype={"visit_id": str, "opd_date": str})
    labels = pd.read_csv(cfg.data_path("train_labels"), dtype={"visit_id": str})
    truth = dict(zip(labels["visit_id"], labels["triage_level"].astype(str), strict=True))
    holdout = _in_split(arrivals, cfg, "holdout")
    fit = _in_split(arrivals, cfg, "train")
    predicted, versions = _predict(cfg, set(holdout["visit_id"]))
    return {
        "description": __doc__.strip().splitlines()[0] if __doc__ else "",
        "generated": date.today().isoformat(),
        "config_hash": cfg.config_hash,
        "sim": {k: cfg.sim[k] for k in ("doctors", "opd_start", "priority_rank", "aging") if k in cfg.sim},
        "notes": [
            "Waits in minutes from arrival to the start of the consultation.",
            "Emergency = TRUE Level 1-2. Waits are grouped by the true level in every scenario.",
            "true_labels is the upper bound; predictions uses the pipeline versions below.",
            "level5_cost_vs_fcfs compares the same Level-5 patients under FCFS and under the policy.",
        ],
        "holdout": {
            "dates": [str(cfg.paths.splits["holdout"].start), str(cfg.paths.splits["holdout"].end)],
            "pipeline_versions": versions,
            "predicted_level_counts": dict(pd.Series(list(predicted.values())).value_counts().sort_index()),
            **_scenarios(holdout, truth, cfg, predicted),
        },
        "fit_period": {
            "dates": [str(cfg.paths.splits["train"].start), str(cfg.paths.splits["train"].end)],
            **_scenarios(fit, truth, cfg, None),
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="FCFS vs Nexus queue simulation report")
    parser.add_argument("--out", type=Path, default=REPORT_PATH)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    report = build_report(get_settings())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, default=int) + "\n", encoding="utf-8")
    log.info("wrote %s", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
