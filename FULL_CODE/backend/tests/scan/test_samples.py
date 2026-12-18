"""Sample photos of the real rendered form, filled like a patient would (see samples/make_samples.py).

Harder than the Pillow forms in test_reader.py: the printed page with Telugu/Hindi text, scribbled
bubbles, wobbly ticks, pencil, a shadow across the page, a desk background and an EXIF-rotated photo.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from nexus.config import get_settings
from nexus.scan import read_form

SAMPLES = Path(__file__).parent / "samples"

EXPECTED: dict[str, dict[str, Any]] = {
    "A": {
        "fields": {"bp_systolic": "150", "bp_diastolic": "92", "pulse_bpm": "104", "temp_c": "37.0",
                   "spo2_pct": "95", "weight_kg": "68",
                   "age_years": "58", "age_months": None, "days": "2", "sex": "M", "pregnant": None,
                   "arrival_mode": "brought by family"},
        "ticked": {"problems": ["chest_pain", "breathing"], "conditions": ["diabetes"], "medicines": ["sugar_tab"]},
        "complaint": "chest pain, struggling to breathe for 2 days",
        "warnings": ["Handwriting in describe, medicines not read: check the boxes in the photo"],
    },
    "B": {
        "fields": {"bp_systolic": None, "bp_diastolic": None, "pulse_bpm": None, "temp_c": None,
                   "spo2_pct": None, "weight_kg": None,
                   "age_years": "24", "age_months": None, "days": "1", "sex": "F", "pregnant": "Y",
                   "arrival_mode": "walk-in"},
        "ticked": {"problems": ["fainting", "preg_bleed"]},
        "complaint": "fainting, bleeding in pregnancy for 1 day",
        "warnings": ["No vitals on the form: measure them before triage"],
    },
    "C": {
        "fields": {"bp_systolic": None, "bp_diastolic": None, "pulse_bpm": "132", "temp_c": "38.9",
                   "spo2_pct": "97", "weight_kg": "11",
                   "age_years": "1", "age_months": "8", "days": "1", "sex": "M", "pregnant": None,
                   "arrival_mode": "ambulance-referred"},
        "ticked": {"problems": ["fever", "fits"], "conditions": ["epilepsy"]},
        "complaint": "fever, fits for 1 day",
        "warnings": ["Not on the form: BP systolic, BP diastolic: measure",
                     "Handwriting in describe not read: check the boxes in the photo"],
    },
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_sample_photo(name: str) -> None:
    want = EXPECTED[name]
    scan = read_form((SAMPLES / f"sample-{name}.jpg").read_bytes(), get_settings().intake_form)
    assert scan.template_found
    assert {k: v.value for k, v in scan.fields.items()} == want["fields"]
    marked = [v.confidence for v in scan.fields.values() if v.value is not None]
    if name == "B":  # light pencil: read right, but every mark lands in the console's amber "check" band
        assert all(0.5 <= c < 0.8 for c in marked)
    else:
        assert all(c >= 0.8 for c in marked)
    assert scan.ticked == want["ticked"]
    assert scan.draft.chief_complaint == want["complaint"]
    assert scan.warnings == want["warnings"]
