"""Queue replay (owner A): a day of arrival_log.csv streamed through triage into the live queue."""

from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app, replay
from nexus.config import Settings, reload_settings
from nexus.contracts import IntakeRecord
from tests.conftest import make_record

DAY = "2026-08-25"


def _wait_for(client: TestClient, status: str, timeout: float = 10.0) -> dict[str, Any]:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        body: dict[str, Any] = client.get("/api/queue/replay").json()
        if body["status"] == status:
            return body
        time.sleep(0.02)
    raise AssertionError(f"replay never reached {status}: {body}")


def _fake_day(minutes: list[float]) -> replay.ReplaySource:
    """A replay source with arrivals at the given minutes after 08:00 on DAY."""

    def source(date: str, cfg: Settings) -> Iterator[tuple[float, IntakeRecord]]:
        start = datetime.fromisoformat(date).replace(hour=8)
        for i, m in enumerate(minutes):
            extra = {"bp_systolic": 66, "bp_diastolic": 40, "spo2_pct": 87} if i == 1 else {}
            yield m, make_record(visit_id=f"OPD-RPL{i:05d}", arrival_ts=start + timedelta(minutes=m), **extra)

    return source


@pytest.fixture
def client(synthetic_env: Settings, tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "replay.db")) as c:
        yield c


def test_read_day_on_synthetic_pack(synthetic_env: Settings) -> None:
    items = list(replay.read_day(DAY, synthetic_env))
    assert items, "synthetic pack has arrivals on 25 Aug"
    minutes = [m for m, _ in items]
    assert minutes == sorted(minutes)
    for m, rec in items:
        assert rec.arrival_ts.date().isoformat() == DAY
        assert m == pytest.approx((rec.arrival_ts - datetime(2026, 8, 25, 8)).total_seconds() / 60)


def test_replay_source_falls_back_until_part_c_ships() -> None:
    source = replay.replay_source()
    assert callable(source)


def test_replay_fills_queue_in_priority_order(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(replay, "replay_source", lambda: _fake_day([0, 0.5, 1.0]))
    resp = client.post("/api/queue/replay", json={"date": DAY, "speed": 3600})
    assert resp.status_code == 202
    assert (resp.json()["status"], resp.json()["n_total"]) == ("running", 3)
    assert resp.json()["queue_time"].startswith(f"{DAY}T08:0")  # clock anchored at 08:00 on start
    done = _wait_for(client, "done")
    assert done["n_done"] == 3
    assert done["queue_time"].startswith(DAY)  # the queue clock follows the replayed day
    queue = client.get("/api/queue").json()
    assert queue[0]["visit_id"] == "OPD-RPL00001"  # the Level-1 arrival jumps the line
    assert [i["visit_id"] for i in queue[1:]] == ["OPD-RPL00000", "OPD-RPL00002"]  # FIFO within a level
    audit = client.get("/api/audit").json()
    assert audit["chain_valid"] is True
    assert [e["action"] for e in audit["entries"]][-1] == "queue_clear"
    assert {e["actor_role"] for e in audit["entries"][:3]} == {"replay"}


def test_replay_clears_queue_and_streams(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    client.post("/api/triage", json={**make_record(visit_id="OPD-OLD00001").model_dump(mode="json")})
    monkeypatch.setattr(replay, "replay_source", lambda: _fake_day([0, 0.1]))
    with client.websocket_connect("/api/queue/stream") as ws:
        assert ws.receive_json()["item"]["visit_id"] == "OPD-OLD00001"  # snapshot
        client.post("/api/queue/replay", json={"date": DAY, "speed": 3600})
        removed = ws.receive_json()
        assert (removed["type"], removed["item"]["visit_id"]) == ("remove", "OPD-OLD00001")
        got = {ws.receive_json()["item"]["visit_id"] for _ in range(2)}
        assert got == {"OPD-RPL00000", "OPD-RPL00001"}
    _wait_for(client, "done")
    assert {i["visit_id"] for i in client.get("/api/queue").json()} == {"OPD-RPL00000", "OPD-RPL00001"}


def test_replay_without_clear_keeps_items(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    client.post("/api/triage", json={**make_record(visit_id="OPD-OLD00002").model_dump(mode="json")})
    monkeypatch.setattr(replay, "replay_source", lambda: _fake_day([0, 0.1, 0.2]))
    client.post("/api/queue/replay", json={"date": DAY, "speed": 3600, "clear": False, "limit": 1})
    assert _wait_for(client, "done")["n_total"] == 1
    assert {i["visit_id"] for i in client.get("/api/queue").json()} == {"OPD-OLD00002", "OPD-RPL00000"}


def test_new_replay_cancels_running_one_and_stop(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(replay, "replay_source", lambda: _fake_day([0, 600]))  # 10 h gap at 1x
    client.post("/api/queue/replay", json={"date": DAY, "speed": 1})
    end = time.monotonic() + 10
    while client.get("/api/queue/replay").json()["n_done"] < 1 and time.monotonic() < end:
        time.sleep(0.02)
    running = client.get("/api/queue/replay").json()
    assert (running["status"], running["n_done"]) == ("running", 1)
    stopped = client.delete("/api/queue/replay").json()
    assert stopped["status"] == "cancelled"
    assert stopped["queue_time"].startswith(DAY)  # frozen on the replayed day, not today's wall clock
    time.sleep(0.05)
    assert client.get("/api/queue/replay").json()["queue_time"] == stopped["queue_time"]
    (item,) = client.get("/api/queue").json()
    assert item["waited_min"] < 1  # not months: 25 Aug measured against today


def _waits(client: TestClient) -> list[float]:
    return [i["waited_min"] for i in client.get("/api/queue").json()]


def test_clock_freezes_when_replay_finishes(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A finished replay's waits stop growing (the clock no longer runs at 3600x)."""
    monkeypatch.setattr(replay, "replay_source", lambda: _fake_day([0, 30]))
    client.post("/api/queue/replay", json={"date": DAY, "speed": 3600})
    done = _wait_for(client, "done")
    assert done["queue_time"].startswith(f"{DAY}T08:3")  # frozen at the last arrival
    first = _waits(client)
    time.sleep(0.3)  # about 18 replayed minutes at 3600x
    assert _waits(client) == first
    assert max(first) < 40


def test_restart_keeps_a_replayed_queue_on_its_day(
    synthetic_env: Settings, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The queue is saved in the database but the clock is not; a restart must not measure 25 Aug against today."""
    db = tmp_path / "restart.db"
    monkeypatch.setattr(replay, "replay_source", lambda: _fake_day([0, 30]))
    with TestClient(create_app(db_path=db)) as c:
        c.post("/api/queue/replay", json={"date": DAY, "speed": 3600})
        _wait_for(c, "done")
        before = _waits(c)
    with TestClient(create_app(db_path=db)) as c:
        status = c.get("/api/queue/replay").json()
        assert (status["status"], status["queue_time"]) == ("idle", f"{DAY}T08:30:00")
        after = _waits(c)
    assert max(after) <= max(before) < 40


def test_replay_errors(client: TestClient) -> None:
    assert client.post("/api/queue/replay", json={"date": "2026-01-01"}).status_code == 404
    assert client.post("/api/queue/replay", json={"date": DAY, "speed": 0}).status_code == 422
    assert client.post("/api/queue/replay", json={"date": DAY, "speed": 5000}).status_code == 422
    assert client.get("/api/queue/replay").json()["status"] == "idle"


def test_replay_without_pack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEXUS_DATA_DIR", str(tmp_path / "empty"))
    reload_settings()
    try:
        with TestClient(create_app(db_path=tmp_path / "r.db")) as c:
            assert c.post("/api/queue/replay", json={"date": DAY}).status_code == 503
    finally:
        monkeypatch.undo()
        reload_settings()


def test_replay_on_synthetic_day(client: TestClient) -> None:
    """The real reader end to end (limit 1 so no wait between arrivals)."""
    client.post("/api/queue/replay", json={"date": DAY, "speed": 3600, "limit": 1})
    assert _wait_for(client, "done")["n_done"] == 1
    assert len(client.get("/api/queue").json()) == 1
