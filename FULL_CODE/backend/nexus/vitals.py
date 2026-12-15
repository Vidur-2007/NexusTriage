"""Vital-sign cleaning (primer Sections 7 and 8; Part A spec, ``vitals.py`` table).

Input: one ``IntakeRecord`` and the ``vitals.yaml`` section of the settings.
Output: ``CleanVitals``: every reading in canonical units with a state (ok / recovered /
implausible / missing) and a human-readable note, the primer Section 7 ``usable_count`` (BP pair
counts once, recovered counts as usable) and ``escalate_on_doubt`` notes for implausible readings
whose only sensible reading is critical.
"""

from __future__ import annotations

from nexus.config import BpConfig, DoubtRule, RangeConfig, Settings, TempConfig
from nexus.contracts import CleanVitals, IntakeRecord, VitalName, VitalReading

_USABLE = ("ok", "recovered")
_BP_NAMES: tuple[VitalName, ...] = ("bp_systolic", "bp_diastolic")
_SINGLE_NAMES: tuple[VitalName, ...] = ("pulse_bpm", "temp_c", "spo2_pct")


def _inside(value: float, bounds: tuple[float, float]) -> bool:
    return bounds[0] <= value <= bounds[1]


def _missing(name: VitalName, raw: float | None, note: str = "") -> VitalReading:
    return VitalReading(name=name, raw=raw, value=None, state="missing", note=note)


def _clean_range(name: VitalName, raw: float | None, cfg: RangeConfig, unit: str) -> VitalReading:
    """Plain plausibility check: in range -> ok, otherwise implausible (never guessed)."""
    if raw is None:
        return _missing(name, raw)
    if _inside(raw, cfg.plausible):
        return VitalReading(name=name, raw=raw, value=raw, state="ok")
    lo, hi = cfg.plausible
    note = f"{raw:g} {unit} outside {lo:g}–{hi:g}: re-measure"
    return VitalReading(name=name, raw=raw, value=None, state="implausible", note=note)


def _clean_bp(sys_raw: float | None, dia_raw: float | None, cfg: BpConfig) -> dict[VitalName, VitalReading]:
    """BP 0 or a blank half means 'not measured'; a reversed pair is swapped back."""
    if sys_raw is None or dia_raw is None or (cfg.zero_is_missing and (sys_raw == 0 or dia_raw == 0)):
        note = "BP not measured (blank or 0)"
        return {
            "bp_systolic": _missing("bp_systolic", sys_raw, note),
            "bp_diastolic": _missing("bp_diastolic", dia_raw, note),
        }
    sys_v, dia_v, swapped = sys_raw, dia_raw, False
    if cfg.swap_if_systolic_lt_diastolic and sys_raw < dia_raw:
        sys_v, dia_v, swapped = dia_raw, sys_raw, True
    out: dict[VitalName, VitalReading] = {}
    halves: tuple[tuple[VitalName, float, float], ...] = (
        ("bp_systolic", sys_raw, sys_v),
        ("bp_diastolic", dia_raw, dia_v),
    )
    for name, raw, value in halves:
        if not _inside(value, cfg.plausible):
            note = f"{value:g} mmHg outside {cfg.plausible[0]:g}–{cfg.plausible[1]:g}: re-measure"
            out[name] = VitalReading(name=name, raw=raw, value=None, state="implausible", note=note)
        elif swapped:
            note = f"swapped {sys_raw:g}/{dia_raw:g} → {sys_v:g}/{dia_v:g}"
            out[name] = VitalReading(name=name, raw=raw, value=value, state="recovered", note=note)
        else:
            out[name] = VitalReading(name=name, raw=raw, value=value, state="ok")
    return out


def _clean_temp(raw: float | None, cfg: TempConfig) -> VitalReading:
    """°C as recorded; °F converted; decimal slips (3.63, 364) shifted; otherwise implausible."""
    if raw is None:
        return _missing("temp_c", raw)
    if _inside(raw, cfg.plausible):
        return VitalReading(name="temp_c", raw=raw, value=raw, state="ok")
    candidates = (
        (cfg.fahrenheit, (raw - 32.0) * 5.0 / 9.0, "read as °F"),
        (cfg.decimal_slip_x10, raw * 10.0, "decimal slip ×10"),
        (cfg.decimal_slip_div10, raw / 10.0, "decimal slip ÷10"),
    )
    for window, converted, how in candidates:
        if _inside(raw, window) and _inside(round(converted, 1), cfg.plausible):
            value = round(converted, 1)
            note = f"{raw:g} {how} → {value:g} °C"
            return VitalReading(name="temp_c", raw=raw, value=value, state="recovered", note=note)
    note = f"{raw:g} is not a believable temperature: re-measure"
    return VitalReading(name="temp_c", raw=raw, value=None, state="implausible", note=note)


def _usable_count(readings: dict[VitalName, VitalReading]) -> int:
    """Primer Section 7: BP pair counts once; recovered counts as usable."""
    bp_ok = all(readings[n].state in _USABLE for n in _BP_NAMES)
    others = sum(readings[n].state in _USABLE for n in _SINGLE_NAMES)
    return int(bp_ok) + others


def _doubts(readings: dict[VitalName, VitalReading], rules: list[DoubtRule]) -> list[str]:
    notes: list[str] = []
    for rule in rules:
        reading = readings[rule.vital]
        if reading.state != "implausible" or reading.raw is None:
            continue
        if _inside(reading.raw, rule.raw_range) and reading.raw * rule.factor < rule.critical_below:
            notes.append(rule.note.format(raw=reading.raw, value=reading.raw * rule.factor))
    return notes


def clean_vitals(rec: IntakeRecord, cfg: Settings) -> CleanVitals:
    """Clean the five recorded vitals of one intake record."""
    vc = cfg.vitals
    readings = _clean_bp(rec.bp_systolic, rec.bp_diastolic, vc.bp)
    readings["pulse_bpm"] = _clean_range("pulse_bpm", rec.pulse_bpm, vc.pulse_bpm, "bpm")
    readings["temp_c"] = _clean_temp(rec.temp_c, vc.temp_c)
    readings["spo2_pct"] = _clean_range("spo2_pct", rec.spo2_pct, vc.spo2_pct, "%")
    return CleanVitals(
        readings=readings,
        usable_count=_usable_count(readings),
        escalate_on_doubt=_doubts(readings, vc.escalate_on_doubt),
    )
