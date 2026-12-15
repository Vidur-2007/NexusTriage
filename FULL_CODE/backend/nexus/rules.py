"""Rule floor: the primer's Section 3 decision steps as a generic engine over ``rules.yaml``.

Input: the record, ``CleanVitals``, ``TextAnalysis`` and settings.
Output: ``RuleFloor``: every fired ``RuleHit`` with a reason filled from real values, the least
urgent level the rules allow (``max_allowed_level``, 5 when nothing fires) and ``level1_fired``.
Only usable readings (ok / recovered) fire vital rules; implausible ones fire only through
``escalate_on_doubt`` (rule vital ``doubt``) when ``policy.escalate_on_doubt`` is on.
"""

from __future__ import annotations

from typing import cast

from nexus.config import Rule, Settings
from nexus.contracts import CleanVitals, IntakeRecord, Level, RuleFloor, RuleHit, TextAnalysis

_VITALS = ("bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct")
_USABLE = ("ok", "recovered")


def _compare(value: float, rule: Rule) -> bool:
    target = rule.value
    if rule.op == "between":
        if not isinstance(target, tuple):
            raise ValueError(f"rule {rule.id}: 'between' needs [lo, hi]")
        return target[0] <= value <= target[1]
    if not isinstance(target, int | float):
        raise ValueError(f"rule {rule.id}: op {rule.op} needs a number")
    ops = {"<": value < target, "<=": value <= target, ">": value > target, ">=": value >= target}
    return ops[rule.op]


def _applies_to(rule: Rule, rec: IntakeRecord) -> bool:
    age = rec.age
    if rule.age_min is not None and age < rule.age_min:
        return False
    if rule.age_max is not None and age >= rule.age_max:
        return False
    return not (rule.pregnant and rec.pregnant != "Y")


def _hit(rule: Rule, inputs: dict[str, float | str | None], **fmt: object) -> RuleHit:
    return RuleHit(
        rule_id=rule.id,
        max_level=rule.max_level,
        reason=rule.reason.format(**fmt),
        primer_ref=rule.primer_ref,
        inputs=inputs,
    )


def _evaluate(rule: Rule, vitals: CleanVitals, text: TextAnalysis, cfg: Settings) -> list[RuleHit]:
    if rule.vital == "red_flag":
        codes = sorted({f.code for f in text.flags})
        return [_hit(rule, {"code": c}, code=c) for c in codes]
    if rule.vital == "text_sign":
        return [_hit(rule, {"sign": s}, sign=s) for s in text.level1_signs]
    if rule.vital == "doubt":
        if not cfg.policy.escalate_on_doubt:
            return []
        return [_hit(rule, {"note": n}, sign=n) for n in vitals.escalate_on_doubt]
    if rule.vital not in _VITALS:
        raise ValueError(f"rule {rule.id}: unknown vital {rule.vital!r}")
    reading = vitals.readings[rule.vital]  # type: ignore[index]
    if reading.state not in _USABLE or reading.value is None or not _compare(reading.value, rule):
        return []
    inputs: dict[str, float | str | None] = {rule.vital: reading.value}
    if rule.emits_flag:
        inputs["code"] = rule.emits_flag
    return [_hit(rule, inputs, value=f"{reading.value:g}")]


def rule_floor(rec: IntakeRecord, vitals: CleanVitals, text: TextAnalysis, cfg: Settings) -> RuleFloor:
    """Apply every rule in ``rules.yaml`` and return the floor (most urgent level any rule demands)."""
    hits = [
        hit
        for rule in cfg.rules.rules
        if _applies_to(rule, rec)
        for hit in _evaluate(rule, vitals, text, cfg)
    ]
    floor = cast(Level, min((h.max_level for h in hits), default=5))
    return RuleFloor(max_allowed_level=floor, hits=hits, level1_fired=any(h.max_level == 1 for h in hits))
