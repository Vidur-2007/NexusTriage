#!/usr/bin/env python3
"""Reference distribution for F10's out-of-distribution warning (docs/specs/features/01-LAPTOP-1-SPEC.md F10).

Runs the pipeline over the holdout split (config/paths.yaml, 23-29 Aug), takes each row's top-1 similar
fitting case (``nexus.explain.similar``, the cosine similarity of the fitted character TF-IDF), and writes
the percentiles to ``reports/quality_reference.json``. The 1st percentile is the OOD threshold: a complaint
less similar to anything we fitted on than 99% of real holdout complaints is "unusual input".

    python tools/quality_reference.py            # report only
    python tools/quality_reference.py --write     # also set ood_similarity_threshold in quality.yaml

Needs the data pack and the trained model bundle (the stub has no fitted vocabulary).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from nexus import ml
from nexus.config import get_settings
from nexus.explain.similar import similar_cases
from nexus.pipeline import read_intake_csv, triage_frame

BACKEND = Path(__file__).resolve().parents[1]
REPORT = BACKEND / "reports" / "quality_reference.json"
QUALITY_YAML = BACKEND / "config" / "features" / "quality.yaml"
PERCENTILES = [0.5, 1, 2, 5, 10, 25, 50, 75, 90, 99]
THRESHOLD_PERCENTILE = 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="set ood_similarity_threshold in quality.yaml")
    args = parser.parse_args()
    cfg = get_settings()
    bundle = ml._bundle(cfg)
    if bundle is None or bundle.neighbors is None:
        print("No trained model bundle with a similar-case index: install models/ first.", file=sys.stderr)
        return 1
    split = cfg.paths.splits["holdout"]
    intake = read_intake_csv(cfg.data_path("intake_train"))
    day = pd.to_datetime(intake["arrival_ts"]).dt.date
    holdout = intake.loc[(day >= split.start) & (day <= split.end)].reset_index(drop=True)

    results = triage_frame(holdout, explain=False)
    sims = []
    for result in results:
        top = similar_cases(bundle, result, 1)
        sims.append(top[0].similarity if top else 0.0)  # no neighbour at all: nothing alike
    values = np.asarray(sims, dtype=float)
    threshold = round(float(np.percentile(values, THRESHOLD_PERCENTILE)), 4)
    below = values < threshold
    order = np.argsort(values, kind="stable")
    report = {
        "what": "top-1 similar-case cosine similarity (char TF-IDF) per holdout row",
        "split": {"start": split.start.isoformat(), "end": split.end.isoformat()},
        "models": bundle.version,
        "n": len(values),
        "n_without_neighbour": int((values == 0).sum()),
        "percentiles": {f"p{p:g}": round(float(np.percentile(values, p)), 4) for p in PERCENTILES},
        "ood_similarity_threshold": threshold,
        "threshold_percentile": THRESHOLD_PERCENTILE,
        "n_below_threshold": int(below.sum()),
        "share_below_threshold": round(float(below.mean()), 4),
        "lowest": [
            {"visit_id": results[i].visit_id, "similarity": round(float(values[i]), 4)} for i in order[:20]
        ],
    }
    REPORT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"ood_similarity_threshold (p{THRESHOLD_PERCENTILE}) = {threshold}")
    print(
        f"{report['n_below_threshold']} of {report['n']} holdout rows below it ({report['share_below_threshold']:.1%})"
    )
    complaint = dict(zip(holdout["visit_id"], holdout["chief_complaint"].fillna(""), strict=True))
    for row in report["lowest"][: report["n_below_threshold"]]:
        print(f"  {row['visit_id']}  {row['similarity']:.4f}  {complaint.get(row['visit_id'], '')!r}")
    if args.write:
        text = QUALITY_YAML.read_text(encoding="utf-8")
        new, count = re.subn(
            r"(?m)^ood_similarity_threshold: .*$", f"ood_similarity_threshold: {threshold}", text
        )
        if count != 1:
            print("quality.yaml has no ood_similarity_threshold line", file=sys.stderr)
            return 1
        QUALITY_YAML.write_text(new, encoding="utf-8")
        print(f"wrote {QUALITY_YAML.relative_to(BACKEND)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
