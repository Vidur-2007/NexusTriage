"""F8 OPD operations dashboard: /api/ops/day and /api/ops/overview.

The router is mounted on a bare app here; the scaffold registers it in ``create_app``."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nexus.api.ops import router
from nexus.config import Settings, get_settings

DAY = "2026-08-25"


@pytest.fixture
def client() -> TestClient:
    app = FastAPI()
    app.include_router(router, prefix="/api")
    return TestClient(app)


def _log(cfg: Settings) -> pd.DataFrame:
    return pd.read_csv(cfg.data_path("arrival_log"), dtype={"visit_id": str, "opd_date": str})


def test_day_on_the_fixture_labels_every_source(synthetic_env: Settings, client: TestClient) -> None:
    body = client.get(f"/api/ops/day?date={DAY}").json()
    log = _log(synthetic_env)
    assert body["arrivals"] == {"source": "pack", "value": int((log["opd_date"] == DAY).sum())}
    assert body["split"] == "holdout"
    for key in ("level_mix", "department_load", "top_flags", "language_mix", "emergencies", "abstains"):
        assert body[key]["source"] == "pipeline", key
    for key in ("arrivals_by_hour", "peak_hour", "age_bands", "arrival_modes"):
        assert body[key]["source"] == "pack", key
    assert body["fcfs_vs_nexus"]["source"] == "simulation"
    assert body["fcfs_vs_nexus"]["doctors"] == 2
    assert body["level_mix"]["total"] == body["arrivals"]["value"]
    assert client.get("/api/ops/day?date=2026-07-01").status_code == 404


def test_overview_on_the_fixture(synthetic_env: Settings, client: TestClient) -> None:
    body = client.get("/api/ops/overview").json()
    log = _log(synthetic_env)
    assert [d["date"] for d in body["days"]] == sorted(log["opd_date"].unique())
    assert sum(d["arrivals"] for d in body["days"]) == len(log)
    assert {d["session"] for d in body["days"] if d["weekday"] == "Sun"} == {"Sunday"}


def test_hourly_arrivals_match_the_pack(real_data: Path, client: TestClient) -> None:
    log = _log(get_settings())
    day = log[log["opd_date"] == DAY]
    direct = pd.to_datetime(day["arrival_ts"]).dt.hour.value_counts().sort_index()
    body = client.get(f"/api/ops/day?date={DAY}").json()
    assert [(h["hour"], h["count"]) for h in body["arrivals_by_hour"]["items"]] == list(direct.items())
    assert body["peak_hour"] == {"source": "pack", "hour": int(direct.idxmax()), "count": int(direct.max())}
    assert body["arrivals"]["value"] == len(day) == body["level_mix"]["total"]


def test_overview_covers_the_38_pack_days(real_data: Path, client: TestClient) -> None:
    body = client.get("/api/ops/overview").json()
    assert len(body["days"]) == 38
    assert sum(d["arrivals"] for d in body["days"]) == len(_log(get_settings()))
    sessions = {d["date"]: d["session"] for d in body["days"] if d["session"]}
    assert sessions["2026-08-15"] == "Independence Day"
    assert sum(1 for s in sessions.values() if s == "Sunday") == 5
    assert {c["weekday"] for c in body["heatmap"]} == {"Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"}
    assert {d["split"] for d in body["days"]} == {"train", "holdout", "test"}
