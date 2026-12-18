"""F34 delay reasons: why a patient's wait is what it is, for the result card and the status page.

- ``emergencies_ahead``: Level 1, nurse-now and Level 2 patients who arrived after this patient and are
  ahead in the queue (only for Levels 3-5; the queue order is primer Section 2).
- ``busier_than_usual``: arrivals in the last hour against the median for this weekday and hour on the
  pack's train days (``arrival_log.csv``). L3's forecast endpoint is not built yet (a stub on their
  branches), so this baseline comes from the pack; swap it for L3's forecast once it lands.
- ``room_on_break``: a room on a break now in the simulated roster (``doctor.yaml`` ``breaks``).
Counts only: no complaint, level or flag of anyone, so the status page may show them.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime, time, timedelta
from functools import lru_cache
from typing import Literal

import pandas as pd
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select

from nexus.config import Settings
from nexus.db import Database
from nexus.db.models import QueueItemRow
from nexus.db.queue import LANE_RANK, QueueItem
from nexus.features.l2.doctor import doctor_config

URGENT_RANK = LANE_RANK["2"]  # 1, nurse-now (1.5) and 2 jump ahead of Levels 3-5
BUSY_RATIO = 1.25
BUSY_MIN_EXTRA = 5


class DelayReason(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Literal["emergencies_ahead", "busier_than_usual", "room_on_break"]
    n: int | None = None
    usual: float | None = None
    weekday: int | None = None
    hour: int | None = None
    room: str = ""
    simulated: bool = False


@lru_cache(maxsize=2)
def _usual(path: str, _mtime: int, start: str, end: str) -> dict[tuple[int, int], float]:
    log = pd.read_csv(path, usecols=["opd_date", "arrival_ts"], dtype={"opd_date": str})
    log = log[(log["opd_date"] >= start) & (log["opd_date"] <= end)]
    ts = pd.to_datetime(log["arrival_ts"])
    per = (
        pd.DataFrame({"date": log["opd_date"], "weekday": ts.dt.weekday, "hour": ts.dt.hour})
        .value_counts()
        .reset_index(name="n")
    )
    table: dict[tuple[int, int], float] = {}
    for rec in per.groupby(["weekday", "hour"])["n"].median().reset_index().to_dict("records"):
        table[(int(rec["weekday"]), int(rec["hour"]))] = float(rec["n"])
    return table


def usual_arrivals(cfg: Settings, weekday: int, hour: int) -> float | None:
    """Median arrivals in that weekday's hour on the train days (None without the pack)."""
    path = cfg.data_path("arrival_log")
    if not path.is_file():
        return None
    split = cfg.paths.splits["train"]
    table = _usual(str(path), path.stat().st_mtime_ns, str(split.start), str(split.end))
    return table.get((weekday, hour))


def _arrivals_last_hour(db: Database, now: datetime) -> int:
    with db.sessions() as s:
        n = s.scalar(
            select(func.count())
            .select_from(QueueItemRow)
            .where(QueueItemRow.arrival_ts > now - timedelta(hours=1), QueueItemRow.arrival_ts <= now)
        )
    return int(n or 0)


def _hhmm(text: str) -> time:
    h, m = (int(x) for x in str(text).split(":"))
    return time(h, m)


def delay_reasons(
    visit_id: str, items: Sequence[QueueItem], now: datetime, cfg: Settings, db: Database
) -> list[DelayReason]:
    """The reasons that apply to a waiting patient right now (empty when none, or not waiting)."""
    waiting = [it for it in items if it.status not in ("called", "seen")]
    me = next((i for i, it in enumerate(waiting) if it.visit_id == visit_id), None)
    if me is None:
        return []
    own = waiting[me]
    out: list[DelayReason] = []
    if LANE_RANK[str(own.level)] > URGENT_RANK:
        jumped = sum(
            LANE_RANK[str(it.level)] <= URGENT_RANK and it.arrival_ts > own.arrival_ts for it in waiting[:me]
        )
        if jumped:
            out.append(DelayReason(code="emergencies_ahead", n=jumped))
    usual = usual_arrivals(cfg, now.weekday(), now.hour)
    recent = _arrivals_last_hour(db, now)
    if usual is not None and recent >= max(usual * BUSY_RATIO, usual + BUSY_MIN_EXTRA):
        out.append(
            DelayReason(
                code="busier_than_usual",
                n=recent,
                usual=round(usual, 1),
                weekday=now.weekday(),
                hour=now.hour,
            )
        )
    for b in doctor_config(cfg).breaks:
        try:
            if _hhmm(b["start"]) <= now.time() < _hhmm(b["end"]):
                out.append(DelayReason(code="room_on_break", room=str(b.get("room", "")), simulated=True))
        except (KeyError, ValueError):
            continue
    return out


__all__ = ["DelayReason", "delay_reasons", "usual_arrivals"]
