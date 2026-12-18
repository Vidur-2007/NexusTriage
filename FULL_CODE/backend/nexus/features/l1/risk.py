"""F27 risk badges and age-specific vital bands (docs/specs/features/01-LAPTOP-1-SPEC.md F27).

``vital_bands(age_years, age_months, pregnant, settings)`` turns the vital-sign rules of
``config/rules.yaml`` that apply at that age into red (steps A/B) and amber (step C) zones per vital, inside
the plausible range of ``config/vitals.yaml``, and the "normal for age" gap between them. Read-only: the
rules engine stays the only thing that decides; the bands only draw what it would do.
``risk_badges(record, result, cfg)``: infant, child, elderly, pregnant, postpartum, insulin/sulfonylurea,
chemotherapy, ambulance-referred, from the form and the text reader's ``ContextFlags``.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from nexus.config import Rule, Settings
from nexus.contracts import IntakeRecord, TriageResult

BandVital = Literal["bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct"]
VITALS: tuple[BandVital, ...] = ("bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct")


class Zone(BaseModel):
    low: float
    high: float
    zone: Literal["red", "amber"]
    rule_id: str
    primer_ref: str


class Bands(BaseModel):
    plausible: tuple[float, float]
    zones: list[Zone]
    normal: tuple[float, float] = (0.0, 0.0)


class RiskBadge(BaseModel):
    code: str
    label: str


def _plausible(name: BandVital, settings: Settings) -> tuple[float, float]:
    v = settings.vitals
    lo, hi = {"bp_systolic": v.bp.plausible, "bp_diastolic": v.bp.plausible, "pulse_bpm": v.pulse_bpm.plausible,
              "temp_c": v.temp_c.plausible, "spo2_pct": v.spo2_pct.plausible}[name]  # fmt: skip
    return float(lo), float(hi)


def _applies(rule: Rule, age: float, months: float, pregnant: bool) -> bool:
    """The same age/pregnancy window as ``nexus.rules`` (min inclusive, max exclusive)."""
    outside = (
        (rule.age_min is not None and age < rule.age_min) or (rule.age_max is not None and age >= rule.age_max)
        or (rule.age_min_months is not None and months < rule.age_min_months)
        or (rule.age_max_months is not None and months >= rule.age_max_months)
    )  # fmt: skip
    return not outside and not (rule.pregnant and not pregnant) and rule.requires_flag is None


def vital_bands(
    age_years: int, age_months: int | None, pregnant: bool, settings: Settings
) -> dict[str, Bands]:
    """Red/amber zones and the normal gap per vital for one age (and pregnancy)."""
    age = age_months / 12 if age_months is not None else float(age_years)
    months = float(age_months) if age_months is not None else age_years * 12.0
    out: dict[str, Bands] = {}
    for name in VITALS:
        lo, hi = _plausible(name, settings)
        zones = []
        for r in settings.rules.rules:
            if r.vital != name or r.value is None or r.step == "D" or not _applies(r, age, months, pregnant):
                continue
            if isinstance(r.value, tuple):
                low, high = r.value
            else:
                limit = float(r.value) + r.value_per_year * int(age)
                low, high = (lo, limit) if r.op in ("<", "<=") else (limit, hi)
            zones.append(Zone(low=low, high=high, zone="amber" if r.step == "C" else "red", rule_id=r.id,
                              primer_ref=r.primer_ref))  # fmt: skip
        out_zones = sorted(zones, key=lambda z: z.low)
        out[name] = Bands(plausible=(lo, hi), zones=out_zones, normal=_normal(out_zones, lo, hi, name))
    return out


def _normal(zones: list[Zone], lo: float, hi: float, name: str) -> tuple[float, float]:
    """The plausible range with the zones eaten from both ends (touching within one unit, 0.15 °C)."""
    tol = 0.15 if name == "temp_c" else 1.0
    a, b, changed = lo, hi, True
    while changed:
        changed = False
        for z in zones:
            if z.low <= a + tol and z.high > a:
                a, changed = z.high, True
            if z.high >= b - tol and z.low < b:
                b, changed = z.low, True
    return a, b


def risk_badges(record: IntakeRecord, result: TriageResult, cfg: dict[str, Any]) -> list[RiskBadge]:
    """The patient's risk badges, most specific first."""
    ctx = result.text.context
    age = record.age
    checks = [
        ("infant", age < float(cfg.get("infant_below_months", 3)) / 12, "Infant under 3 months"),
        (
            "child",
            float(cfg.get("infant_below_months", 3)) / 12 <= age < float(cfg.get("child_below", 5)),
            "Child under 5",
        ),
        ("elderly", age >= float(cfg.get("elderly_min_age", 65)), f"Elderly ({age:g} y)"),
        ("pregnant", record.pregnant == "Y" or ctx.pregnant, "Pregnant"),
        ("postpartum", ctx.postpartum, "Postpartum"),
        ("insulin", ctx.on_insulin_or_sulfonylurea, "Diabetic on insulin/sulfonylurea"),
        ("chemotherapy", ctx.on_chemotherapy, "On chemotherapy"),
        ("ambulance", record.arrival_mode == "ambulance-referred", "Ambulance-referred"),
    ]
    return [RiskBadge(code=code, label=label) for code, hit, label in checks if hit]
