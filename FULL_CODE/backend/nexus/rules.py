"""Rule floor: the primer's Section 3 decision steps (A-D) as a generic engine over ``rules.yaml``.

Input: the record, ``CleanVitals``, ``TextAnalysis`` and settings.
Output: ``RuleFloor``: every fired ``RuleHit`` with a reason filled from real values, the least
urgent level the rules allow (``max_allowed_level``, 5 when nothing fires) and ``level1_fired``.

Rule kinds (``vital`` in the YAML): one of the five vitals (fires on usable = ok/recovered readings
only), ``red_flag`` (one hit per code in ``text.flags``), ``text_sign`` (one hit per level-1 sign),
``doubt`` (implausible-but-critical readings, only when ``policy.escalate_on_doubt``) and
``age_only`` (fires on the age window alone, e.g. infants < 3 months are never Level 5).
Age windows are in years (``age_min`` inclusive, ``age_max`` exclusive) or months
(``age_min_months`` / ``age_max_months``). ``value_per_year`` makes an age-dependent threshold
(PALS: 70 + 2 x age in completed years).
"""

from __future__ import annotations

from typing import cast

from nexus.config import Rule, Settings
from nexus.contracts import CleanVitals, IntakeRecord, Level, RuleFloor, RuleHit, TextAnalysis

_VITALS = ("bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct")
_USABLE = ("ok", "recovered")


def _threshold(rule: Rule, rec: IntakeRecord) -> float:
    if not isinstance(rule.value, int | float):
        raise ValueError(f"rule {rule.id}: op {rule.op} needs a number")
    return float(rule.value) + rule.value_per_year * int(rec.age)


def _compare(value: float, rule: Rule, rec: IntakeRecord) -> bool:
    if rule.op == "between":
        if not isinstance(rule.value, tuple):
            raise ValueError(f"rule {rule.id}: 'between' needs [lo, hi]")
        return rule.value[0] <= value <= rule.value[1]
    target = _threshold(rule, rec)
    ops = {"<": value < target, "<=": value <= target, ">": value > target, ">=": value >= target}
    return ops[rule.op]


def _age_in_months(rec: IntakeRecord) -> float:
    return float(rec.age_months) if rec.age_months is not None else rec.age_years * 12.0


def _applies_to(rule: Rule, rec: IntakeRecord, text: TextAnalysis) -> bool:
    age, months = rec.age, _age_in_months(rec)
    outside = (
        (rule.age_min is not None and age < rule.age_min)
        or (rule.age_max is not None and age >= rule.age_max)
        or (rule.age_min_months is not None and months < rule.age_min_months)
        or (rule.age_max_months is not None and months >= rule.age_max_months)
    )
    if outside or (rule.pregnant and rec.pregnant != "Y"):
        return False
    return rule.requires_flag is None or rule.requires_flag in {f.code for f in text.flags}


def _hit(rule: Rule, inputs: dict[str, float | str | None], **fmt: object) -> RuleHit:
    return RuleHit(
        rule_id=rule.id,
        max_level=rule.max_level,
        reason=rule.reason.format(**fmt),
        primer_ref=rule.primer_ref,
        inputs=inputs,
    )


def _evaluate_vital(rule: Rule, rec: IntakeRecord, vitals: CleanVitals) -> list[RuleHit]:
    if rule.vital not in _VITALS:
        raise ValueError(f"rule {rule.id}: unknown vital {rule.vital!r}")
    reading = vitals.readings[rule.vital]  # type: ignore[index]
    if reading.state not in _USABLE or reading.value is None or not _compare(reading.value, rule, rec):
        return []
    inputs: dict[str, float | str | None] = {rule.vital: reading.value, "age_years": round(rec.age, 3)}
    if rule.emits_flag:
        inputs["code"] = rule.emits_flag
    limit = "" if rule.op == "between" else f"{_threshold(rule, rec):g}"
    return [_hit(rule, inputs, value=f"{reading.value:g}", limit=limit, age=f"{rec.age:g}")]


def _evaluate(
    rule: Rule, rec: IntakeRecord, vitals: CleanVitals, text: TextAnalysis, cfg: Settings
) -> list[RuleHit]:
    if rule.vital == "red_flag":
        return [_hit(rule, {"code": c}, code=c) for c in sorted({f.code for f in text.flags})]
    if rule.vital == "text_sign":
        return [_hit(rule, {"sign": s}, sign=s) for s in text.level1_signs]
    if rule.vital == "doubt":
        if not cfg.policy.escalate_on_doubt:
            return []
        return [_hit(rule, {"note": n}, sign=n) for n in vitals.escalate_on_doubt]
    if rule.vital == "age_only":
        months = _age_in_months(rec)
        return [_hit(rule, {"age_months": months}, age=f"{months:g} months")]
    return _evaluate_vital(rule, rec, vitals)


def rule_floor(rec: IntakeRecord, vitals: CleanVitals, text: TextAnalysis, cfg: Settings) -> RuleFloor:
    """Apply every rule in ``rules.yaml`` and return the floor (most urgent level any rule demands)."""
    hits = [
        hit
        for rule in cfg.rules.rules
        if _applies_to(rule, rec, text)
        for hit in _evaluate(rule, rec, vitals, text, cfg)
    ]
    floor = cast(Level, min((h.max_level for h in hits), default=5))
    return RuleFloor(max_allowed_level=floor, hits=hits, level1_fired=any(h.max_level == 1 for h in hits))
