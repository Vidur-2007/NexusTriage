"""Patient context flags (Part C spec, step 3; ``config/text/conditions.yaml``, ``medicines.yaml``).

``context_flags(rec, complaint_pids, cfg) -> ContextFlags`` from three sources:
- ``known_conditions`` (diabetic, hypertensive, asthma_copd, on_chemotherapy);
- ``current_medications`` (the same, plus on_insulin_or_sulfonylurea from insulin or sugar tablets);
- words in the complaint (``complaint_pids`` = ids of the complaint's non-negated phrase hits):
  "sugar ki bimari", "insulin", "chemo", "pet se hoon" / "6 mahine ka garbh" (pregnant),
  "delivery ke baad" / "prasav" (postpartum), "dhoop" / "working in sun" (heat_exposure).
``pregnant`` is also set by ``pregnant == "Y"``; ``age_band`` comes from the age (contract bands).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from nexus.config import Settings
from nexus.contracts import ContextFlags, IntakeRecord
from nexus.text._cache import compiled
from nexus.text.lexicon import Vocabulary, make_doc

AgeBand = Literal["<3m", "<1y", "<5y", "<8y", "<12y", "<15y", "<16y", ">=16y"]
FLAGS = (
    "diabetic",
    "on_insulin_or_sulfonylurea",
    "hypertensive",
    "asthma_copd",
    "on_chemotherapy",
    "pregnant",
    "postpartum",
    "heat_exposure",
)
# Upper bound (years, exclusive) of each age band, in order.
_AGE_BANDS: tuple[tuple[float, AgeBand], ...] = (
    (0.25, "<3m"),
    (1.0, "<1y"),
    (5.0, "<5y"),
    (8.0, "<8y"),
    (12.0, "<12y"),
    (15.0, "<15y"),
    (16.0, "<16y"),
)


def age_band(age_years: float) -> AgeBand:
    """Map an age in years (months/12 for infants) to the ContextFlags age band."""
    for upper, band in _AGE_BANDS:
        if age_years < upper:
            return band
    return ">=16y"


@dataclass(frozen=True)
class _ColumnConfig:
    phrases: dict[str, tuple[tuple[str, ...], ...]]  # flag -> token sequences


def _column(raw: dict[str, list[str]], cfg: Settings) -> _ColumnConfig:
    out = {}
    for flag, phrases in (raw or {}).items():
        out[str(flag)] = tuple(t for t in (tuple(make_doc(str(p), cfg).tokens) for p in phrases) if t)
    return _ColumnConfig(out)


def _build_conditions(cfg: Settings) -> _ColumnConfig:
    return _column(cfg.text.get("conditions", {}).get("conditions", {}), cfg)


def _build_medicines(cfg: Settings) -> _ColumnConfig:
    return _column(cfg.text.get("medicines", {}).get("medicines", {}), cfg)


def _column_flags(value: str | None, cc: _ColumnConfig, cfg: Settings) -> set[str]:
    tokens = make_doc(value or "", cfg).tokens
    flags = set()
    for flag, phrases in cc.phrases.items():
        for phrase in phrases:
            k = len(phrase)
            if any(tuple(tokens[i : i + k]) == phrase for i in range(len(tokens) - k + 1)):
                flags.add(flag)
                break
    return flags


def register(vocab: Vocabulary, cfg: Settings) -> dict[str, frozenset[int]]:
    """Register the complaint phrases of each flag; returns flag -> phrase ids."""
    raw = cfg.text.get("conditions", {}).get("complaint", {}) or {}
    return {str(flag): vocab.resolve(phrases, cfg) for flag, phrases in raw.items()}


def context_flags(
    rec: IntakeRecord, complaint_pids: set[int], flag_pids: dict[str, frozenset[int]], cfg: Settings
) -> ContextFlags:
    """ContextFlags for the record (contract Section 7)."""
    flags = _column_flags(rec.known_conditions, compiled(cfg, "conditions", _build_conditions), cfg)
    flags |= _column_flags(rec.current_medications, compiled(cfg, "medicines", _build_medicines), cfg)
    flags |= {flag for flag, pids in flag_pids.items() if pids & complaint_pids}
    if rec.pregnant == "Y":
        flags.add("pregnant")
    if "on_insulin_or_sulfonylurea" in flags:
        flags.add("diabetic")
    values = {name: name in flags for name in FLAGS}
    return ContextFlags(age_band=age_band(rec.age), **values)


__all__ = ["FLAGS", "age_band", "context_flags", "register"]
