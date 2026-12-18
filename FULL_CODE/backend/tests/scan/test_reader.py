"""Offline paper-form reader (nexus/scan/reader.py) on synthetic photos of the printed form."""

from __future__ import annotations

import io
import logging
import os
import time
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from nexus.api import create_app
from nexus.config import get_settings
from nexus.contracts import IntakeRecord
from nexus.pipeline import triage
from nexus.scan import FormScan, ImageTooLargeError, read_form
from nexus.scan.reader import NO_MARKERS
from tests.scan.synth import Fill, draw_form, photograph

log = logging.getLogger(__name__)

VITALS = {"bp_systolic": "150", "bp_diastolic": "92", "pulse_bpm": "104", "temp_c": "370", "spo2_pct": "95",
          "weight_kg": "68"}  # fmt: skip
CHEST = Fill(
    digits={**VITALS, "age_years": "58", "days": "2"},
    choices={"sex": "M", "arrival_mode": "walk-in"},
    ticks=["problems.chest_pain", "problems.breathing", "conditions.diabetes", "medicines.sugar_tab"],
)


@pytest.fixture(scope="module")
def cfg() -> dict[str, Any]:
    return get_settings().intake_form


@pytest.fixture(scope="module")
def chest_page(cfg: dict[str, Any]) -> Image.Image:
    return draw_form(cfg, CHEST)


def _assert_chest(scan: FormScan) -> None:
    assert scan.template_found
    assert {k: v.value for k, v in scan.fields.items()} == {
        "bp_systolic": "150",
        "bp_diastolic": "92",
        "pulse_bpm": "104",
        "temp_c": "37.0",
        "spo2_pct": "95",
        "weight_kg": "68",
        "age_years": "58",
        "age_months": None,
        "days": "2",
        "sex": "M",
        "pregnant": None,
        "arrival_mode": "walk-in",
    }
    assert scan.ticked == {
        "problems": ["chest_pain", "breathing"],
        "conditions": ["diabetes"],
        "medicines": ["sugar_tab"],
    }
    d = scan.draft
    assert d.chief_complaint == "chest pain, struggling to breathe for 2 days"
    assert d.known_conditions == "diabetes"
    assert d.current_medications == "sugar ki goli"
    assert (d.age_years, d.age_months, d.sex, d.pregnant, d.arrival_mode) == ("58", "", "M", "", "walk-in")
    assert (d.bp_systolic, d.bp_diastolic, d.pulse_bpm, d.temp_c, d.spo2_pct) == (
        "150",
        "92",
        "104",
        "37.0",
        "95",
    )
    assert d.weight_kg == "68"
    assert scan.warnings == []
    assert scan.fields["age_years"].source == "marks"
    assert scan.fields["age_years"].confidence > 0.9


PHOTOS: dict[str, dict[str, Any]] = {
    "clean": {},
    "rotated_skewed_small": {"angle_deg": 7, "skew": 0.06, "scale": 0.6, "background": 110},
    "upside_down": {"angle_deg": 180},
    "sideways": {"angle_deg": -92, "size": (2600, 2000)},
    "uneven_light_noise": {"lighting": (1.0, 0.55), "noise": 6},
    "jpeg_q60": {"jpeg_quality": 60},
    "everything": {
        "angle_deg": -9,
        "skew": 0.05,
        "scale": 0.65,
        "lighting": (0.6, 1.0),
        "noise": 5,
        "jpeg_quality": 60,
    },
}


@pytest.mark.parametrize("name", list(PHOTOS))
def test_reads_photo(name: str, cfg: dict[str, Any], chest_page: Image.Image) -> None:
    _assert_chest(read_form(photograph(chest_page, **PHOTOS[name]), cfg))


def test_draft_triages_to_chest_pain_flag(cfg: dict[str, Any], chest_page: Image.Image) -> None:
    d = read_form(photograph(chest_page), cfg).draft
    rec = IntakeRecord(
        visit_id="SCAN-1",
        arrival_ts=datetime(2026, 8, 25, 10, 0),
        age_years=int(d.age_years),
        sex=d.sex,  # type: ignore[arg-type]
        arrival_mode=d.arrival_mode,  # type: ignore[arg-type]
        chief_complaint=d.chief_complaint,
        known_conditions=d.known_conditions,
        current_medications=d.current_medications,
        bp_systolic=float(d.bp_systolic),
        bp_diastolic=float(d.bp_diastolic),
        pulse_bpm=float(d.pulse_bpm),
        temp_c=float(d.temp_c),
        spo2_pct=float(d.spo2_pct),
    )
    result = triage(rec, explain=False)
    codes = {f.code for f in result.text.flags}
    assert "RF_CHEST_PAIN_CARDIAC" in codes
    assert result.text.context.diabetic


def test_cross_tick_counts(cfg: dict[str, Any]) -> None:
    fill = Fill(digits={"age_years": "30"}, choices={"sex": "F"}, cross_ticks=["problems.fever"])
    scan = read_form(photograph(draw_form(cfg, fill)), cfg)
    assert scan.ticked == {"problems": ["fever"]}
    assert scan.draft.chief_complaint == "fever"


def test_two_digits_in_one_column_is_left_blank(cfg: dict[str, Any]) -> None:
    fill = Fill(digits={"age_years": "58"}, choices={"sex": "M"}, extra_bubbles=["age_years.2.3"])
    fill.ticks = ["problems.fever"]
    scan = read_form(photograph(draw_form(cfg, fill)), cfg)
    age = scan.fields["age_years"]
    assert age.value is None
    assert age.note == "two digits marked"
    assert scan.draft.age_years == ""
    assert "age years: two digits marked; ask the patient" in scan.warnings


def test_two_choices_is_left_blank(cfg: dict[str, Any]) -> None:
    fill = Fill(digits={"age_years": "40"}, choices={"sex": "M"}, extra_bubbles=["sex.F"])
    fill.ticks = ["problems.cough"]
    scan = read_form(photograph(draw_form(cfg, fill)), cfg)
    assert scan.fields["sex"].value is None
    assert scan.fields["sex"].note == "two choices marked"
    assert scan.draft.sex == ""


def test_blank_form(cfg: dict[str, Any]) -> None:
    scan = read_form(photograph(draw_form(cfg)), cfg)
    assert scan.template_found
    assert all(g.value is None for g in scan.fields.values())
    assert all(g.note == "not marked" for g in scan.fields.values())
    assert scan.ticked == {}
    assert scan.draft.model_dump() == dict.fromkeys(scan.draft.model_dump(), "")
    assert scan.warnings == [
        "No vitals on the form: measure them before triage",
        "Nothing ticked under problems: ask the patient what the problem is",
    ]
    assert set(scan.crops) == {"describe", "medicines"}
    assert scan.crops["describe"].startswith("data:image/png;base64,")
    assert scan.page_preview.startswith("data:image/jpeg;base64,")


def test_no_markers(cfg: dict[str, Any]) -> None:
    scan = read_form(photograph(draw_form(cfg, CHEST, markers=False)), cfg)
    assert not scan.template_found
    assert scan.warnings == [NO_MARKERS]
    assert scan.fields == {}


def test_since_today_after_delivery_and_handwriting(cfg: dict[str, Any]) -> None:
    fill = Fill(
        digits={**VITALS, "age_years": "24", "days": "0"},
        choices={"sex": "F", "pregnant": "N", "arrival_mode": "brought by family"},
        ticks=["problems.bleeding", "conditions.delivered"],
        writing=["describe"],
    )
    scan = read_form(photograph(draw_form(cfg, fill)), cfg)
    assert scan.draft.chief_complaint == "bleeding since today, after delivery"
    assert scan.draft.known_conditions == ""
    assert scan.draft.arrival_mode == "brought by family"
    assert scan.warnings == ["Handwriting in describe not read: check the boxes in the photo"]


def test_consistency_warnings(cfg: dict[str, Any]) -> None:
    fill = Fill(
        digits={**VITALS, "age_years": "35", "age_months": "6"},
        choices={"sex": "M", "pregnant": "Y"},
        ticks=["problems.headache"],
    )
    scan = read_form(photograph(draw_form(cfg, fill)), cfg)
    assert scan.draft.age_months == "6"
    assert scan.draft.pregnant == "Y"  # reported, not corrected: the nurse decides
    assert scan.warnings == [
        "Months filled for a patient aged 2 or more: check age and months",
        "Pregnancy marked for a male patient: check sex and pregnancy",
    ]


def test_vitals_decimals_ranges_and_gaps(cfg: dict[str, Any]) -> None:
    fill = Fill(
        digits={
            "bp_systolic": "88",
            "pulse_bpm": "132",
            "temp_c": "389",
            "spo2_pct": "140",
            "age_years": "6",
        },
        choices={"sex": "F"},
        ticks=["problems.fever"],
    )
    fill.extra_bubbles = []
    scan = read_form(photograph(draw_form(cfg, fill)), cfg)
    d = scan.draft
    assert (d.bp_systolic, d.bp_diastolic, d.pulse_bpm, d.temp_c, d.spo2_pct) == (
        "88",
        "",
        "132",
        "38.9",
        "140",
    )
    assert scan.warnings == [
        "Not on the form: BP diastolic: measure",
        "SpO2 % read as 140: outside 50-100, check",
    ]


def test_temperature_without_its_decimal_digit(cfg: dict[str, Any]) -> None:
    fill = Fill(digits={**VITALS, "temp_c": "38 "}, choices={"sex": "M"}, ticks=["problems.fever"])
    scan = read_form(photograph(draw_form(cfg, fill)), cfg)
    assert scan.fields["temp_c"].value == "38"
    assert scan.fields["temp_c"].note == "decimal not marked: check"
    assert scan.fields["temp_c"].confidence < 0.8


def test_unreadable_and_oversized(cfg: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="not a readable image"):
        read_form(b"definitely not an image", cfg)
    small = {**cfg, "read": {**cfg["read"], "max_image_bytes": 100}}
    with pytest.raises(ImageTooLargeError):
        read_form(photograph(draw_form(cfg)), small)


def test_runtime_on_12mp_photo(cfg: dict[str, Any], chest_page: Image.Image) -> None:
    photo = photograph(chest_page, size=(4000, 3000), angle_deg=88, scale=0.95, jpeg_quality=90)
    assert Image.open(io.BytesIO(photo)).size == (4000, 3000)
    read_form(photo, cfg)  # warm-up (imports, caches)
    start = time.perf_counter()
    scan = read_form(photo, cfg)
    elapsed = time.perf_counter() - start
    log.info("read_form on a 4000x3000 JPEG: %.0f ms", elapsed * 1000)
    assert scan.draft.chief_complaint == "chest pain, struggling to breathe for 2 days"
    if elapsed >= 1.5 and os.environ.get("CI"):
        pytest.skip(f"slow CI runner: {elapsed:.2f} s")
    assert elapsed < 1.5


# --- API -------------------------------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "scan.db")) as c:
        yield c


def test_api_scan(client: TestClient, chest_page: Image.Image) -> None:
    photo = photograph(chest_page, jpeg_quality=80)
    r = client.post("/api/intake-form/scan", files={"file": ("form.jpg", photo, "image/jpeg")})
    assert r.status_code == 200
    body = r.json()
    assert body["template_found"] is True
    assert body["draft"]["chief_complaint"] == "chest pain, struggling to breathe for 2 days"
    r = client.post(
        "/api/intake-form/scan", files={"file": ("form.jpg", photo, "image/jpeg")}, data={"lang": "hi"}
    )
    assert r.json()["draft"]["chief_complaint"] == "सीने में दर्द, साँस नहीं ले पा रहे 2 दिन से"


def test_api_scan_errors(client: TestClient, cfg: dict[str, Any]) -> None:
    r = client.post("/api/intake-form/scan", files={"file": ("x.jpg", b"nope", "image/jpeg")})
    assert r.status_code == 422
    big = b"\0" * (int(cfg["read"]["max_image_bytes"]) + 1)
    r = client.post("/api/intake-form/scan", files={"file": ("big.jpg", big, "image/jpeg")})
    assert r.status_code == 413
    no_markers = photograph(draw_form(cfg, markers=False))
    r = client.post("/api/intake-form/scan", files={"file": ("p.png", no_markers, "image/png")})
    assert r.status_code == 200
    assert r.json()["template_found"] is False
    assert r.json()["warnings"] == [NO_MARKERS]


def test_tick_labels_in_every_language(cfg: dict[str, Any], chest_page: Image.Image) -> None:
    scan = read_form(photograph(chest_page), cfg)
    keys = {f"{g}.{k}" for g, ks in scan.ticked.items() for k in ks}
    assert set(scan.tick_labels) == keys
    assert scan.tick_labels["problems.chest_pain"] == {"en": "Chest pain", "hi": "सीने में दर्द", "te": "ఛాతీ నొప్పి"}
