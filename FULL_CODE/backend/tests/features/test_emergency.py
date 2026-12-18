"""F3 emergency board, case timeline and minutes saved vs FCFS (docs/specs/features/01-LAPTOP-1-SPEC.md F3)."""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from nexus import sim
from nexus.api import alerts as alerts_api
from nexus.api import create_app
from nexus.api import sim as sim_api
from nexus.api.schemas import SimulationResponse
from nexus.config import Settings, get_settings, reload_settings
from nexus.features.l1.emergency import NoComparisonError, fcfs_comparison
from nexus.pipeline import triage
from tests.conftest import make_record
from tests.features.test_alerts import FakeClock

DAY = dt.date(2026, 8, 25)
T0 = dt.datetime(2026, 8, 25, 10, 0)
L1_VITALS = {"bp_systolic": 66, "bp_diastolic": 40, "spo2_pct": 87}

# A five-patient morning, worked out by hand. Two doctors start at 08:00.
#   FCFS: V1, V2 08:00-08:10; V3, V4 08:10 (V3 to 08:15, V4 to 08:15); V5 08:15.
#   Nexus: at 08:10 the waiting room holds V3, V4 (Level 5) and V5 (Level 2): V5 and V3 go first,
#          V4 waits for 08:15. So V5 is seen 5.0 min earlier than FCFS and V4 5.0 min later.
MORNING = [
    # visit_id,  token, arrival,               consult, fcfs start (the pack's FCFS model), level
    ("OPD-V1", 1, "2026-08-25T08:00:00", 10.0, "2026-08-25T08:00:00", "5"),
    ("OPD-V2", 2, "2026-08-25T08:00:00", 10.0, "2026-08-25T08:00:00", "5"),
    ("OPD-V3", 3, "2026-08-25T08:01:00", 5.0, "2026-08-25T08:10:00", "5"),
    ("OPD-V4", 4, "2026-08-25T08:01:30", 5.0, "2026-08-25T08:10:00", "5"),
    ("OPD-V5", 5, "2026-08-25T08:02:00", 5.0, "2026-08-25T08:15:00", "2"),
]


@pytest.fixture
def morning(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    files = get_settings().paths.files
    log = pd.DataFrame(
        [(v, DAY.isoformat(), tok, arr, c, f) for v, tok, arr, c, f, _ in MORNING],
        columns=[
            "visit_id",
            "opd_date",
            "token_no",
            "arrival_ts",
            "consult_minutes",
            "fcfs_consult_start_ts",
        ],
    )
    log.to_csv(tmp_path / files["arrival_log"], index=False)
    monkeypatch.setenv("NEXUS_DATA_DIR", str(tmp_path))
    yield reload_settings()
    monkeypatch.undo()
    reload_settings()


def _simulation(cfg: Settings) -> Any:
    levels = {v: lvl for v, *_, lvl in MORNING}

    def run(day: dt.date) -> SimulationResponse:
        log = pd.read_csv(cfg.data_path("arrival_log"), dtype={"visit_id": str, "opd_date": str})
        out = {
            p: sim.simulate(log, levels, cfg.model_copy(update={"sim": {**cfg.sim, "policy": p}}))
            for p in ("fcfs", "nexus")
        }
        return SimulationResponse(date=day.isoformat(), fcfs=out["fcfs"], nexus=out["nexus"])

    return run


def test_minutes_saved_by_hand(morning: Settings) -> None:
    v5 = fcfs_comparison("OPD-V5", morning, _simulation(morning))
    assert v5.fcfs_start == dt.datetime(2026, 8, 25, 8, 15)  # read from the arrival log, not simulated
    assert v5.nexus_start_simulated == dt.datetime(2026, 8, 25, 8, 10)
    assert (v5.fcfs_wait_min, v5.nexus_wait_min_simulated, v5.minutes_saved) == (13.0, 8.0, 5.0)
    assert v5.nexus_level_simulated == "2"
    assert v5.doctors == 2
    assert "minutes_saved" in v5.simulated
    assert "nexus_start_simulated" in v5.simulated
    v4 = fcfs_comparison("OPD-V4", morning, _simulation(morning))
    assert v4.minutes_saved == -5.0  # a Level 5 patient pays for it, and the number says so


def test_no_comparison_for_a_live_visit(morning: Settings) -> None:
    with pytest.raises(NoComparisonError, match="live visit: not in the data pack"):
        fcfs_comparison("OPD-LIVE0001", morning, _simulation(morning))
    with pytest.raises(NoComparisonError, match="not at its pack arrival"):  # pack id typed in on another day
        fcfs_comparison("OPD-V5", morning, _simulation(morning), dt.datetime(2026, 12, 18, 9, 0))


def test_pack_visit_against_hand_computed_value(real_data: Path) -> None:
    """OPD-LECPT6RK (25 Aug, Level 2). arrival_log.csv: arrived 10:23:01, fcfs_consult_start_ts 11:00:09.
    The Nexus simulation of 25 Aug (holdout models) starts it at start_min 143.15 = 08:00 + 2 h 23 min 9 s
    = 10:23:09. Minutes saved = 11:00:09 - 10:23:09 = 37.0. The simulation's levels come from our models,
    so this runs only with the 0.9387 holdout bundle installed."""
    probe = triage(make_record())
    if probe.versions.get("models") != "20261217T145603719272Z-holdout":
        pytest.skip("needs the holdout model bundle (models/20261217T145603719272Z-holdout)")
    out = fcfs_comparison("OPD-LECPT6RK", get_settings(), sim_api.simulation)
    assert out.arrival_ts == dt.datetime(2026, 8, 25, 10, 23, 1)
    assert out.fcfs_start == dt.datetime(2026, 8, 25, 11, 0, 9)
    assert out.nexus_start_simulated == dt.datetime(2026, 8, 25, 10, 23, 9)
    assert out.minutes_saved == 37.0


# --- API: board and timeline -----------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "emergency.db")) as c:
        c.app.state.clock = FakeClock(T0)  # type: ignore[attr-defined]
        yield c


def _clock(client: TestClient) -> FakeClock:
    clock: FakeClock = client.app.state.clock  # type: ignore[attr-defined]
    return clock


def _triage(client: TestClient, visit_id: str, arrival: dt.datetime, **fields: Any) -> None:
    rec = make_record(visit_id=visit_id, arrival_ts=arrival.isoformat(), **fields)
    assert client.post("/api/triage", json=rec.model_dump(mode="json")).status_code == 200


def _act(client: TestClient, visit_id: str, action: str, **body: Any) -> None:
    resp = client.post(f"/api/queue/{visit_id}/action", json={"action": action, **body})
    assert resp.status_code == 200, resp.text


def test_timeline_in_order_with_alert_and_staff_steps(client: TestClient) -> None:
    clock = _clock(client)
    _triage(client, "OPD-EM0001", T0, **L1_VITALS)
    clock.t = T0 + dt.timedelta(seconds=40)
    alerts_api._tick(client.app)  # type: ignore[arg-type]  # critical alert overdue at 30 s: escalated
    alert = client.get("/api/alerts", params={"visit_id": "OPD-EM0001"}).json()["alerts"][0]
    clock.t = T0 + dt.timedelta(seconds=55)
    client.post(f"/api/alerts/{alert['id']}/ack", json={"role": "nurse"})
    clock.t = T0 + dt.timedelta(minutes=3)
    _act(client, "OPD-EM0001", "call", role="doctor")
    clock.t = T0 + dt.timedelta(minutes=9)
    _act(client, "OPD-EM0001", "seen", role="doctor")
    tl = client.get("/api/emergency/OPD-EM0001/timeline").json()
    kinds = [e["kind"] for e in tl["events"]]
    assert kinds == ["arrived", "triaged", "alert_raised", "alert_escalated", "alert_acked", "called", "seen"]
    assert [e["minutes_from_arrival"] for e in tl["events"]] == [0.0, 0.0, 0.0, 0.5, 0.9, 3.0, 9.0]
    assert tl["events"][4]["label"] == "Alert acknowledged by nurse after 55 s"
    assert not any(e["simulated"] for e in tl["events"])
    assert tl["comparison"] is None
    assert tl["comparison_note"]  # the reason (live visit, or no pack installed)
    board = client.get("/api/emergency/cases", params={"date": "2026-08-25"}).json()
    (case,) = board["cases"]
    assert (case["visit_id"], case["level"], case["status"], case["waited_min"]) == (
        "OPD-EM0001",
        "1",
        "seen",
        9.0,
    )
    assert case["alert_status"] in ("acked", "closed")


def test_board_lists_only_emergencies_of_the_day(client: TestClient) -> None:
    _triage(client, "OPD-EM0002", T0, **L1_VITALS)
    _triage(client, "OPD-EM0003", T0)  # routine knee pain
    _triage(client, "OPD-EM0004", T0 - dt.timedelta(days=1), **L1_VITALS)  # yesterday
    _triage(client, "OPD-EM0005", T0, chief_complaint="OPD", bp_systolic=None, bp_diastolic=None,
            pulse_bpm=None, temp_c=None, spo2_pct=None)  # fmt: skip  # ABSTAIN: nurse now
    _clock(client).t = T0 + dt.timedelta(minutes=20)
    board = client.get("/api/emergency/cases").json()  # default: the queue clock's day
    assert board["date"] == "2026-08-25"
    assert [c["visit_id"] for c in board["cases"]] == ["OPD-EM0002", "OPD-EM0005"]
    assert board["cases"][0]["waited_min"] == 20.0
    assert board["cases"][0]["alert_status"] == "open"


def test_replaying_a_visit_again_shows_only_the_new_journey(client: TestClient) -> None:
    clock = _clock(client)
    _triage(client, "OPD-EM0006", T0, **L1_VITALS)
    clock.t = T0 + dt.timedelta(minutes=5)
    _act(client, "OPD-EM0006", "seen", role="doctor")
    clock.t = T0  # the same day replayed again: time goes back
    _triage(client, "OPD-EM0006", T0, **L1_VITALS)
    kinds = [e["kind"] for e in client.get("/api/emergency/OPD-EM0006/timeline").json()["events"]]
    assert kinds == ["arrived", "triaged", "alert_raised"]
    assert client.get("/api/emergency/OPD-NEVER/timeline").status_code == 404


def test_live_patient_typed_in_during_a_replay_keeps_one_time_base(client: TestClient) -> None:
    """The replay clock says 25 Aug; a live patient arrives today (wall time): their journey uses wall time."""
    _triage(client, "OPD-EM0007", dt.datetime.now().replace(microsecond=0) - dt.timedelta(minutes=1))
    events = client.get("/api/emergency/OPD-EM0007/timeline").json()["events"]
    assert [e["kind"] for e in events] == ["arrived", "triaged"]
    assert 0.9 <= events[1]["minutes_from_arrival"] < 2
