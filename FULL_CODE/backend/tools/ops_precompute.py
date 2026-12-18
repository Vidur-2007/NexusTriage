"""``python tools/ops_precompute.py``: write ``reports/ops_visits.csv`` for the L3 ops features.

Runs our pipeline (``triage_frame``, no explanations) over ``intake_train.csv`` and ``intake_test.csv``
once: one row per visit (L3 spec "Shared precompute"), stamped with the data dir and config hash in
``ops_visits.meta.json``. Both are gitignored; rerun after the models or the rules change. ``nexus.features.l3.opsdata.load_visits`` reads it.
"""

from __future__ import annotations

import argparse
import logging
import time
from pathlib import Path

from nexus.config import get_settings
from nexus.features.l3.opsdata import VISITS_PATH, compute_visits, write_visits

log = logging.getLogger("ops_precompute")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=VISITS_PATH, help="output CSV (default: %(default)s)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    start = time.perf_counter()
    cfg = get_settings()
    visits = compute_visits(cfg)
    write_visits(cfg, visits, args.out)
    log.info(
        "wrote %d visits over %d days to %s in %.1f s",
        len(visits), visits["opd_date"].nunique(), args.out, time.perf_counter() - start,
    )  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
