"""F34 wait model v2 (L2): train LightGBM quantile models on simulated days and compare with F4's v1.

Usage (from FULL_CODE/backend):  python tools/wait_model.py [--train-start 2026-08-03 --train-end 2026-08-22]

1. Every day of the train split (``config/paths.yaml``, 3-22 Aug) and the holdout (23-29 Aug) goes
   through the same non-preemptive priority queue as the F4 backtest (``run_queue``, Nexus policy, 2
   doctors from 08:00) with the pipeline's levels and the pack's real ``consult_minutes``.
2. At each arrival, the queue as it stood is turned into snapshots (``nexus.features.l2.wait_model``
   features). Training uses the newcomer plus up to ``--extra`` other waiting patients (their remaining
   wait); the target is the simulated start minus the snapshot time.
3. LightGBM quantile models (alpha 0.1, 0.5, 0.9) are trained on the train days.
4. On the holdout days, v1 (F4 Monte Carlo) and v2 predict each newcomer's wait; MAE of p50 and p10-p90
   coverage per level. v2 becomes the API default only if it beats v1 on overall MAE.

Writes ``models/wait_model.joblib`` (gitignored) and ``reports/wait_model.json`` and prints the table.
The pipeline's levels on train days are in-sample for the triage models; waits are simulated, not real.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nexus.api.sim import _levels
from nexus.config import Settings, get_settings
from nexus.db.queue import LANE_RANK
from nexus.features.l2.wait_model import (
    FEATURES,
    QUANTILES,
    REPORT_PATH,
    feature_row,
    file_sha256,
    model_path,
    predict_quantiles,
)
from nexus.features.l2.waits import consult_distribution, predict_waits_v1, wait_config
from nexus.features.l2.waits_backtest import LEVEL_ORDER, _by_level, _item
from nexus.sim.queue_model import QueueConfig, run_queue

SEED = 11
LGB_PARAMS: dict[str, Any] = {"n_estimators": 400, "learning_rate": 0.05, "num_leaves": 31, "min_child_samples": 40,
                              "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.9, "verbose": -1}  # fmt: skip


def _dates(start: str, end: str) -> list[str]:
    return [d.date().isoformat() for d in pd.date_range(start, end, freq="D")]


def day_snapshots(
    log: pd.DataFrame,
    levels: dict[str, str],
    cfg: Settings,
    rng: np.random.Generator,
    extra: int,
    with_v1: bool,
) -> list[dict[str, Any]]:
    """Snapshots of one simulated day: features, target and (``with_v1``) the v1 estimate for newcomers."""
    wc = wait_config(cfg)
    served = run_queue(
        log, levels, replace(QueueConfig.from_sim(cfg.sim, aging=False), doctors=wc.doctors), "nexus"
    )
    served = served[served["level"] != ""].reset_index(drop=True)
    if served.empty:
        return []
    arrival = pd.DatetimeIndex(served["arrival"])
    start = pd.DatetimeIndex(served["start_ts"])
    end = start + pd.to_timedelta(served["consult_minutes"].astype(float), unit="min")
    a_ns, s_ns, e_ns = (np.asarray(pd.DatetimeIndex(x).as_unit("ns").asi8) for x in (arrival, start, end))
    lv = served["level"].astype(str).to_numpy()
    rank = np.array([LANE_RANK[x] for x in lv])
    target = np.array([cfg.policy.queue_target_minutes.get(x, np.inf) for x in lv], dtype=float)
    wait_min = served["wait_min"].astype(float).to_numpy()
    pool = consult_distribution(cfg) if with_v1 else None
    recs: list[dict[str, Any]] = [
        {"visit_id": str(v), "level": str(x), "arrival": a.to_pydatetime()}
        for v, x, a in zip(served["visit_id"], lv, arrival, strict=True)
    ]
    out: list[dict[str, Any]] = []
    for i in range(len(served)):
        now_ns = a_ns[i]
        now: datetime = arrival[i].to_pydatetime()
        waiting = np.union1d(np.flatnonzero((a_ns <= now_ns) & (s_ns > now_ns)), [i])
        waited = (now_ns - a_ns[waiting]) / 6e10
        overdue = waited > target[waiting]
        order = waiting[np.lexsort((a_ns[waiting], ~overdue, rank[waiting]))]  # list_queue order
        in_consult = int(((s_ns <= now_ns) & (e_ns > now_ns)).sum())
        arrivals_30 = int(((a_ns <= now_ns) & (a_ns >= now_ns - 30 * 6e10)).sum())
        cut = int(np.flatnonzero(order == i)[0])
        others = [k for k in range(len(order)) if k != cut]
        picks = [cut] + (
            list(rng.choice(others, size=min(extra, len(others)), replace=False)) if extra and others else []
        )
        counts: dict[str, int] = {}
        prefix: list[dict[str, int]] = []
        for j in order:
            prefix.append(dict(counts))
            counts[lv[j]] = counts.get(lv[j], 0) + 1
        for k in picks:
            j = int(order[k])
            row = {
                "date": arrival[i].date().isoformat(), "visit_id": recs[j]["visit_id"], "level": lv[j], "newcomer": k == cut,
                "actual": (s_ns[j] - now_ns) / 6e10,
                "x": feature_row(prefix[k], lv[j], (now_ns - a_ns[j]) / 6e10, now, wc.doctors, arrivals_30, min(in_consult, wc.doctors)),  # type: ignore[arg-type]
            }  # fmt: skip
            if with_v1 and k == cut:
                items = [_item(recs[int(m)], cfg, now) for m in order[: cut + 1]]
                called = [
                    _item(recs[int(m)], cfg, now, "called")
                    for m in np.flatnonzero((s_ns <= now_ns) & (e_ns > now_ns))
                ]
                est = predict_waits_v1(called + items, now, cfg, consult=pool)[recs[i]["visit_id"]]
                row |= {"v1_p10": est.minutes_p10, "v1_p50": est.minutes_p50, "v1_p90": est.minutes_p90}
                assert abs(row["actual"] - wait_min[i]) < 1e-6
            out.append(row)
    return out


def _scores(rows: list[dict[str, Any]], prefix: str) -> dict[str, Any]:
    frame = pd.DataFrame(
        [
            {
                "level": r["level"],
                "actual": r["actual"],
                "p10": r[f"{prefix}_p10"],
                "p50": r[f"{prefix}_p50"],
                "p90": r[f"{prefix}_p90"],
            }
            for r in rows
        ]
    )
    return _by_level(frame)


def main() -> None:
    cfg = get_settings()
    split = cfg.paths.splits
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--train-start", default=split["train"].start)
    parser.add_argument("--train-end", default=split["train"].end)
    parser.add_argument("--test-start", default=split["holdout"].start)
    parser.add_argument("--test-end", default=split["holdout"].end)
    parser.add_argument("--extra", type=int, default=3, help="other waiting patients per arrival in training")
    args = parser.parse_args()
    t0 = time.time()

    full = pd.read_csv(cfg.data_path("arrival_log"), dtype={"visit_id": str, "opd_date": str})
    train_days, test_days = _dates(args.train_start, args.train_end), _dates(args.test_start, args.test_end)
    days = [d for d in train_days + test_days if (full["opd_date"] == d).any()]
    print(f"pipeline levels for {len(days)} days ...", flush=True)
    levels = _levels(cfg, set(full[full["opd_date"].isin(days)]["visit_id"]))
    rng = np.random.default_rng(SEED)
    train_rows: list[dict[str, Any]] = []
    test_rows: list[dict[str, Any]] = []
    for d in days:
        log = full[full["opd_date"] == d].reset_index(drop=True)
        is_test = d in test_days
        rows = day_snapshots(log, levels, cfg, rng, extra=0 if is_test else args.extra, with_v1=is_test)
        (test_rows if is_test else train_rows).extend(rows)
        print(
            f"  {d} {'test ' if is_test else 'train'} {len(rows):>6} snapshots ({time.time() - t0:.0f} s)",
            flush=True,
        )

    import lightgbm as lgb

    X = np.asarray([r["x"] for r in train_rows], dtype=float)  # noqa: N806
    y = np.asarray([r["actual"] for r in train_rows], dtype=float)
    frame = pd.DataFrame(X, columns=FEATURES)
    models = {
        q: lgb.LGBMRegressor(objective="quantile", alpha=q, random_state=SEED, **LGB_PARAMS).fit(frame, y)
        for q in QUANTILES
    }
    bundle = {"models": models, "features": FEATURES, "quantiles": list(QUANTILES), "trained_on": train_days,
              "params": LGB_PARAMS, "created": datetime.now().isoformat(timespec="seconds")}  # fmt: skip
    path = model_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)

    q = predict_quantiles(bundle, np.asarray([r["x"] for r in test_rows], dtype=float))
    for r, (p10, p50, p90) in zip(test_rows, q, strict=True):
        r |= {"v2_p10": round(float(p10), 1), "v2_p50": round(float(p50), 1), "v2_p90": round(float(p90), 1)}
    v1, v2 = _scores(test_rows, "v1"), _scores(test_rows, "v2")
    winner = "v2" if v2["all"]["mae_min"] < v1["all"]["mae_min"] else "v1"
    report: dict[str, Any] = {
        "label": "simulated days",
        "train_dates": [d for d in train_days if d in days], "test_dates": [d for d in test_days if d in days],
        "n_train_snapshots": len(train_rows), "n_test": len(test_rows),
        "method": "Nexus priority queue, 2 doctors from 08:00, pipeline levels, the pack's real consult_minutes; "
                  f"train snapshots: each newcomer + up to {args.extra} other waiting patients; test: each newcomer. "
                  "v1 = F4 Monte Carlo, v2 = LightGBM quantile models (0.1/0.5/0.9).",
        "features": FEATURES, "v1": v1, "v2": v2, "winner": winner, "model_sha256": file_sha256(path),
        "note": "Waits are simulated, not measured. Train-day levels are in-sample for the triage models.",
    }  # fmt: skip
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(
        f"\nWait model v1 vs v2 on {report['test_dates'][0]}..{report['test_dates'][-1]} ({report['label']}; {len(train_rows)} train snapshots)"
    )
    print(f"{'level':<8}{'n':>6}{'v1 MAE':>9}{'v2 MAE':>9}{'v1 cov':>9}{'v2 cov':>9}")
    for level in [*(lv for lv in LEVEL_ORDER if lv in v1), "all"]:
        a, b = v1[level], v2[level]
        print(
            f"{level:<8}{a['n']:>6}{a['mae_min']:>9.2f}{b['mae_min']:>9.2f}{a['coverage_p10_p90']:>9.1%}{b['coverage_p10_p90']:>9.1%}"
        )
    print(f"\nwinner: {winner} -> the API uses {winner}. {path} ({time.time() - t0:.0f} s)")


if __name__ == "__main__":
    main()
