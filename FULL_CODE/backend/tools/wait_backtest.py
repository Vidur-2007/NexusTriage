"""F4 wait-estimate backtest (L2): replay holdout days and score ``predict_waits``.

Usage (from FULL_CODE/backend):  python tools/wait_backtest.py [--dates 2026-08-25 2026-08-27]
Writes ``reports/wait_backtest.json`` and prints MAE and p10-p90 coverage per level.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from nexus.config import get_settings
from nexus.features.l2.waits_backtest import run_backtest

REPORT = Path(__file__).resolve().parent.parent / "reports" / "wait_backtest.json"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dates", nargs="+", default=["2026-08-25", "2026-08-27"])
    parser.add_argument("--out", type=Path, default=REPORT)
    args = parser.parse_args()
    report = run_backtest(get_settings(), args.dates)
    args.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Wait backtest ({report['label']}): {', '.join(report['dates'])}")
    print(f"{'level':<8}{'n':>6}{'MAE min':>10}{'p10-p90 cov':>13}{'median wait':>13}")
    for level, s in report["overall"].items():
        print(
            f"{level:<8}{s['n']:>6}{s['mae_min']:>10.2f}{s['coverage_p10_p90']:>13.1%}"
            f"{s['actual_wait_median_min']:>13.2f}"
        )
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
