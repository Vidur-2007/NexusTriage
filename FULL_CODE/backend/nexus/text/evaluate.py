"""Lexicon evaluation -> ``reports/lexicon_eval.json`` (Part C spec, "Lexicon evaluation").

Runs ``analyse`` on every labelled row and compares its red flags with ``train_labels.red_flags``,
separately on the fit period (3–22 Aug, the rows the lexicon was mined from) and on the holdout
(23–29 Aug, never mined). Per code: support, TP / FP / FN, precision, recall, F1 of the emitted
``flags`` and of ``flags ∪ candidate_flags``. Micro scores over all 30 codes and over the codes that
have a lexicon file; recall of "any emitted flag" on true emergencies; the target check (holdout
micro-F1 >= 0.70, precision >= 0.85 for codes with >= 10 holdout cases); mean ``analyse`` time; and
the 30 most common missed-emergency complaints of the FIT period (the next lexicon pass mines those,
never the holdout).

    python -m nexus.text.evaluate [--out reports/lexicon_eval.json]
"""

from __future__ import annotations

import argparse
import json
import logging
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

from nexus.config import BACKEND_DIR, Settings, get_settings
from nexus.contracts import TextAnalysis
from nexus.pipeline import read_intake_csv, records_from_frame
from nexus.text import analyse

log = logging.getLogger(__name__)

DEFAULT_OUT = BACKEND_DIR / "reports" / "lexicon_eval.json"
TARGET_MICRO_F1 = 0.70
TARGET_PRECISION = 0.85
PRECISION_MIN_SUPPORT = 10
N_MISSED_EXAMPLES = 30


def _prf(tp: int, fp: int, fn: int) -> dict[str, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4)}


def _counts(truth: list[set[str]], pred: list[set[str]], codes: list[str]) -> dict[str, dict[str, int]]:
    out = {c: {"support": 0, "tp": 0, "fp": 0, "fn": 0} for c in codes}
    for t, p in zip(truth, pred, strict=True):
        for c in codes:
            if c in t:
                out[c]["support"] += 1
                out[c]["tp" if c in p else "fn"] += 1
            elif c in p:
                out[c]["fp"] += 1
    return out


def _micro(counts: dict[str, dict[str, int]], codes: list[str]) -> dict[str, float]:
    tp = sum(counts[c]["tp"] for c in codes)
    fp = sum(counts[c]["fp"] for c in codes)
    fn = sum(counts[c]["fn"] for c in codes)
    return _prf(tp, fp, fn) | {"tp": tp, "fp": fp, "fn": fn}


def score_split(
    rows: pd.DataFrame, analyses: list[TextAnalysis], codes: list[str], lexicon_codes: list[str]
) -> dict[str, Any]:
    """Per-code and micro scores of one split."""
    truth = [set(filter(None, str(f).split(";"))) for f in rows["red_flags"]]
    emitted = [{f.code for f in a.flags} for a in analyses]
    with_candidates = [
        e | {f.code for f in a.candidate_flags} for e, a in zip(emitted, analyses, strict=True)
    ]
    counts = _counts(truth, emitted, codes)
    counts_c = _counts(truth, with_candidates, codes)
    per_code = {
        c: counts[c]
        | _prf(counts[c]["tp"], counts[c]["fp"], counts[c]["fn"])
        | {"with_candidates": _prf(counts_c[c]["tp"], counts_c[c]["fp"], counts_c[c]["fn"])}
        for c in codes
    }
    emergency = rows["true_emergency"].astype(str) == "1"
    any_flag = pd.Series([bool(e) for e in emitted], index=rows.index)
    return {
        "n_rows": len(rows),
        "n_true_flags": sum(len(t) for t in truth),
        "micro_all_codes": _micro(counts, codes),
        "micro_lexicon_codes": _micro(counts, lexicon_codes),
        "micro_all_codes_with_candidates": _micro(counts_c, codes),
        "emergency_recall_any_flag": round(float(any_flag[emergency].mean()), 4) if emergency.any() else 0.0,
        "any_flag_precision_for_emergency": round(float(emergency[any_flag].mean()), 4)
        if any_flag.any()
        else 0.0,
        "per_code": per_code,
    }


def _target_check(holdout: dict[str, Any]) -> dict[str, Any]:
    """Holdout targets. A code that emits nothing has no precision: it is listed as not emitted."""
    big = {c: s for c, s in holdout["per_code"].items() if s["support"] >= PRECISION_MIN_SUPPORT}
    not_emitted = sorted(c for c, s in big.items() if s["tp"] + s["fp"] == 0)
    low = {
        c: s["precision"]
        for c, s in big.items()
        if s["tp"] + s["fp"] > 0 and s["precision"] < TARGET_PRECISION
    }
    micro = holdout["micro_all_codes"]["f1"]
    return {
        "holdout_micro_f1": micro,
        "micro_f1_target": TARGET_MICRO_F1,
        "micro_f1_met": micro >= TARGET_MICRO_F1,
        "precision_target": TARGET_PRECISION,
        "precision_min_support": PRECISION_MIN_SUPPORT,
        "codes_below_precision_target": low,
        "codes_not_emitted": not_emitted,
        "precision_met": not low and not not_emitted,
    }


def evaluate(cfg: Settings) -> dict[str, Any]:
    """The full report (see module docstring)."""
    intake = read_intake_csv(cfg.data_path("intake_train"))
    labels = pd.read_csv(cfg.data_path("train_labels"), dtype=str, keep_default_na=False)
    rows = intake.merge(labels[["visit_id", "red_flags", "true_emergency"]], on="visit_id")
    codes = sorted(pd.read_csv(cfg.data_path("red_flag_codes"), dtype=str)["code"])
    lexicon_codes = sorted(
        str(spec.get("code", stem)) for stem, spec in cfg.lexicon.items() if isinstance(spec, dict)
    )
    start = time.perf_counter()
    analyses = [analyse(rec, cfg) for rec in records_from_frame(rows)]
    mean_ms = (time.perf_counter() - start) * 1000 / max(len(rows), 1)
    day = pd.to_datetime(rows["arrival_ts"]).dt.date
    fit = cfg.paths.splits["train"]
    hold = cfg.paths.splits["holdout"]
    splits = {
        "fit": (day >= fit.start) & (day <= fit.end),
        "holdout": (day >= hold.start) & (day <= hold.end),
    }
    report: dict[str, Any] = {
        "description": "Lexicon flags vs train_labels.red_flags (official labels). fit = 3-22 Aug (mined), "
        "holdout = 23-29 Aug (never mined). Flags come from analyse() alone: RF_HIGH_FEVER_INFANT counts "
        "only a reported fever (A's vital rule adds measured temperatures); B's model flags are not included.",
        "config_hash": cfg.config_hash,
        "lexicon_codes": lexicon_codes,
        "analyse_mean_ms": round(mean_ms, 3),
    }
    for name, mask in splits.items():
        idx = [i for i, m in enumerate(mask) if m]
        report[name] = score_split(
            rows.iloc[idx].reset_index(drop=True), [analyses[i] for i in idx], codes, lexicon_codes
        )
    report["targets"] = _target_check(report["holdout"])
    fit_idx = [i for i, m in enumerate(splits["fit"]) if m]
    missed = Counter(
        str(rows.at[i, "chief_complaint"])
        for i in fit_idx
        if str(rows.at[i, "true_emergency"]) == "1" and not analyses[i].flags
    )
    report["fit_missed_emergency_complaints"] = [
        {"complaint": c, "count": n} for c, n in missed.most_common(N_MISSED_EXAMPLES)
    ]
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m nexus.text.evaluate", description=__doc__.split("\n")[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    report = evaluate(get_settings())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for split in ("fit", "holdout"):
        m = report[split]["micro_all_codes"]
        log.info("%s: micro P %.3f R %.3f F1 %.3f | emergency recall (any flag) %.3f",
                 split, m["precision"], m["recall"], m["f1"], report[split]["emergency_recall_any_flag"])  # fmt: skip
    log.info("analyse %.2f ms/record; wrote %s", report["analyse_mean_ms"], args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
