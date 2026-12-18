"""F29 offline rule cache and agreement file, F40 ambulance pre-alerts (01-LAPTOP-1-SPEC.md F29, F40)."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import get_settings
from nexus.features.l1.offline import offline_rules

WEB = Path(__file__).parents[3] / "web" / "src"
AGREEMENT = WEB / "lib" / "offline" / "agreement.json"
RULES_TEST = WEB / "mocks" / "fixtures" / "rules_test.json"
REGEN = "python -m nexus.features.l1.offline ../web/src/lib/offline/agreement.json"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "f29.db")) as c:
        yield c


def test_offline_rules_hold_only_vital_and_age_rules() -> None:
    data = offline_rules(get_settings())
    kinds = {r["vital"] for r in data["rules"]}
    assert kinds <= {"bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct", "doubt", "age_only"}
    assert all(r["requires_flag"] is None for r in data["rules"])
    assert {"A.SPO2_LT_85", "B.INFANT_FEVER_GE_38", "D.INFANT_NEVER_L5"} <= {r["id"] for r in data["rules"]}
    assert data["vitals"]["temp_c"]["fahrenheit"] == [86.0, 113.0]


def test_agreement_file_matches_post_rules_test(client: TestClient) -> None:
    """Every case the web port is tested on gets the same answer from POST /api/rules/test today."""
    data = json.loads(AGREEMENT.read_text(encoding="utf-8"))
    live = client.get("/api/reference/offline-rules").json()
    live.pop("config_hash")
    assert data["offline_rules"] == live, f"rules changed: regenerate with `{REGEN}`"
    assert len(data["cases"]) >= 90
    for name, case in data["cases"].items():
        got = client.post("/api/rules/test", json=case["request"]).json()
        readings = {n: [r["state"], r["value"], r["note"]] for n, r in got["vitals"]["readings"].items()}
        hits = [[h["rule_id"], h["max_level"], h["reason"]] for h in got["floor"]["hits"]]
        want = case["expect"]
        assert (readings, got["floor"]["max_allowed_level"], hits) == (
            want["readings"],
            want["level"],
            want["hits"],
        ), f"{name}: regenerate with `{REGEN}`"


def test_agreement_file_includes_every_rules_test_fixture_case() -> None:
    cases = json.loads(AGREEMENT.read_text(encoding="utf-8"))["cases"]
    fixture = json.loads(RULES_TEST.read_text(encoding="utf-8"))
    for name, case in fixture.items():
        mine = cases[f"fixture:{name}"]
        assert mine["request"] == case["request"]
        assert mine["expect"]["level"] == case["response"]["floor"]["max_allowed_level"]


def _alert(client: TestClient, **over: Any) -> Any:
    body = {
        "eta_min": 8,
        "age_years": 45,
        "sex": "M",
        "what": "road accident",
        "spo2_pct": 93,
        "simulated": True,
    }
    return client.post("/api/prealerts", json=body | over)


def test_prealert_create_list_arrive_and_audit(client: TestClient) -> None:
    with client.websocket_connect("/api/queue/stream") as ws:
        res = _alert(client)
        events = []
        while not any(e["type"] == "prealert.created" for e in events):
            events.append(ws.receive_json())
    assert res.status_code == 201
    pa = res.json()
    assert pa["status"] == "en_route"
    assert pa["simulated"] is True
    assert pa["spo2_pct"] == 93
    _alert(client, eta_min=3, what="chest pain", age_years=60)
    listed = client.get("/api/prealerts").json()["prealerts"]
    assert [p["what"] for p in listed] == ["chest pain", "road accident"]  # soonest ETA first
    assert client.get(f"/api/prealerts/{pa['id']}").json()["what"] == "road accident"

    done = client.post(f"/api/prealerts/{pa['id']}/arrived", json={"role": "nurse"}).json()
    assert done["status"] == "arrived"
    assert done["arrived_at"]
    again = client.post(f"/api/prealerts/{pa['id']}/arrived", json={"role": "nurse"}).json()
    assert again["arrived_at"] == done["arrived_at"]
    assert [p["what"] for p in client.get("/api/prealerts").json()["prealerts"]] == ["chest pain"]
    assert len(client.get("/api/prealerts", params={"status": "all"}).json()["prealerts"]) == 2

    entries = client.get("/api/audit").json()["entries"]
    actions = [e["action"] for e in entries if e["action"].startswith("prealert_")]
    assert sorted(actions) == ["prealert_arrived", "prealert_create", "prealert_create"]  # repeat not audited
    assert any("45 M, road accident (ETA 8 min) [simulated]" in e["reason"] for e in entries)


def test_prealert_validation_and_unknown_id(client: TestClient) -> None:
    assert _alert(client, eta_min=-1).status_code == 422
    assert _alert(client, sex="X").status_code == 422
    assert _alert(client, what="").status_code == 422
    assert client.get("/api/prealerts/999").status_code == 404
    assert client.post("/api/prealerts/999/arrived", json={}).status_code == 404
