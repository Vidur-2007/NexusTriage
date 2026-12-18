"""Regression pin for ``nexus.sim`` (L3 spec: "GET /api/simulation with default parameters must return
exactly what it returns today"). Every later change to ``nexus/sim`` must keep these results identical.

Pinned in ``sim_pins.json``: each case's headline numbers plus a SHA-256 of the whole ``SimResult``
(timeline included), for FCFS and Nexus.

- Model-independent cases use the pack's TRUE levels: the synthetic fixture always runs; the real pack's
  2026-08-25 runs when ``FULL_CODE/data/`` is present.
- API cases (``GET /api/simulation``, levels from our pipeline) depend on the model bundle, so they are
  pinned per ``versions.models``; with other models the case is skipped until someone pins it.

Re-pin (only when a change is meant to move the numbers): ``NEXUS_UPDATE_SIM_PINS=1 pytest tests/features``.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from nexus import sim
from nexus.api import create_app
from nexus.config import Settings, get_settings
from nexus.contracts import SimResult
from nexus.pipeline import triage

PINS = Path(__file__).with_name("sim_pins.json")
UPDATE = os.environ.get("NEXUS_UPDATE_SIM_PINS") == "1"
DAY = "2026-08-25"
HEADLINE = ("n_patients", "emergency_wait_median_min", "emergency_wait_p90_min", "all_wait_p90_min")


def _digest(result: SimResult | dict[str, Any]) -> dict[str, Any]:
    data = result.model_dump(mode="json") if isinstance(result, SimResult) else result
    blob = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return {**{k: data[k] for k in HEADLINE}, "sha256": hashlib.sha256(blob).hexdigest()}


def _check(case: str, results: dict[str, SimResult | dict[str, Any]]) -> None:
    got = {policy: _digest(r) for policy, r in results.items()}
    pins: dict[str, Any] = json.loads(PINS.read_text()) if PINS.exists() else {}
    if UPDATE:
        pins[case] = got
        PINS.write_text(json.dumps(pins, indent=2, sort_keys=True) + "\n")
        return
    if case not in pins:
        pytest.skip(f"no pin for {case}; set NEXUS_UPDATE_SIM_PINS=1 to add it")
    assert got == pins[case], f"{case}: the simulator's default output changed"


def _true_levels(data_dir: Path, cfg: Settings) -> dict[str, str]:
    labels = pd.read_csv(data_dir / cfg.paths.files["train_labels"], dtype={"visit_id": str})
    return dict(zip(labels["visit_id"], labels["triage_level"].astype(str), strict=True))


def _both(log: pd.DataFrame, levels: dict[str, str], cfg: Settings) -> dict[str, SimResult | dict[str, Any]]:
    return {
        p: sim.simulate(log, levels, cfg.model_copy(update={"sim": {**cfg.sim, "policy": p}}))
        for p in ("fcfs", "nexus")
    }


def _models() -> str:
    from tests.conftest import make_record

    return triage(make_record(), explain=False).versions["models"]


def _api_default(tmp_path: Path) -> dict[str, SimResult | dict[str, Any]]:
    with TestClient(create_app(db_path=tmp_path / "pin.db")) as client:
        r = client.get("/api/simulation")  # default parameters only
        assert r.status_code == 200, r.text
        body: dict[str, Any] = r.json()
    assert body["date"] == DAY
    return {"fcfs": body["fcfs"], "nexus": body["nexus"]}


def test_fixture_true_levels_pinned(synthetic_env: Settings, synthetic_data_dir: Path) -> None:
    log = pd.read_csv(
        synthetic_data_dir / synthetic_env.paths.files["arrival_log"],
        dtype={"visit_id": str, "opd_date": str},
    )
    levels = _true_levels(synthetic_data_dir, synthetic_env)
    _check("fixture/true_levels/all_days", _both(log, levels, synthetic_env))
    _check(
        f"fixture/true_levels/{DAY}",
        _both(log[log["opd_date"] == DAY].reset_index(drop=True), levels, synthetic_env),
    )
    _check("fixture/true_levels/busy_day", _both(busy_day(log), levels, synthetic_env))


def busy_day(log: pd.DataFrame) -> pd.DataFrame:
    """All fixture visits on one date (times of day kept), so patients really queue for 2 doctors."""
    out = log.copy()
    times = pd.to_datetime(out["arrival_ts"]).dt.strftime("%H:%M:%S")
    out["opd_date"] = DAY
    out["arrival_ts"] = DAY + "T" + times
    return out


def test_fixture_api_default_pinned(synthetic_env: Settings, tmp_path: Path) -> None:
    _check(f"fixture/api_default@{_models()}", _api_default(tmp_path))


def test_pack_true_levels_pinned(real_data: Path) -> None:
    cfg = get_settings()
    log = pd.read_csv(real_data / cfg.paths.files["arrival_log"], dtype={"visit_id": str, "opd_date": str})
    log = log[log["opd_date"] == DAY].reset_index(drop=True)
    _check(f"pack/true_levels/{DAY}", _both(log, _true_levels(real_data, cfg), cfg))


def test_pack_api_default_pinned(real_data: Path, tmp_path: Path) -> None:
    _check(f"pack/api_default@{_models()}", _api_default(tmp_path))
