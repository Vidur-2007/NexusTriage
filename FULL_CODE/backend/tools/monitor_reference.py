"""Write ``backend/reports/monitor_reference.json``: the holdout statistics F24 compares live triage with.

Run from FULL_CODE/backend after ``tools/ops_precompute.py`` (it reads the precomputed visits):
    python tools/monitor_reference.py
"""

from __future__ import annotations

import json
import logging
import time

from nexus.config import get_settings
from nexus.features.l3.monitor import REFERENCE_PATH, compute_reference

log = logging.getLogger("monitor_reference")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    start = time.perf_counter()
    ref = compute_reference(get_settings())
    REFERENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    REFERENCE_PATH.write_text(json.dumps(ref, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    log.info(
        "wrote %s (%s, %d visits) in %.1f s",
        REFERENCE_PATH,
        ref["label"],
        ref["n"],
        time.perf_counter() - start,
    )


if __name__ == "__main__":
    main()
