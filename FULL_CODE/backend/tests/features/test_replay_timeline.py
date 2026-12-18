"""F23 side-by-side replay: ``include_end`` on /api/simulation and a timeline that fits the busiest day."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from nexus import sim
from nexus.api import create_app
from nexus.config import Settings, get_settings
from tests.features.test_sim_regression import DAY, _true_levels, busy_day


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(db_path=tmp_path / "replay.db"))


def test_include_end_adds_end_min_and_changes_nothing_else(
    synthetic_env: Settings, client: TestClient
) -> None:
    plain = client.get(f"/api/simulation?date={DAY}").json()
    full = client.get(f"/api/simulation?date={DAY}&include_end=true").json()
    for policy in ("fcfs", "nexus"):
        rows, ends = plain[policy]["timeline_sample"], full[policy]["timeline_sample"]
        assert rows
        assert all("end_min" not in r for r in rows)
        assert [{k: v for k, v in r.items() if k != "end_min"} for r in ends] == rows
        for r in ends:
            assert r["end_min"] == pytest.approx(r["start_min"] + r["consult_min"], abs=0.02)
        summary = {k: v for k, v in full[policy].items() if k != "timeline_sample"}
        assert summary == {k: v for k, v in plain[policy].items() if k != "timeline_sample"}


def test_timeline_holds_a_busy_day(synthetic_env: Settings, synthetic_data_dir: Path) -> None:
    """All 200 fixture visits on one day are under max_rows (1500) and keep arrival order."""
    log = busy_day(
        pd.read_csv(
            synthetic_data_dir / synthetic_env.paths.files["arrival_log"],
            dtype={"visit_id": str, "opd_date": str},
        )
    )
    result = sim.simulate(log, _true_levels(synthetic_data_dir, synthetic_env), synthetic_env)
    assert len(result.timeline_sample) == len(log)
    arrivals = [r["arrival_min"] for r in result.timeline_sample]
    assert arrivals == sorted(arrivals)


def test_busiest_pack_day_fits(real_data: Path) -> None:
    cfg = get_settings()
    assert int(cfg.sim["timeline"]["max_rows"]) >= 1165  # 10 Aug, the busiest day in arrival_log
