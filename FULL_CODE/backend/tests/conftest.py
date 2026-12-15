"""Shared test fixtures (owner A).

``synthetic_data_dir``: a 200-row synthetic copy of the pack (same columns and file names, dates
spanning the train and holdout weeks, junk complaints, typo vitals) so every test runs in CI and on a
fresh clone with no data. ``synthetic_env`` points ``NEXUS_DATA_DIR``/``NEXUS_RESULTS_DIR`` at it.
``real_data``: skips the test unless the official pack is in ``FULL_CODE/data/``.
``NEXUS_DB_PATH`` points at a temp file for the whole session, so no test writes ``backend/nexus.db``.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from nexus.config import FULL_CODE_DIR, Settings, load_settings, reload_settings
from nexus.contracts import IntakeRecord

N_ROWS = 200
SEED = 42
COMPLAINTS = [
    "mujhe 3 din se bukhar hai, badan dard",
    "chest pain since morning",
    "pet mein gas hai, thanda pasina aa raha hai",
    "aankh aayi hai",
    "daant mein dard",
    "need medicine refill",
    "saanp ne kaata",
    "khansi 3 hafte se",
    "OPD",
    "",
    "?",
    "dr ko dikhana hai",
]
MODES = ["walk-in", "brought by family", "ambulance-referred"]
DEPTS = ["General Medicine", "Paediatrics", "Ophthalmology", "Dental", "ENT", "Orthopaedics"]


def _vital(rng: np.random.Generator, normal: float, spread: float, typo: float | None) -> float | None:
    roll = rng.random()
    if roll < 0.15:
        return None
    if typo is not None and roll < 0.20:
        return typo
    return round(float(rng.normal(normal, spread)), 1)


def make_synthetic_pack(rng: np.random.Generator) -> dict[str, pd.DataFrame]:
    """Intake, labels and arrival log for N_ROWS synthetic visits."""
    start = datetime(2026, 8, 3, 8, 0)
    rows, labels, log = [], [], []
    for i in range(N_ROWS):
        day = i * 27 // N_ROWS  # 3 Aug .. 29 Aug
        ts = start + timedelta(days=day, minutes=int(rng.integers(0, 360)))
        infant = i % 17 == 0
        age = 0 if infant else int(rng.integers(1, 85))
        sex = str(rng.choice(["M", "F", "Other"], p=[0.48, 0.48, 0.04]))
        mode = str(rng.choice(MODES, p=[0.8, 0.15, 0.05]))
        complaint = COMPLAINTS[i % len(COMPLAINTS)]
        junk = complaint.lower().strip() in {"", "?", "opd", "dr ko dikhana hai"}
        no_vitals = junk and i % 2 == 0
        level = 2 if mode == "ambulance-referred" or "chest" in complaint or "saanp" in complaint else 4
        vid = f"OPD-SYN{i:05d}"
        rows.append({
            "visit_id": vid, "arrival_ts": ts.isoformat(), "age_years": age,
            "age_months": int(rng.integers(0, 24)) if infant else None, "sex": sex,
            "pregnant": "N" if sex == "F" and 15 <= age <= 49 else None, "arrival_mode": mode,
            "bp_systolic": None if no_vitals else _vital(rng, 125, 15, 0.0),
            "bp_diastolic": None if no_vitals else _vital(rng, 80, 8, 0.0),
            "pulse_bpm": None if no_vitals else _vital(rng, 88, 12, 722.0),
            "temp_c": None if no_vitals else _vital(rng, 37.2, 0.7, 101.3),
            "spo2_pct": None if no_vitals else _vital(rng, 97, 1.5, 999.0),
            "chief_complaint": complaint, "known_conditions": "sugar; BP" if i % 5 == 0 else "",
            "current_medications": "metformin 500 BD" if i % 5 == 0 else "",
        })  # fmt: skip
        labels.append({
            "visit_id": vid, "triage_level": level,
            "department": "Emergency/Casualty" if level <= 2 else DEPTS[i % len(DEPTS)],
            "true_emergency": int(level <= 2), "red_flags": "RF_SNAKEBITE" if "saanp" in complaint else "",
            "assessable": 0 if no_vitals else 1,
        })  # fmt: skip
        consult = round(float(rng.uniform(1, 6)), 1)
        log.append({
            "visit_id": vid, "opd_date": ts.date().isoformat(), "token_no": i + 1, "arrival_ts": ts.isoformat(),
            "consult_minutes": consult, "fcfs_consult_start_ts": (ts + timedelta(minutes=5 + i % 40)).isoformat(),
        })  # fmt: skip
    return {"intake": pd.DataFrame(rows), "labels": pd.DataFrame(labels), "log": pd.DataFrame(log)}


def _reference_tables(settings: Settings) -> dict[str, pd.DataFrame]:
    codes = pd.DataFrame({"code": settings.rules.red_flag_codes, "definition": "synthetic"})
    depts = pd.DataFrame({"department": settings.departments.departments, "typical_complaints": "synthetic"})
    return {"red_flag_codes": codes, "departments": depts}


@pytest.fixture(scope="session", autouse=True)
def _isolated_db(tmp_path_factory: pytest.TempPathFactory) -> Iterator[None]:
    """Safety net: any app built without an explicit db_path uses a session temp database."""
    old = os.environ.get("NEXUS_DB_PATH")
    os.environ["NEXUS_DB_PATH"] = str(tmp_path_factory.mktemp("db") / "nexus.db")
    reload_settings()
    yield
    if old is None:
        os.environ.pop("NEXUS_DB_PATH", None)
    else:
        os.environ["NEXUS_DB_PATH"] = old
    reload_settings()


@pytest.fixture(scope="session")
def base_settings() -> Settings:
    """Settings from the committed YAML files (no environment overrides)."""
    return load_settings()


@pytest.fixture(scope="session")
def synthetic_data_dir(tmp_path_factory: pytest.TempPathFactory, base_settings: Settings) -> Path:
    data_dir = tmp_path_factory.mktemp("data")
    pack = make_synthetic_pack(np.random.default_rng(SEED))
    files = base_settings.paths.files
    pack["intake"].to_csv(data_dir / files["intake_train"], index=False)
    pack["labels"].to_csv(data_dir / files["train_labels"], index=False)
    pack["intake"].head(60).to_csv(data_dir / files["intake_test"], index=False)
    pack["log"].to_csv(data_dir / files["arrival_log"], index=False)
    for key, frame in _reference_tables(base_settings).items():
        frame.to_csv(data_dir / files[key], index=False)
    return data_dir


@pytest.fixture
def synthetic_env(
    synthetic_data_dir: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Settings]:
    """Settings whose data dir is the synthetic pack and whose results dir is a temp dir."""
    monkeypatch.setenv("NEXUS_DATA_DIR", str(synthetic_data_dir))
    monkeypatch.setenv("NEXUS_RESULTS_DIR", str(tmp_path / "results"))
    (tmp_path / "results").mkdir()
    yield reload_settings()
    monkeypatch.undo()
    reload_settings()


@pytest.fixture
def real_data() -> Path:
    """The official pack directory; skips when the pack is not in FULL_CODE/data/."""
    data_dir = FULL_CODE_DIR / "data"
    if not (data_dir / "intake_train.csv").exists():
        pytest.skip("official data pack not present in FULL_CODE/data/")
    return data_dir


def make_record(**overrides: object) -> IntakeRecord:
    """A healthy adult walk-in; override any field."""
    base: dict[str, object] = {
        "visit_id": "OPD-TEST0001", "arrival_ts": "2026-08-25T09:30:00", "age_years": 40, "sex": "M",
        "arrival_mode": "walk-in", "bp_systolic": 120, "bp_diastolic": 80, "pulse_bpm": 80, "temp_c": 37.0,
        "spo2_pct": 98, "chief_complaint": "knee pain for 2 months",
    }  # fmt: skip
    base.update(overrides)
    return IntakeRecord.model_validate(base)
