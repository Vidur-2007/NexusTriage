"""Vital-sign cleaning: every row of the Part A cleaning table plus the real typo patterns (owner A)."""

from __future__ import annotations

import pytest

from nexus.config import Settings
from nexus.vitals import clean_vitals
from tests.conftest import make_record

# (overrides, vital, expected state, expected value or None, text expected in the note)
TABLE = [
    # blank -> missing
    ({"pulse_bpm": None}, "pulse_bpm", "missing", None, ""),
    ({"temp_c": None}, "temp_c", "missing", None, ""),
    ({"spo2_pct": None}, "spo2_pct", "missing", None, ""),
    # BP 0/0, or either value 0/blank -> both missing
    ({"bp_systolic": 0, "bp_diastolic": 0}, "bp_systolic", "missing", None, "not measured"),
    ({"bp_systolic": 0, "bp_diastolic": 0}, "bp_diastolic", "missing", None, "not measured"),
    ({"bp_systolic": 130, "bp_diastolic": 0}, "bp_systolic", "missing", None, "not measured"),
    ({"bp_systolic": None, "bp_diastolic": 80}, "bp_diastolic", "missing", None, "not measured"),
    # systolic < diastolic -> swap
    ({"bp_systolic": 70, "bp_diastolic": 120}, "bp_systolic", "recovered", 120, "swapped 70/120"),
    ({"bp_systolic": 70, "bp_diastolic": 120}, "bp_diastolic", "recovered", 70, "swapped"),
    # BP outside 20-260 -> implausible
    ({"bp_systolic": 300, "bp_diastolic": 90}, "bp_systolic", "implausible", None, "outside"),
    ({"bp_systolic": 120, "bp_diastolic": 15}, "bp_diastolic", "implausible", None, "outside"),
    ({"bp_systolic": 260, "bp_diastolic": 20}, "bp_systolic", "ok", 260, ""),
    # temperature: °F, decimal slips, implausible
    ({"temp_c": 101.3}, "temp_c", "recovered", 38.5, "°F"),
    ({"temp_c": 102.7}, "temp_c", "recovered", 39.3, "°F"),
    ({"temp_c": 98.2}, "temp_c", "recovered", 36.8, "°F"),
    ({"temp_c": 3.63}, "temp_c", "recovered", 36.3, "×10"),
    ({"temp_c": 364}, "temp_c", "recovered", 36.4, "÷10"),
    ({"temp_c": 96}, "temp_c", "recovered", 35.6, "°F"),
    ({"temp_c": 50}, "temp_c", "implausible", None, "re-measure"),
    ({"temp_c": 20}, "temp_c", "implausible", None, "re-measure"),
    ({"temp_c": 45.0}, "temp_c", "ok", 45.0, ""),
    ({"temp_c": 30.0}, "temp_c", "ok", 30.0, ""),
    # pulse: < 25 or > 250 -> implausible, never guessed
    ({"pulse_bpm": 722}, "pulse_bpm", "implausible", None, "re-measure"),
    ({"pulse_bpm": 9}, "pulse_bpm", "implausible", None, "re-measure"),
    ({"pulse_bpm": 24}, "pulse_bpm", "implausible", None, ""),
    ({"pulse_bpm": 251}, "pulse_bpm", "implausible", None, ""),
    ({"pulse_bpm": 25}, "pulse_bpm", "ok", 25, ""),
    ({"pulse_bpm": 250}, "pulse_bpm", "ok", 250, ""),
    # SpO2: > 100 or < 50 -> implausible
    ({"spo2_pct": 999}, "spo2_pct", "implausible", None, "re-measure"),
    ({"spo2_pct": 9}, "spo2_pct", "implausible", None, "re-measure"),
    ({"spo2_pct": 101}, "spo2_pct", "implausible", None, ""),
    ({"spo2_pct": 49}, "spo2_pct", "implausible", None, ""),
    ({"spo2_pct": 50}, "spo2_pct", "ok", 50, ""),
    ({"spo2_pct": 100}, "spo2_pct", "ok", 100, ""),
    # otherwise ok
    ({}, "bp_systolic", "ok", 120, ""),
    ({}, "temp_c", "ok", 37.0, ""),
]


@pytest.mark.parametrize(("overrides", "vital", "state", "value", "note"), TABLE)
def test_cleaning_table(
    base_settings: Settings,
    overrides: dict[str, object],
    vital: str,
    state: str,
    value: float | None,
    note: str,
) -> None:
    reading = clean_vitals(make_record(**overrides), base_settings).readings[vital]  # type: ignore[index]
    assert reading.state == state
    if value is None:
        assert reading.value is None
    else:
        assert reading.value == pytest.approx(value, abs=0.05)
    assert note in reading.note
    assert reading.raw == overrides.get(vital, reading.raw)


@pytest.mark.parametrize(
    ("overrides", "usable"),
    [
        ({}, 4),  # BP pair counts once
        ({"bp_systolic": 0, "bp_diastolic": 0}, 3),
        ({"bp_systolic": 70, "bp_diastolic": 120, "temp_c": 101.3}, 4),  # recovered counts
        ({"spo2_pct": 999, "pulse_bpm": 722}, 2),  # implausible does not
        ({"bp_systolic": None, "bp_diastolic": None, "pulse_bpm": None, "temp_c": None, "spo2_pct": None}, 0),
        ({"bp_systolic": 300, "bp_diastolic": 80}, 3),  # half a pair is not a usable BP
    ],
)
def test_usable_count(base_settings: Settings, overrides: dict[str, object], usable: int) -> None:
    assert clean_vitals(make_record(**overrides), base_settings).usable_count == usable


@pytest.mark.parametrize(("spo2", "doubt"), [(8.8, True), (9, True), (9.5, False), (999, False), (0, False)])
def test_escalate_on_doubt(base_settings: Settings, spo2: float, doubt: bool) -> None:
    notes = clean_vitals(make_record(spo2_pct=spo2), base_settings).escalate_on_doubt
    assert bool(notes) is doubt
    if doubt:
        assert "re-measure" in notes[0]
