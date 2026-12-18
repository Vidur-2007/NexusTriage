"""F20 trends: spike detection on synthetic series, and the endpoint on the synthetic pack."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import Settings
from nexus.features.l3.trends import detect_spikes

RULE = {"baseline_days": 7, "sd": 2.0, "min_count": 5, "min_sd": 0.25}
DATES = [f"2026-08-{d:02d}" for d in range(3, 15)]


def _flat(n: int = 12, count: int = 10, arrivals: int = 500) -> tuple[list[int], list[int]]:
    return [count] * n, [arrivals] * n


def test_a_jump_after_a_quiet_week_is_a_spike() -> None:
    counts, arrivals = _flat()
    counts[9] = 30  # 6 per 100 vs a 2 per 100 baseline
    points = detect_spikes(DATES, counts, arrivals, RULE)
    assert [p.date for p in points if p.spike] == [DATES[9]]
    assert points[9].threshold == pytest.approx(2.0 + 2 * 0.25)  # flat baseline: stdev floored at min_sd
    assert all(p.threshold is None for p in points[:7])  # no judgement before a full baseline


def test_a_busy_monday_is_not_an_outbreak() -> None:
    counts, arrivals = _flat()
    counts[9], arrivals[9] = 24, 1200  # more visits, same rate per 100 arrivals
    assert not any(p.spike for p in detect_spikes(DATES, counts, arrivals, RULE))


def test_small_counts_never_alarm() -> None:
    counts, arrivals = _flat(count=0)
    counts[9] = 4  # rate jumps from 0 to 0.8 but below min_count
    assert not any(p.spike for p in detect_spikes(DATES, counts, arrivals, RULE))


def test_reduced_sessions_are_shown_not_judged_nor_used_as_baseline() -> None:
    counts, arrivals = _flat()
    reduced = [False] * 12
    reduced[8] = True
    counts[8], arrivals[8] = 20, 250  # a Sunday: 8 per 100
    points = detect_spikes(DATES, counts, arrivals, RULE, reduced)
    assert points[8].reduced_session
    assert not points[8].spike
    assert points[9].baseline == pytest.approx(2.0)  # the Sunday is not in the baseline


def test_an_outbreak_does_not_raise_its_own_bar() -> None:
    counts, arrivals = _flat()
    for i, extra in zip(range(8, 12), (10, 15, 20, 25), strict=True):
        counts[i] += extra
    points = detect_spikes(DATES, counts, arrivals, RULE)
    assert [p.spike for p in points[8:]] == [True, True, True, True]
    assert {p.baseline for p in points[8:]} == {2.0}


@pytest.fixture
def client(synthetic_env: Settings, tmp_path: Path) -> TestClient:
    return TestClient(create_app(db_path=tmp_path / "trends.db"))


def test_endpoint_rates_and_simulated_outbreak(client: TestClient) -> None:
    body = client.get("/api/trends").json()
    assert body["simulated"] is False
    keys = [s["key"] for s in body["series"]]
    assert {
        "fever",
        "dengue_warning",
        "diarrhoea_vomiting",
        "snakebite",
        "scorpion",
        "dog_bite",
        "heat",
    } <= set(keys)
    for s in body["series"]:
        for p in s["points"]:
            assert p["synthetic"] == 0
            assert p["rate"] == pytest.approx(100 * p["count"] / p["arrivals"], abs=0.001)
    sim = client.get("/api/trends?simulate_outbreak=true").json()
    assert sim["simulated"] is True
    assert sim["simulated_series"] == "dengue_warning"
    dengue = next(s for s in sim["series"] if s["key"] == "dengue_warning")
    assert sum(p["synthetic"] for p in dengue["points"]) > 0
    assert client.get("/api/trends?from=2030-01-01").status_code == 404
