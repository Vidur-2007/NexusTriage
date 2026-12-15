"""``python -m nexus.text.fairness``: emergency recall by detected language, ``reports/fairness_language.json``.

Part C spec "Language fairness". For each language ``analyse`` detects, on the fit period (3-22 Aug)
and on the holdout (23-29 Aug):

- ``any_flag_recall``: share of true emergencies with at least one emitted text flag;
- ``pipeline_recall``: share of true emergencies the full pipeline sends to Level 1-2 or ABSTAIN
  (the official evaluator's definition);
- ``labelled_flag_recall``: the same, only over emergencies whose label carries a red flag (the others are
  vitals-only emergencies whose text names no flag condition, which no phrase can catch without false flags);
- ``non_emergency_flag_rate``: share of non-emergencies with a text flag (the over-triage side).

A language more than ``GAP_POINTS`` below English on a recall is listed in ``below_english``; phrases for
it are added from the fit period only. ``junk`` (the 20 uninformative strings) is shown but is not a language.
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

log = logging.getLogger(__name__)
DEFAULT_OUT = BACKEND_DIR / "reports" / "fairness_language.json"
GAP_POINTS = 5.0
_CAUGHT = {"1", "2", "ABSTAIN"}


def _rate(mask: pd.Series) -> float | None:
    return round(float(mask.mean()), 4) if len(mask) else None


def _table(frame: pd.DataFrame) -> dict[str, Any]:
    """Per-language rows plus the gaps to English, for one split."""
    rows: dict[str, Any] = {}
    for lang, g in sorted(frame.groupby("language"), key=lambda kv: -len(kv[1])):
        em = g[g["emergency"]]
        non = g[~g["emergency"]]
        rows[str(lang)] = {
            "n_rows": len(g),
            "n_emergency": len(em),
            "any_flag_recall": _rate(em["any_flag"]),
            "any_flag_or_candidate_recall": _rate(em["any_flag"] | em["any_candidate"]),
            "n_emergency_with_labelled_flag": int(em["labelled_flag"].sum()),
            "labelled_flag_recall": _rate(em.loc[em["labelled_flag"], "any_flag"]),
            "pipeline_recall": _rate(em["level"].isin(_CAUGHT)),
            "non_emergency_flag_rate": _rate(non["any_flag"]),
        }
    em_all = frame[frame["emergency"]]
    english = rows.get("en", {})
    below = []
    for lang, r in rows.items():
        for metric in ("any_flag_recall", "labelled_flag_recall", "pipeline_recall"):
            if lang in ("en", "junk") or r[metric] is None or english.get(metric) is None:
                continue
            gap = 100 * (english[metric] - r[metric])
            r[f"{metric}_gap_to_en_points"] = round(gap, 1)
            if gap > GAP_POINTS:
                below.append(
                    {"language": lang, "metric": metric, "gap_points": round(gap, 1), "n": r["n_emergency"]}
                )
    return {
        "overall": {
            "n_emergency": len(em_all),
            "any_flag_recall": _rate(em_all["any_flag"]),
            "labelled_flag_recall": _rate(em_all.loc[em_all["labelled_flag"], "any_flag"]),
            "pipeline_recall": _rate(em_all["level"].isin(_CAUGHT)),
        },
        "by_language": rows,
        "below_english": below,
    }


def _frame(cfg: Settings) -> pd.DataFrame:
    intake = read_intake_csv(cfg.data_path("intake_train"))
    labels = pd.read_csv(cfg.data_path("train_labels"), dtype=str, keep_default_na=False)
    rows = intake.merge(labels[["visit_id", "true_emergency", "red_flags"]], on="visit_id").reset_index(
        drop=True
    )
    results = triage_frame(rows, explain=False)
    day = pd.to_datetime(rows["arrival_ts"]).dt.date
    split = pd.Series("", index=rows.index)
    for name, key in (("fit", "train"), ("holdout", "holdout")):
        rng = cfg.paths.splits[key]
        split[(day >= rng.start) & (day <= rng.end)] = name
    return pd.DataFrame(
        {
            "split": split,
            "language": ["junk" if r.text.is_junk else r.text.language for r in results],
            "emergency": rows["true_emergency"] == "1",
            "any_flag": [bool(r.text.flags) for r in results],
            "labelled_flag": rows["red_flags"].str.strip() != "",
            "any_candidate": [bool(r.text.candidate_flags) for r in results],
            "level": [str(r.level) for r in results],
        }
    )


def fairness(cfg: Settings) -> dict[str, Any]:
    """The full report (see module docstring)."""
    frame = _frame(cfg)
    versions = triage_frame(read_intake_csv(cfg.data_path("intake_train")).head(1))[0].versions
    return {
        "description": (__doc__ or "").strip().splitlines()[0],
        "generated": date.today().isoformat(),
        "config_hash": cfg.config_hash,
        "pipeline_versions": versions,
        "gap_threshold_points": GAP_POINTS,
        "notes": [
            "Language = TextAnalysis.language from nexus.text.analyse (script + marker-word guess); complaints that are "
            'one of the 20 junk strings form their own group "junk" (no text to flag: only vitals and the gate help).',
            "pipeline_recall counts Level 1-2 and ABSTAIN as caught, as tools/evaluate_official.py does.",
            "The marker words that decide the language never change a flag, level or department. Small groups (n_emergency < 20) are noisy; read their gaps with care.",
        ],
        "fit": _table(frame[frame["split"] == "fit"]),
        "holdout": _table(frame[frame["split"] == "holdout"]),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m nexus.text.fairness", description="language fairness report"
    )
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    report = fairness(get_settings())
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    log.info("wrote %s", args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
