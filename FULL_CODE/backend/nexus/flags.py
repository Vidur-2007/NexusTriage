"""Final red-flag list (primer Section 4; Part A spec, ``flags.py``).

Input: ``TextAnalysis``, ``ModelOutput``, ``CleanVitals`` and the final level.
Output: sorted, unique RF_ codes from the 30-code list: lexicon flags, vital-derived flags
(rules with ``emits_flag``, e.g. RF_HIGH_FEVER_INFANT) and model flags at or above their threshold
(``models.yaml: flag_thresholds``, default ``policy.default_flag_threshold``). When
``policy.drop_flags_when_level_ge_3`` is on and the level is 3-5 the list is empty (labels never
carry flags on L3-5). ABSTAIN keeps its flags.
"""

from __future__ import annotations

import math

from nexus.config import Rule, Settings
from nexus.contracts import CleanVitals, LevelOrAbstain, ModelOutput, TextAnalysis

# Age range [lower, upper) in years covered by each ContextFlags age band.
_BAND_RANGE: dict[str, tuple[float, float]] = {
    "<3m": (0.0, 0.25),
    "<1y": (0.25, 1.0),
    "<5y": (1.0, 5.0),
    "<8y": (5.0, 8.0),
    "<12y": (8.0, 12.0),
    "<15y": (12.0, 15.0),
    "<16y": (15.0, 16.0),
    ">=16y": (16.0, math.inf),
}
_VITALS = ("bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct")


def _band_inside(rule: Rule, band: str) -> bool:
    lo, hi = _BAND_RANGE[band]
    return (rule.age_min is None or lo >= rule.age_min) and (rule.age_max is None or hi <= rule.age_max)


def _vital_flags(text: TextAnalysis, vitals: CleanVitals, cfg: Settings) -> set[str]:
    codes: set[str] = set()
    for rule in cfg.rules.rules:
        if not rule.emits_flag or rule.vital not in _VITALS or not _band_inside(rule, text.context.age_band):
            continue
        reading = vitals.readings[rule.vital]  # type: ignore[index]
        if reading.state not in ("ok", "recovered") or reading.value is None:
            continue
        if isinstance(rule.value, int | float) and _passes(reading.value, rule.op, float(rule.value)):
            codes.add(rule.emits_flag)
    return codes


def _passes(value: float, op: str, target: float) -> bool:
    return {"<": value < target, "<=": value <= target, ">": value > target, ">=": value >= target}.get(
        op, False
    )


def merge(
    text: TextAnalysis, model: ModelOutput, vitals: CleanVitals, level: LevelOrAbstain, cfg: Settings
) -> list[str]:
    """Union of lexicon, vital and model flags, filtered by the level policy and the code list."""
    if cfg.policy.drop_flags_when_level_ge_3 and isinstance(level, int) and level >= 3:
        return []
    thresholds = cfg.models.get("flag_thresholds", {}) or {}
    default = cfg.policy.default_flag_threshold
    codes = {f.code for f in text.flags}
    codes |= _vital_flags(text, vitals, cfg)
    codes |= {c for c, p in model.flag_probs.items() if p >= float(thresholds.get(c, default))}
    allowed = set(cfg.rules.red_flag_codes)
    return sorted(c for c in codes if c in allowed)
