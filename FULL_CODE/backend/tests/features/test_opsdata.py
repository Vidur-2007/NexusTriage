"""Shared ops precompute (L3 "Shared precompute"): one row per visit, file cache, on-demand fallback."""

from __future__ import annotations

import os
from pathlib import Path

from nexus.config import Settings
from nexus.features.l3.opsdata import COLUMNS, compute_visits, load_visits

DAY = "2026-08-25"


def test_compute_visits_one_row_per_visit(synthetic_env: Settings) -> None:
    visits = compute_visits(synthetic_env)
    assert list(visits.columns) == COLUMNS
    assert len(visits) == visits["visit_id"].nunique() == 200
    assert set(visits["level"]) <= {"1", "2", "3", "4", "5", "ABSTAIN"}
    assert visits["abstained"].equals(visits["level"] == "ABSTAIN")
    assert visits["hour"].between(0, 23).all()


def test_load_visits_reads_the_file_and_rereads_when_it_changes(
    synthetic_env: Settings, tmp_path: Path
) -> None:
    path = tmp_path / "ops_visits.csv"
    compute_visits(synthetic_env).to_csv(path, index=False)
    day = load_visits(synthetic_env, DAY, path=path)
    assert len(day)
    assert (day["opd_date"] == DAY).all()
    assert set(day["level"]) <= {"1", "2", "3", "4", "5", "ABSTAIN"}  # levels stay strings
    full = load_visits(synthetic_env, path=path)
    full.head(5).to_csv(path, index=False)
    os.utime(path, (1, 1))  # a different mtime forces a re-read
    assert len(load_visits(synthetic_env, path=path)) == 5


def test_load_visits_computes_the_day_on_demand_without_the_file(
    synthetic_env: Settings, tmp_path: Path
) -> None:
    day = load_visits(synthetic_env, DAY, path=tmp_path / "missing.csv")
    assert len(day)
    assert (day["opd_date"] == DAY).all()
    assert load_visits(synthetic_env, DAY, path=tmp_path / "missing.csv") is day  # kept in memory
