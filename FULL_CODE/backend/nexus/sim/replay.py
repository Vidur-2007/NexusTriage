"""Arrivals of one OPD day for A's ``POST /api/queue/replay`` (Part C spec "Queue simulation").

``replay_day(date, cfg)`` yields ``(minutes since opd_start, IntakeRecord)`` in the order patients
reached the desk (``arrival_ts``, then ``token_no``), taking the times from ``arrival_log.csv`` and the
intake forms from ``intake_train.csv`` / ``intake_test.csv``. Visits with no intake form are skipped.
"""

from __future__ import annotations

from collections.abc import Iterator

import pandas as pd

from nexus.config import Settings
from nexus.contracts import IntakeRecord
from nexus.pipeline import read_intake_csv, records_from_frame


def replay_day(date: str, cfg: Settings) -> Iterator[tuple[float, IntakeRecord]]:
    """Yield ``(sim_minute, record)`` for every arrival on ``date`` ("YYYY-MM-DD")."""
    log = pd.read_csv(cfg.data_path("arrival_log"), dtype={"visit_id": str, "opd_date": str})
    log = log[log["opd_date"] == date].copy()
    if log.empty:
        return
    log["arrival"] = pd.to_datetime(log["arrival_ts"])
    log = log.sort_values(["arrival", "token_no"], kind="stable")
    start = pd.Timestamp(f"{date} {cfg.sim.get('opd_start', '08:00')}")
    wanted = set(log["visit_id"])
    records: dict[str, IntakeRecord] = {}
    for key in ("intake_train", "intake_test"):
        path = cfg.data_path(key)
        if path.is_file():
            df = read_intake_csv(path)
            records.update({r.visit_id: r for r in records_from_frame(df[df["visit_id"].isin(wanted)])})
    for vid, arrival in zip(log["visit_id"], log["arrival"], strict=True):
        rec = records.get(vid)
        if rec is not None:
            yield (arrival - start).total_seconds() / 60.0, rec


__all__ = ["replay_day"]
