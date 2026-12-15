"""Phase 0 bookkeeping: which parts of the pipeline are still stubs (deleted at integration).

``stub_status()`` reports, per package, whether it is still the Phase 0 stub (its module docstring
starts with "STUB"). The pipeline adds this to ``TriageResult.versions`` so every score says which
parts were real when it was produced.
"""

from __future__ import annotations

import importlib

STUB_PACKAGES: dict[str, str] = {
    "nexus.text": "C",
    "nexus.ml": "B",
    "nexus.explain": "B",
    "nexus.sim": "C",
}


def stub_status() -> dict[str, bool]:
    """Map each owned package to True while it is still the Phase 0 stub."""
    status: dict[str, bool] = {}
    for name in STUB_PACKAGES:
        doc = importlib.import_module(name).__doc__ or ""
        status[name] = doc.lstrip().startswith("STUB")
    return status
