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
