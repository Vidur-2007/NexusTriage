"""F6 tokens, "call next" and the waiting-area display (L2 spec "F6"; primer Section 2 for the queue order).

- Token numbers: a pack visit keeps its ``token_no`` from ``arrival_log.csv``; any other visit gets the
  next number for its OPD date, above both the pack's numbers for that date and every token already
  issued, so a live visit added during a replay never collides with a pack token still to arrive.
- Call next: the first item in ``list_queue`` order whose status is not called or seen.
- Display: tokens and rooms only. ``DisplayPayload`` has no field for a complaint, level, department or
  flag, so the public screen cannot show one. Rooms are simulated (the brief gives two doctors).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from statistics import median
from typing import Any

import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from nexus.config import Settings
from nexus.db.queue import QueueItem
from nexus.features.l2._config import feature_config

_DEFAULTS: dict[str, Any] = {
    "enabled": True,
    "rooms": ["Room 1", "Room 2"],
    "display_next": 10,
    "rotate_languages_s": 8,
    "announce": True,
}
_DONE = ("called", "seen")


class TokensConfig(BaseModel):
    """The ``config/features/tokens.yaml`` settings."""

    enabled: bool = True
    rooms: list[str] = Field(default_factory=lambda: ["Room 1", "Room 2"], min_length=1)
    display_next: int = Field(default=10, ge=1)
    rotate_languages_s: float = Field(default=8, gt=0)
    announce: bool = True


class NowCalling(BaseModel):
    model_config = ConfigDict(extra="forbid")

    token: int
    room: str = Field(description="simulated room name")
    called_at: datetime


class DisplayPayload(BaseModel):
    """What the waiting-area screen may show: tokens, rooms, counts. Never clinical data."""

    model_config = ConfigDict(extra="forbid")

    now_calling: list[NowCalling]
    next_tokens: list[int]
    waiting: int
    typical_wait_min: float | None = Field(description="median expected wait of the waiting patients (F4)")
    rotate_languages_s: float
    announce: bool
    updated_at: datetime


@dataclass(frozen=True)
class Call:
    """A called patient as the tokens table stores it."""

    token: int
    room: str
    called_at: datetime


def tokens_config(cfg: Settings) -> TokensConfig:
    """``config/features/tokens.yaml`` (spec defaults until the file is loaded)."""
    return TokensConfig.model_validate(feature_config(cfg, "tokens", _DEFAULTS))


def pack_tokens(cfg: Settings) -> dict[str, tuple[date, int]]:
    """``visit_id -> (opd_date, token_no)`` from ``arrival_log.csv`` (empty without the pack); cached."""
    path = cfg.data_path("arrival_log")
    if not path.is_file():
        return {}
    return _read_tokens(str(path), path.stat().st_mtime_ns)


@lru_cache(maxsize=2)
def _read_tokens(path: str, _mtime: int) -> dict[str, tuple[date, int]]:
    log = pd.read_csv(Path(path), usecols=["visit_id", "opd_date", "token_no"], dtype={"visit_id": str})
    days = pd.to_datetime(log["opd_date"]).dt.date
    return {
        str(v): (d, int(t))
        for v, d, t in zip(log["visit_id"], days, log["token_no"], strict=True)
        if pd.notna(t)
    }


def _pack_max(cfg: Settings, opd_date: date) -> int:
    return max((t for d, t in pack_tokens(cfg).values() if d == opd_date), default=0)


def token_for(visit_id: str, opd_date: date, cfg: Settings, issued: Iterable[int]) -> int:
    """The token of a visit: the pack's ``token_no``, else one above everything used that date."""
    pack = pack_tokens(cfg).get(visit_id)
    if pack is not None and pack[0] == opd_date:
        return pack[1]
    return max(_pack_max(cfg, opd_date), max(issued, default=0)) + 1


def pick_next(items: Sequence[QueueItem]) -> QueueItem | None:
    """The next patient to call: first in ``list_queue`` order that is not already called or seen."""
    return next((it for it in items if it.status not in _DONE), None)


def build_display(
    items: Sequence[QueueItem],
    tokens: dict[str, int],
    calls: Sequence[Call],
    waits_p50: dict[str, float],
    now: datetime,
    cfg: Settings,
) -> DisplayPayload:
    """The display payload: latest call per room, the next tokens in call order, the typical wait."""
    tc = tokens_config(cfg)
    latest: dict[str, Call] = {}
    for c in calls:
        if c.room not in latest or c.called_at > latest[c.room].called_at:
            latest[c.room] = c
    waiting = [it for it in items if it.status not in _DONE and it.visit_id in tokens]
    p50 = [waits_p50[it.visit_id] for it in waiting if it.visit_id in waits_p50]
    return DisplayPayload(
        now_calling=[
            NowCalling(token=c.token, room=c.room, called_at=c.called_at)
            for c in sorted(latest.values(), key=lambda c: c.called_at, reverse=True)
        ],
        next_tokens=[tokens[it.visit_id] for it in waiting[: tc.display_next]],
        waiting=len(waiting),
        typical_wait_min=round(median(p50), 1) if p50 else None,
        rotate_languages_s=tc.rotate_languages_s,
        announce=tc.announce,
        updated_at=now,
    )


__all__ = [
    "Call",
    "DisplayPayload",
    "NowCalling",
    "TokensConfig",
    "build_display",
    "pack_tokens",
    "pick_next",
    "token_for",
    "tokens_config",
]
