"""Helpers for Part C text tests (owner C)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from nexus.contracts import IntakeRecord


def make_rec(complaint: str = "", **kw: Any) -> IntakeRecord:
    """An intake record with sensible defaults (30-year-old woman, walk-in, no history)."""
    fields: dict[str, Any] = {
        "visit_id": "OPD-TEST",
        "arrival_ts": datetime(2026, 8, 10, 9, 0),
        "age_years": 30,
        "sex": "F",
        "pregnant": "N",
        "arrival_mode": "walk-in",
        "chief_complaint": complaint,
    }
    fields.update(kw)
    return IntakeRecord(**fields)
