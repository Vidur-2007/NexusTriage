"""F1 emergency alerts (docs/specs/features/01-LAPTOP-1-SPEC.md F1), with a fake queue clock."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import alerts as alerts_api
from nexus.api import create_app
from nexus.config import get_settings
from nexus.db import Database, open_database
from nexus.db.queue import Actor
from nexus.features.l1.alerts import (
    ack_alert,
    alert_stats,
    auto_ack_due,
    escalate_due,
    raise_alert,
    simulated_ack_delay,
)
from tests.conftest import make_record

T0 = datetime(2026, 8, 25, 10, 42)
ACTOR = Actor(role="system", config_hash="cfg", manifest_version="test")
L1_VITALS = {"bp_systolic": 66, "bp_diastolic": 40, "spo2_pct": 87}


class FakeClock:
    """Stands in for deps.QueueClock: time only moves when the test says so."""

    def __init__(self, t: datetime, replaying: bool = False) -> None:
        self.t, self.replaying = t, replaying

    def now(self) -> datetime:
        return self.t

    def follow(self, start: datetime, speed: float) -> None:
        self.t, self.replaying = start, True

    def reset(self) -> None:
        self.replaying = False


@pytest.fixture
def cfg() -> dict[str, Any]:
    alerts: dict[str, Any] = get_settings().features["alerts"]
    return alerts


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = open_database(tmp_path / "alerts.db")
    yield database
    database.dispose()


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "alerts-api.db")) as c:
        c.app.state.clock = FakeClock(T0)  # type: ignore[attr-defined]
        yield c


def _clock(client: TestClient) -> FakeClock:
    clock: FakeClock = client.app.state.clock  # type: ignore[attr-defined]
    return clock


def _alerts(client: TestClient, **params: str) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = client.get("/api/alerts", params=params).json()["alerts"]
    return alerts


def _audit_actions(client: TestClient) -> list[str]:
    return [e["action"] for e in client.get("/api/audit").json()["entries"]]


# --- logic with a fake clock -----------------------------------------------------------------------


def test_raise_only_for_level_1_2_abstain_and_never_twice(db: Database, cfg: dict[str, Any]) -> None:
    assert raise_alert(db, "OPD-A", "3", T0, cfg) == (None, [])
    assert raise_alert(db, "OPD-A", "4", T0, cfg) == (None, [])
    new, closed = raise_alert(db, "OPD-A", "2", T0, cfg)
    assert new is not None
    assert (new.severity, new.status, new.timeout_s, new.escalate_to) == (
        "high",
        "open",
        120,
        "doctor on duty",
    )
    assert closed == []
    assert raise_alert(db, "OPD-A", "2", T0 + timedelta(seconds=5), cfg) == (
        None,
        [],
    )  # refresh: no duplicate
    worse, replaced = raise_alert(db, "OPD-A", "1", T0 + timedelta(seconds=9), cfg)  # more urgent: new alert
    assert worse is not None
    assert worse.severity == "critical"
    assert [a.id for a in replaced] == [new.id]
    nurse, _ = raise_alert(db, "OPD-B", "ABSTAIN", T0, cfg)
    assert nurse is not None
    assert (nurse.severity, nurse.escalate_to) == ("nurse", "senior nurse")


def test_escalation_after_timeout(db: Database, cfg: dict[str, Any]) -> None:
    alert, _ = raise_alert(db, "OPD-C", "1", T0, cfg)
    assert alert is not None
    assert escalate_due(db, cfg, T0 + timedelta(seconds=29), ACTOR) == []
    (escalated,) = escalate_due(db, cfg, T0 + timedelta(seconds=95), ACTOR)  # checked late, as at 60x
    assert escalated.status == "escalated"
    assert escalated.escalated_at == T0 + timedelta(seconds=30)  # when it ran out, not when checked
    assert escalate_due(db, cfg, T0 + timedelta(seconds=200), ACTOR) == []  # once only
    acked = ack_alert(db, alert.id, "doctor", T0 + timedelta(seconds=151), ACTOR, cfg)
    assert (acked.status, acked.acked_role, acked.ack_s) == ("acked", "doctor", 151)


def test_simulated_responder_is_seeded_and_marked(db: Database, cfg: dict[str, Any]) -> None:
    alert, _ = raise_alert(db, "OPD-D", "2", T0, cfg)
    assert alert is not None
    delay = simulated_ack_delay(alert.id, cfg)
    assert 20 <= delay <= 150
    assert delay == simulated_ack_delay(alert.id, cfg)
    assert auto_ack_due(db, cfg, T0 + timedelta(seconds=delay - 1), ACTOR) == []
    (acked,) = auto_ack_due(db, cfg, T0 + timedelta(seconds=300), ACTOR)
    assert (acked.simulated, acked.acked_role, acked.status) == (True, "simulated", "acked")
    assert acked.ack_s == pytest.approx(delay)


def test_stats_split_real_and_simulated(db: Database, cfg: dict[str, Any]) -> None:
    ids = []
    for i, level in enumerate(["1", "2", "2", "ABSTAIN"]):
        alert, _ = raise_alert(db, f"OPD-S{i}", level, T0, cfg)
        assert alert is not None
        ids.append(alert.id)
    ack_alert(db, ids[0], "nurse", T0 + timedelta(seconds=20), ACTOR, cfg)
    ack_alert(db, ids[1], "doctor", T0 + timedelta(seconds=60), ACTOR, cfg)
    escalate_due(db, cfg, T0 + timedelta(seconds=130), ACTOR)  # ids[2] (high) escalates; ids[3] nurse not yet
    auto_ack_due(db, cfg, T0 + timedelta(seconds=400), ACTOR)  # simulated responder takes ids[2] and ids[3]
    stats = alert_stats(db)
    assert (stats.n, stats.n_acked, stats.n_escalated) == (
        4,
        4,
        1,
    )  # only ids[2]; escalation was checked at 130 s
    assert (stats.real.n, stats.real.n_acked, stats.real.ack_median_s) == (2, 2, 40.0)
    assert (stats.simulated.n, stats.simulated.n_acked) == (2, 2)
    assert stats.simulated_share == 0.5
    assert set(stats.by_severity) == {"critical", "high", "nurse"}
    assert stats.by_severity["high"].n == 2
    assert alert_stats(db, since=T0 + timedelta(hours=1)).n == 0


# --- API, event handlers, audit and feed -----------------------------------------------------------


def test_triage_raises_an_alert_once_and_publishes_it(client: TestClient) -> None:
    with client.websocket_connect("/api/queue/stream") as ws:
        level = client.post(
            "/api/triage", json=make_record(visit_id="OPD-AL0001", **L1_VITALS).model_dump(mode="json")
        )
        assert level.json()["level"] == 1
        assert ws.receive_json()["type"] == "upsert"
        event = ws.receive_json()
        assert event["type"] == "alerts.raised"
        assert (event["alert"]["visit_id"], event["alert"]["severity"]) == ("OPD-AL0001", "critical")
    client.post("/api/triage", json=make_record(visit_id="OPD-AL0001", **L1_VITALS).model_dump(mode="json"))
    (alert,) = _alerts(client)
    assert alert["remaining_s"] == 30
    _clock(client).t = T0 + timedelta(seconds=12)
    assert _alerts(client)[0]["remaining_s"] == 18
    client.post("/api/triage", json=make_record(visit_id="OPD-AL0002").model_dump(mode="json"))  # routine
    assert len(_alerts(client, status="all")) == 1


def test_ack_is_audited_and_rejected_twice(client: TestClient) -> None:
    client.post("/api/triage", json=make_record(visit_id="OPD-AL0003", **L1_VITALS).model_dump(mode="json"))
    (alert,) = _alerts(client)
    _clock(client).t = T0 + timedelta(seconds=48)
    acked = client.post(f"/api/alerts/{alert['id']}/ack", json={"role": "nurse"}).json()
    assert (acked["status"], acked["acked_role"], acked["ack_s"]) == ("acked", "nurse", 48)
    assert _audit_actions(client)[0] == "alert_ack"
    assert client.post(f"/api/alerts/{alert['id']}/ack", json={"role": "doctor"}).status_code == 409
    assert client.post("/api/alerts/999/ack", json={"role": "doctor"}).status_code == 404
    assert client.post(f"/api/alerts/{alert['id']}/ack", json={"role": "admin"}).status_code == 422
    assert _alerts(client) == []
    assert _alerts(client, status="all", visit_id="OPD-AL0003")[0]["status"] == "acked"


def test_escalation_loop_step_is_audited(client: TestClient) -> None:
    client.post("/api/triage", json=make_record(visit_id="OPD-AL0004", **L1_VITALS).model_dump(mode="json"))
    _clock(client).t = T0 + timedelta(seconds=31)
    alerts_api._tick(client.app)  # type: ignore[arg-type]
    (alert,) = _alerts(client)
    assert alert["status"] == "escalated"
    assert alert["remaining_s"] is None
    assert "alert_escalate" in _audit_actions(client)
    stats = client.get("/api/alerts/stats").json()
    assert (stats["n"], stats["n_escalated"], stats["n_acked"]) == (1, 1, 0)


def test_replay_auto_ack_is_simulated(client: TestClient) -> None:
    clock = _clock(client)
    client.post("/api/triage", json=make_record(visit_id="OPD-AL0005", **L1_VITALS).model_dump(mode="json"))
    clock.t = T0 + timedelta(seconds=151)
    alerts_api._tick(client.app)  # type: ignore[arg-type]
    assert _alerts(client)[0]["status"] == "escalated"  # not replaying: nobody auto-acknowledges
    clock.replaying = True
    alerts_api._tick(client.app)  # type: ignore[arg-type]
    (alert,) = _alerts(client, status="all")
    assert (alert["status"], alert["simulated"], alert["acked_role"]) == ("acked", True, "simulated")
    stats = client.get("/api/alerts/stats").json()
    assert (stats["simulated"]["n_acked"], stats["real"]["n_acked"], stats["simulated_share"]) == (1, 0, 1.0)


def test_actions_raise_and_seen_closes(client: TestClient) -> None:
    client.post("/api/triage", json=make_record(visit_id="OPD-AL0006").model_dump(mode="json"))
    assert _alerts(client) == []
    act = {"action": "override", "new_level": 2, "reason": "looks grey and sweaty", "role": "nurse"}
    client.post("/api/queue/OPD-AL0006/action", json=act)
    (alert,) = _alerts(client)
    assert (alert["level"], alert["severity"]) == ("2", "high")
    client.post("/api/queue/OPD-AL0006/action", json={"action": "seen", "role": "doctor"})
    assert _alerts(client) == []
    assert _alerts(client, status="all")[0]["status"] == "closed"


def test_visit_leaving_the_queue_closes_its_alerts(client: TestClient) -> None:
    """A replay clears the queue; replaying the same visit later must raise a fresh alert."""
    form = make_record(visit_id="OPD-AL0007", **L1_VITALS).model_dump(mode="json")
    client.post("/api/triage", json=form)
    (alert,) = _alerts(client)
    client.post(f"/api/alerts/{alert['id']}/ack", json={"role": "nurse"})
    client.post("/api/queue/OPD-AL0007/action", json={"action": "seen", "role": "doctor"})  # publishes remove
    # The background task handles the remove event asynchronously.
    for _ in range(100):
        if _alerts(client, status="all")[0]["status"] == "closed":
            break
        client.get("/api/health")
    assert _alerts(client, status="all")[0]["status"] == "closed"
    client.post("/api/triage", json=form)
    assert len(_alerts(client)) == 1  # a fresh alert for the returning visit


def test_live_patient_during_a_replay_is_timed_in_real_seconds_and_left_to_staff(client: TestClient) -> None:
    """Demo step 2: the replay clock runs 60x on 25 Aug; a patient typed in on the console arrives today.
    Their alert must count down in real seconds and wait for a person, not the simulated responder."""
    clock = _clock(client)
    clock.replaying = True
    client.post("/api/triage", json=make_record(visit_id="OPD-REPLAY1", **L1_VITALS).model_dump(mode="json"))
    live = make_record(visit_id="OPD-LIVE01", **L1_VITALS).model_dump(mode="json", exclude={"arrival_ts"})
    live["arrival_ts"] = datetime.now().replace(microsecond=0).isoformat()
    client.post("/api/triage", json=live)
    clock.t = T0 + timedelta(minutes=30)  # half an hour of replayed time later
    alerts_api._tick(client.app)  # type: ignore[arg-type]
    by_visit = {a["visit_id"]: a for a in _alerts(client, status="all")}
    assert by_visit["OPD-REPLAY1"]["status"] == "acked"  # replayed visit: simulated responder
    assert by_visit["OPD-REPLAY1"]["simulated"] is True
    mine = by_visit["OPD-LIVE01"]
    assert mine["status"] == "open"  # live visit: not escalated by replayed time, not auto-acknowledged
    assert 20 < mine["remaining_s"] <= 30  # critical: 30 real seconds
    acked = client.post(f"/api/alerts/{mine['id']}/ack", json={"role": "nurse"}).json()
    assert (acked["acked_role"], acked["simulated"]) == ("nurse", False)
    assert 0 <= acked["ack_s"] < 10
