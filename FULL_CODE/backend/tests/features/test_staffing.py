"""F7 staffing what-if: ``doctors`` on /api/simulation, utilisation, /api/simulation/staffing."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from nexus import sim
from nexus.api import create_app
from nexus.config import Settings, get_settings
from nexus.sim.queue_model import QueueConfig, run_queue, utilisation
from nexus.sim.staffing import staffing_table
from tests.features.test_sim_regression import DAY, _true_levels, busy_day


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    return TestClient(create_app(db_path=tmp_path / "staffing.db"))


def _busy(env: Settings, data_dir: Path) -> tuple[pd.DataFrame, dict[str, str]]:
    log = pd.read_csv(data_dir / env.paths.files["arrival_log"], dtype={"visit_id": str, "opd_date": str})
    return busy_day(log), _true_levels(data_dir, env)


def test_default_is_two_doctors_and_unchanged(synthetic_env: Settings, client: TestClient) -> None:
    default = client.get("/api/simulation").json()
    assert client.get(f"/api/simulation?date={DAY}&doctors=2").json() == default
    assert client.get("/api/simulation?doctors=0").status_code == 422
    assert client.get("/api/simulation?doctors=6").status_code == 422


def test_doctors_reach_the_simulator(synthetic_env: Settings, synthetic_data_dir: Path) -> None:
    log, levels = _busy(synthetic_env, synthetic_data_dir)
    one = sim.simulate(
        log, levels, synthetic_env.model_copy(update={"sim": {**synthetic_env.sim, "doctors": 1}})
    )
    two = sim.simulate(log, levels, synthetic_env)
    assert one.all_wait_p90_min > two.all_wait_p90_min


def test_three_doctors_never_worse_than_two_on_all_p90(
    synthetic_env: Settings, synthetic_data_dir: Path
) -> None:
    log, levels = _busy(synthetic_env, synthetic_data_dir)
    rows = {r["doctors"]: r for r in staffing_table(log, levels, synthetic_env)["rows"]}
    assert rows[3]["all_p90"] <= rows[2]["all_p90"]
    assert [r["doctors"] for r in rows.values()] == [1, 2, 3, 4, 5]
    assert [r["simulated"] for r in rows.values()] == [True, False, True, True, True]
    assert all(0 < r["utilisation"] <= 1 for r in rows.values())
    assert rows[1]["utilisation"] >= rows[5]["utilisation"]


def test_utilisation_by_hand() -> None:
    log = pd.DataFrame({
        "visit_id": ["a", "b"], "opd_date": ["2026-08-25"] * 2, "token_no": [1, 2],
        "arrival_ts": ["2026-08-25T08:00:00"] * 2, "consult_minutes": [10.0, 10.0],
    })  # fmt: skip
    for doctors, expected in ((2, 1.0), (4, 0.5), (1, 1.0)):
        served = run_queue(log, {}, QueueConfig(doctors=doctors), "fcfs")
        assert utilisation(served, doctors) == expected
    served = run_queue(log, {}, QueueConfig(doctors=2), "fcfs")
    assert list(served.columns[: len(log.columns)]) == list(log.columns)  # existing fields first, unchanged
    assert {"start_ts", "wait_min", "end_ts"} <= set(served.columns)


def test_staffing_endpoint(synthetic_env: Settings, client: TestClient) -> None:
    body = client.get(f"/api/simulation/staffing?date={DAY}").json()
    assert body["date"] == DAY
    assert body["brief_doctors"] == 2
    assert [r["doctors"] for r in body["rows"]] == [1, 2, 3, 4, 5]
    assert body["reference"] == {**body["reference"], "doctors": 2, "policy": "fcfs", "simulated": False}
    assert client.get("/api/simulation/staffing?date=2026-07-01").status_code == 404


def test_staffing_matches_the_default_simulation_on_the_pack(real_data: Path, client: TestClient) -> None:
    default = client.get("/api/simulation").json()
    body = client.get(f"/api/simulation/staffing?date={DAY}").json()
    two = next(r for r in body["rows"] if r["doctors"] == 2)
    assert two["emergency_median"] == default["nexus"]["emergency_wait_median_min"]
    assert two["all_p90"] == default["nexus"]["all_wait_p90_min"]
    assert body["reference"]["emergency_p90"] == default["fcfs"]["emergency_wait_p90_min"]
    rows = {r["doctors"]: r for r in body["rows"]}
    assert rows[3]["all_p90"] <= rows[2]["all_p90"]
    assert get_settings().sim["doctors"] == 2


def test_level5_median_is_null_without_level5_patients(
    synthetic_env: Settings, synthetic_data_dir: Path
) -> None:
    log, levels = _busy(synthetic_env, synthetic_data_dir)
    no_five = {k: ("4" if v == "5" else v) for k, v in levels.items()}
    assert all(r["level5_median"] is None for r in staffing_table(log, no_five, synthetic_env)["rows"])
