"""The gate reproduces ``train_labels.assessable`` on every training row (owner A; needs the pack)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from nexus import text
from nexus.config import Settings
from nexus.gate import check_assessable
from nexus.pipeline import read_intake_csv, records_from_frame
from nexus.vitals import clean_vitals
from tests.conftest import make_record


@pytest.mark.data
def test_gate_reproduces_assessable_on_all_training_rows(real_data: Path, base_settings: Settings) -> None:
    intake = read_intake_csv(real_data / "intake_train.csv")
    labels = pd.read_csv(real_data / "train_labels.csv").set_index("visit_id")["assessable"]
    mismatches = []
    for rec in records_from_frame(intake):
        v, t = clean_vitals(rec, base_settings), text.analyse(rec, base_settings)
        if int(check_assessable(rec, v, t, base_settings).assessable) != int(labels[rec.visit_id]):
            mismatches.append(rec.visit_id)
    assert len(intake) == 21_455
    assert mismatches == []


NO_VITALS = {"bp_systolic": None, "bp_diastolic": None, "pulse_bpm": None, "temp_c": None, "spo2_pct": None}


@pytest.mark.parametrize(
    ("overrides", "assessable"),
    [
        ({"chief_complaint": "OPD", **NO_VITALS}, False),
        ({"chief_complaint": None, **NO_VITALS}, False),  # blank cell
        ({"chief_complaint": "  Dr Ko Dikhana Hai ", **NO_VITALS, "temp_c": 37.0}, False),  # 1 usable vital
        ({"chief_complaint": "?", **NO_VITALS, "bp_systolic": 120, "bp_diastolic": 80}, False),  # BP pair = 1
        ({"chief_complaint": "?", **NO_VITALS, "temp_c": 101.3, "pulse_bpm": 90}, True),  # recovered counts
        (
            {"chief_complaint": "?", **NO_VITALS, "temp_c": 37.0, "spo2_pct": 999},
            False,
        ),  # implausible doesn't
        ({"chief_complaint": "same", **NO_VITALS, "temp_c": 37.0, "pulse_bpm": 80}, True),
        ({"chief_complaint": "bukhar hai", **NO_VITALS}, True),  # clinical text, no vitals
    ],
)
def test_gate_edges(base_settings: Settings, overrides: dict[str, object], assessable: bool) -> None:
    rec = make_record(**overrides)
    gate = check_assessable(
        rec, clean_vitals(rec, base_settings), text.analyse(rec, base_settings), base_settings
    )
    assert gate.assessable is assessable
