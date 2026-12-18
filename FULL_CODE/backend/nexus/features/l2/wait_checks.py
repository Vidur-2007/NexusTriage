"""F34 live wait accuracy: the estimate given at triage against the wait the patient actually had.

At triage the visit's estimate (v1 or v2, whichever the API uses) is stored as
``feature_records(kind=wait_check)`` (status ``open``); when the patient is called, the real wait on the
queue clock (call time minus prediction time) closes it (``done``). ``live_accuracy`` gives MAE of p50
and p10-p90 coverage per level from those real calls. A replay re-running a day resets open checks.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime

import numpy as np
from pydantic import BaseModel, Field

from nexus.db import Database
from nexus.db.records import add_record, list_records, update_record
from nexus.features.l2.waits import WaitEstimate

KIND = "wait_check"
LEVEL_ORDER = ["1", "ABSTAIN", "2", "3", "4", "5"]


class LevelAccuracy(BaseModel):
    n: int
    mae_min: float | None
    coverage_p10_p90: float | None


class LiveAccuracy(BaseModel):
    n: int = Field(description="patients called so far with a stored estimate")
    open: int = Field(description="estimates waiting for their call")
    by_level: dict[str, LevelAccuracy]
    versions: dict[str, int] = Field(description="calls scored per model version (v1, v2)")


def record_estimate(
    db: Database,
    visit_id: str,
    level: str,
    est: WaitEstimate,
    version: str,
    now: datetime,
    *,
    reset: bool = False,
) -> bool:
    """Store the estimate at triage; a re-check keeps the first one, ``reset`` (replay) replaces it."""
    open_ = list_records(db, KIND, visit_id=visit_id, status="open")
    if open_ and not reset:
        return False
    for rec in open_:
        update_record(db, rec.id, status="reset")
    add_record(
        db, KIND, {"level": level, "p10": est.minutes_p10, "p50": est.minutes_p50, "p90": est.minutes_p90,
                   "version": version, "predicted_at": now.isoformat()},
        visit_id=visit_id, status="open",
    )  # fmt: skip
    return True


def close_on_call(db: Database, visit_id: str, called_at: datetime) -> float | None:
    """Close the visit's open check with the real wait (queue clock minutes); the wait, or None."""
    open_ = list_records(db, KIND, visit_id=visit_id, status="open")
    if not open_:
        return None
    rec = open_[-1]
    actual = max(
        (called_at - datetime.fromisoformat(str(rec.payload["predicted_at"]))).total_seconds() / 60, 0.0
    )
    p = rec.payload
    update_record(db, rec.id, status="done", payload={
        **p, "actual": round(actual, 2), "called_at": called_at.isoformat(), "error": round(abs(float(p["p50"]) - actual), 2),
        "covered": float(p["p10"]) - 0.05 <= actual <= float(p["p90"]) + 0.05,
    })  # fmt: skip
    return actual


def live_accuracy(db: Database, since: datetime | None = None) -> LiveAccuracy:
    """MAE and coverage per level of the estimates closed by a real call."""
    done = list_records(db, KIND, status="done", since=since)
    err: dict[str, list[float]] = defaultdict(list)
    cov: dict[str, list[bool]] = defaultdict(list)
    versions: dict[str, int] = defaultdict(int)
    for r in done:
        for key in (str(r.payload["level"]), "all"):
            err[key].append(float(r.payload["error"]))
            cov[key].append(bool(r.payload["covered"]))
        versions[str(r.payload.get("version", "v1"))] += 1
    keys = [k for k in LEVEL_ORDER if k in err] + (["all"] if err else [])
    by_level = {
        k: LevelAccuracy(n=len(err[k]), mae_min=round(float(np.mean(err[k])), 2), coverage_p10_p90=round(float(np.mean(cov[k])), 3))
        for k in keys
    }  # fmt: skip
    return LiveAccuracy(
        n=len(done),
        open=len(list_records(db, KIND, status="open")),
        by_level=by_level,
        versions=dict(versions),
    )


__all__ = ["KIND", "LevelAccuracy", "LiveAccuracy", "close_on_call", "live_accuracy", "record_estimate"]
