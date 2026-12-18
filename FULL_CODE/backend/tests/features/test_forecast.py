"""F36: weekday profiles, holdout MAPE, remaining capacity maths, staffing recommendation."""

from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import get_settings
from nexus.features.l3 import forecast as fc


def test_capacity_on_a_fixed_queue(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = get_settings()
    flat = {"Mon": dict.fromkeys(range(8, 14), 60.0)}
    monkeypatch.setattr(fc, "profiles", lambda _cfg: flat)
    monkeypatch.setattr(fc, "mean_consult", lambda _cfg: 1.0)
    monkeypatch.setattr(fc, "profile_key", lambda _cfg, _d: ("Mon", None))
    cfg = cfg.model_copy(update={"sim": {**cfg.sim, "doctors": 2}})
    # 100 minutes queued at 13:00; 1 arrival a minute (1 min each) and 2 doctor-minutes a minute: the
    # backlog falls by 1 a minute to 40 at 14:00, then 2 doctors clear it in 20 minutes.
    c = fc.capacity(cfg, dt.datetime(2026, 8, 24, 13, 0), waiting=100, casualty_occupied=3)
    assert (c.clears_at, c.minutes_after_close) == ("14:20", 20.0)
    assert c.expected_arrivals == 60.0
    assert c.queued_work_min == 100.0
    assert c.doctor_min_left == 120.0
    assert c.casualty_occupied == 3
    assert c.casualty_simulated is True
    keeping_up = fc.capacity(cfg, dt.datetime(2026, 8, 24, 13, 0), waiting=0, casualty_occupied=0)
    assert (keeping_up.clears_at, keeping_up.minutes_after_close) == ("14:00", 0.0)
    late = fc.capacity(cfg, dt.datetime(2026, 8, 24, 15, 0), waiting=10, casualty_occupied=0)
    assert (late.clears_at, late.expected_arrivals, late.closed) == ("15:05", 0.0, True)
    empty = fc.capacity(cfg, dt.datetime(2026, 8, 24, 22, 6), waiting=0, casualty_occupied=0)
    assert (empty.clears_at, empty.minutes_after_close, empty.closed) == ("22:06", 0.0, True)


def test_sundays_and_holidays_share_the_reduced_profile(real_data: Path) -> None:
    cfg = get_settings()
    assert fc.profile_key(cfg, "2026-08-23") == ("Sun", "Sunday")
    assert fc.profile_key(cfg, "2026-08-15") == ("Sun", "Independence Day")
    assert fc.profile_key(cfg, "2026-08-24") == ("Mon", None)


def test_holdout_monday_within_the_reported_mape(
    real_data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fc, "REPORT_PATH", tmp_path / "forecast.json")
    cfg = get_settings()
    ev = fc.evaluation(cfg)
    assert (tmp_path / "forecast.json").is_file()
    assert fc.evaluation(cfg) == ev  # read back from the file
    assert len(ev.days) == 7
    monday = fc.forecast_day(cfg, "2026-08-24")
    assert monday.actual_total is not None
    assert abs(monday.total - monday.actual_total) / monday.actual_total <= ev.profile_mape
    assert ev.profile_mape < 0.15
    assert {h.hour for h in ev.hours} == set(range(8, 14))
    # train days only: the holdout Monday is not in its own profile
    train_mondays = ["2026-08-03", "2026-08-10", "2026-08-17"]
    counts = fc.arrivals(cfg).groupby("opd_date").size()
    assert monday.total == pytest.approx(sum(counts[d] for d in train_mondays) / 3, abs=0.1)
    assert 0 < monday.emergency_share < 0.2
    assert sum(monday.age_groups.values()) == pytest.approx(monday.total, rel=0.01)


def test_api(real_data: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fc, "REPORT_PATH", tmp_path / "forecast.json")
    with TestClient(create_app(db_path=tmp_path / "f.db")) as c:
        assert c.get("/api/forecast", params={"date": "2026-12-21"}).json()["profile"] == "Mon"
        assert c.get("/api/forecast/evaluation").json()["last_week_mape"] is not None
        cap = c.get("/api/forecast/capacity").json()
        assert cap["waiting"] == 0
        assert cap["casualty_beds"] == 6
        rec = c.get("/api/forecast/staffing", params={"weekday": "Mon"}).json()
        assert len(rec) == 1
        assert rec[0]["simulated"] is True
        assert rec[0]["line"].startswith("Mondays:")
        best = rec[0]["best"]
        assert best is None or best["meets"] is True
        assert c.get("/api/forecast/staffing", params={"weekday": "Sun"}).status_code == 422
