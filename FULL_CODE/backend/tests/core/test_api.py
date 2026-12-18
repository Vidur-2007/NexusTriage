"""API tests for every endpoint (TestClient; owner A). Each client gets its own temp SQLite database.
Runs offline; the demo-case listing with records needs the pack."""

from __future__ import annotations

import shutil
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus import cli
from nexus.api import create_app
from nexus.api.schemas import INTAKE_EXAMPLE
from nexus.config import Settings, reload_settings
from nexus.contracts import TriageResult


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "api.db")) as c:
        yield c


L1_VITALS = {"bp_systolic": 66, "bp_diastolic": 40, "spo2_pct": 87}


def _post_triage(client: TestClient, visit_id: str, **fields: object) -> dict[str, object]:
    resp = client.post("/api/triage", json={**INTAKE_EXAMPLE, "visit_id": visit_id, **fields})
    assert resp.status_code == 200, resp.text
    body: dict[str, object] = resp.json()
    return body


def test_health(client: TestClient, base_settings: Settings) -> None:
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["versions"]["config"] == base_settings.config_hash
    assert {"pipeline", "config", "models"} <= set(body["versions"])
    assert body["llm_enabled"] is False


def test_triage_fills_ids_and_returns_contract(client: TestClient) -> None:
    start = time.perf_counter()
    resp = client.post("/api/triage", json=INTAKE_EXAMPLE)
    elapsed = time.perf_counter() - start
    assert resp.status_code == 200
    result = TriageResult.model_validate(resp.json())
    assert result.visit_id.startswith("OPD-")
    assert result.explanation is not None
    assert elapsed < 1.0  # spec: result < 1 s


def test_triage_rule_level_1(client: TestClient) -> None:
    body = {
        **INTAKE_EXAMPLE,
        "visit_id": "OPD-API00001",
        "bp_systolic": 66,
        "bp_diastolic": 40,
        "spo2_pct": 87,
    }
    result = client.post("/api/triage", json=body).json()
    assert result["visit_id"] == "OPD-API00001"
    assert result["level"] == 1
    assert result["department"] == "Emergency/Casualty"
    assert result["rule_floor"]["level1_fired"] is True


def test_triage_abstain(client: TestClient) -> None:
    body = {"age_years": 30, "sex": "F", "arrival_mode": "walk-in", "chief_complaint": "OPD"}
    result = client.post("/api/triage", json=body).json()
    assert result["level"] == "ABSTAIN"
    assert result["department"] == ""
    assert result["confidence"] is None


@pytest.mark.parametrize(
    "body",
    [
        {"age_years": 200, "sex": "M", "arrival_mode": "walk-in"},
        {"age_years": 30, "sex": "X", "arrival_mode": "walk-in"},
        {"age_years": 30, "sex": "M", "arrival_mode": "by helicopter"},
        {"sex": "M", "arrival_mode": "walk-in"},
    ],
)
def test_triage_rejects_invalid_input(client: TestClient, body: dict[str, object]) -> None:
    assert client.post("/api/triage", json=body).status_code == 422


def test_rules_list(client: TestClient, base_settings: Settings) -> None:
    rules = client.get("/api/rules").json()
    assert [r["rule_id"] for r in rules] == [r.id for r in base_settings.rules.rules]
    for r in rules:
        assert "{" not in r["description"], r
        assert r["condition"]
        assert r["max_level"] in (1, 2, 3, 4)


def test_rules_test_box(client: TestClient) -> None:
    body = client.post("/api/rules/test", json={"age_years": 40, "spo2_pct": 88}).json()
    assert body["floor"]["max_allowed_level"] == 2
    assert [h["rule_id"] for h in body["floor"]["hits"]] == ["B.SPO2_LT_92"]
    infant = client.post("/api/rules/test", json={"age_years": 0, "age_months": 2, "temp_c": 101.3}).json()
    assert infant["vitals"]["readings"]["temp_c"]["state"] == "recovered"
    assert "B.INFANT_FEVER_GE_38" in {h["rule_id"] for h in infant["floor"]["hits"]}
    half_bp = client.post(
        "/api/rules/test", json={"age_years": 25, "pregnant": "Y", "bp_systolic": 165}
    ).json()
    assert half_bp["vitals"]["readings"]["bp_systolic"]["state"] == "missing"  # a half pair is not measured
    body_preg = {"age_years": 25, "pregnant": "Y", "bp_systolic": 165, "bp_diastolic": 95}
    preg = client.post("/api/rules/test", json=body_preg).json()
    assert "B.PREG_SBP_GE_160" in {h["rule_id"] for h in preg["floor"]["hits"]}


def test_metrics_and_rule_hits_after_a_run(synthetic_env: Settings) -> None:
    with TestClient(create_app()) as c:
        empty = c.get("/api/metrics").json()
        assert empty["score"] is None
        assert empty["ladder"] == []
        assert all(r["hits_on_holdout"] is None for r in c.get("/api/rules").json())
        assert cli.main(["run", "--split", "holdout"]) == 0
        body = c.get("/api/metrics").json()
        assert body["run_id"].endswith("-holdout")
        assert 0.0 <= body["score"]["emergency_recall"] <= 1.0
        assert 0.0 <= body["abstain_rate"] <= 1.0
        assert len(body["ladder"]) == 1
        assert all(isinstance(r["hits_on_holdout"], int) for r in c.get("/api/rules").json())


def test_demo_cases_without_pack(synthetic_env: Settings) -> None:
    with TestClient(create_app()) as c:
        assert c.get("/api/demo-cases").status_code == 503  # synthetic pack has no demo visit ids


@pytest.mark.data
def test_demo_cases_with_pack(real_data: Path, client: TestClient) -> None:
    cases = client.get("/api/demo-cases").json()
    assert [c["id"] for c in cases] == list(range(1, 9))
    assert cases[0]["record"]["visit_id"] == "OPD-NQZ6G5N3"
    assert cases[6]["expected"]["level"] == "ABSTAIN"


def test_cors_allows_web_origin(client: TestClient) -> None:
    resp = client.options(
        "/api/health", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"}
    )
    assert resp.headers.get("access-control-allow-origin") == "http://localhost:5173"
    other = client.options(
        "/api/health", headers={"Origin": "http://evil.example", "Access-Control-Request-Method": "GET"}
    )
    assert "access-control-allow-origin" not in other.headers


# --- queue, actions, WebSocket ---------------------------------------------------------------------


def test_triage_enqueues_and_audits(client: TestClient) -> None:
    result = _post_triage(client, "OPD-API00002", **L1_VITALS)
    queue = client.get("/api/queue").json()
    assert [(i["visit_id"], i["level"], i["status"]) for i in queue] == [("OPD-API00002", 1, "waiting")]
    assert queue[0]["department"] == result["department"]
    audit = client.get("/api/audit").json()
    assert audit["chain_valid"] is True
    assert [(e["action"], e["visit_id"], e["after_level"]) for e in audit["entries"]] == [
        ("triage", "OPD-API00002", "1")
    ]


def test_triage_without_enqueue(client: TestClient) -> None:
    assert client.post("/api/triage?enqueue=false", json=INTAKE_EXAMPLE).status_code == 200
    assert client.get("/api/queue").json() == []
    assert client.get("/api/audit").json()["n_entries"] == 0


def test_queue_priority_order(client: TestClient) -> None:
    _post_triage(client, "OPD-API00003", arrival_ts="2026-08-25T09:00:00")
    _post_triage(client, "OPD-API00004", arrival_ts="2026-08-25T09:05:00", **L1_VITALS)
    order = [i["visit_id"] for i in client.get("/api/queue").json()]
    assert order == ["OPD-API00004", "OPD-API00003"]


def test_override_policy_over_http(client: TestClient) -> None:
    _post_triage(client, "OPD-API00005", **L1_VITALS)
    url = "/api/queue/OPD-API00005/action"
    nurse_down = client.post(
        url, json={"action": "override", "new_level": 4, "reason": "fine", "role": "nurse"}
    )
    assert nurse_down.status_code == 403
    doctor_no_reason = client.post(url, json={"action": "override", "new_level": 4, "role": "doctor"})
    assert doctor_no_reason.status_code == 403
    doctor = client.post(
        url, json={"action": "override", "new_level": 4, "reason": "probe artefact", "role": "doctor"}
    )
    assert doctor.status_code == 200
    assert (doctor.json()["level"], doctor.json()["triaged_level"], doctor.json()["status"]) == (
        4,
        1,
        "overridden",
    )
    nurse_up = client.post(url, json={"action": "escalate"})
    assert nurse_up.status_code == 200
    assert nurse_up.json()["level"] == 3
    assert client.post(url, json={"action": "override", "role": "doctor", "reason": "x"}).status_code == 422
    assert client.post(url, json={"action": "discharge"}).status_code == 422
    assert client.post("/api/queue/OPD-NOPE0000/action", json={"action": "accept"}).status_code == 404
    audit = client.get("/api/audit").json()
    assert audit["chain_valid"] is True
    assert [e["action"] for e in audit["entries"]] == ["escalate", "override", "triage"]  # newest first
    assert audit["entries"][1]["actor_role"] == "doctor"
    assert audit["entries"][1]["reason"] == "probe artefact"


def _next_queue_event(ws: Any) -> dict[str, Any]:
    """The next upsert/remove; feature events (``alerts.raised``, ...) share the stream and are skipped."""
    while True:
        event: dict[str, Any] = ws.receive_json()
        if event["type"] in ("upsert", "remove"):
            return event


def test_queue_stream(client: TestClient) -> None:
    _post_triage(client, "OPD-API00006")
    with client.websocket_connect("/api/queue/stream") as ws:
        snapshot = ws.receive_json()
        assert (snapshot["type"], snapshot["item"]["visit_id"]) == ("upsert", "OPD-API00006")
        _post_triage(client, "OPD-API00007", **L1_VITALS)
        event = _next_queue_event(ws)
        assert (event["type"], event["item"]["visit_id"], event["item"]["level"]) == (
            "upsert",
            "OPD-API00007",
            1,
        )
        client.post("/api/queue/OPD-API00006/action", json={"action": "accept"})
        accepted = _next_queue_event(ws)
        assert (accepted["item"]["visit_id"], accepted["item"]["status"]) == ("OPD-API00006", "accepted")


def test_audit_limit(client: TestClient) -> None:
    for i in range(3):
        _post_triage(client, f"OPD-API0001{i}")
    body = client.get("/api/audit?limit=2").json()
    assert body["n_entries"] == 3
    assert [e["visit_id"] for e in body["entries"]] == ["OPD-API00012", "OPD-API00011"]
    assert body["entries"][0]["prev_hash"] == body["entries"][1]["hash"]
    assert client.get("/api/audit?limit=0").status_code == 422


# --- what-if, models, simulation, config -------------------------------------------------------------


def test_whatif(client: TestClient) -> None:
    base = {**INTAKE_EXAMPLE, "visit_id": "OPD-API00020"}
    same = client.post("/api/whatif", json={"record": base, "changes": {}}).json()
    worse = client.post("/api/whatif", json={"record": base, "changes": L1_VITALS})
    assert worse.status_code == 200
    assert worse.json()["level"] == 1
    assert worse.json()["visit_id"] == "OPD-API00020"
    assert same["level"] != 1
    assert client.get("/api/queue").json() == []  # what-if never queues
    bad_field = client.post("/api/whatif", json={"record": base, "changes": {"blood_group": "O+"}})
    assert bad_field.status_code == 422
    bad_value = client.post("/api/whatif", json={"record": base, "changes": {"sex": "X"}})
    assert bad_value.status_code == 422


def test_models_and_model_card(client: TestClient) -> None:
    manifest = client.get("/api/models").json()
    assert isinstance(manifest, dict)
    assert manifest
    card = client.get("/api/model-card")
    assert card.status_code == 200
    assert card.headers["content-type"].startswith("text/markdown")
    assert card.text.startswith("#")


def test_simulation_on_synthetic_pack(synthetic_env: Settings, tmp_path: Path) -> None:
    with TestClient(create_app(db_path=tmp_path / "sim.db")) as c:
        body = c.get("/api/simulation", params={"date": "2026-08-25"}).json()
        assert body["date"] == "2026-08-25"
        assert body["fcfs"]["n_patients"] == body["nexus"]["n_patients"] > 0
        assert c.get("/api/simulation").json() == body  # default date, cached
        assert c.get("/api/simulation", params={"date": "2026-01-01"}).status_code == 404
        assert c.get("/api/simulation", params={"date": "not-a-date"}).status_code == 422


def test_simulation_without_pack(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NEXUS_DATA_DIR", str(tmp_path / "empty"))
    reload_settings()
    try:
        with TestClient(create_app(db_path=tmp_path / "sim.db")) as c:
            assert c.get("/api/simulation").status_code == 503
            assert c.get("/api/demo-cases").status_code == 503
    finally:
        monkeypatch.undo()
        reload_settings()


def test_config(client: TestClient, base_settings: Settings) -> None:
    body = client.get("/api/config").json()
    assert body["config_hash"] == base_settings.config_hash
    assert body["cost_matrix"]["5"]["E"] == base_settings.costs.missed_emergency
    assert body["policy"]["deescalation_requires_role"] == "doctor"
    assert set(body) >= {"costs", "policy", "vitals", "departments", "models", "sim"}


@pytest.fixture
def config_copy(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, base_settings: Settings) -> Iterator[Path]:
    """A writable copy of config/ that the app reads (NEXUS_CONFIG_DIR)."""
    cdir = tmp_path / "config"
    shutil.copytree(base_settings.config_dir, cdir)
    monkeypatch.setenv("NEXUS_CONFIG_DIR", str(cdir))
    reload_settings()
    yield cdir
    monkeypatch.undo()
    reload_settings()


def test_config_reload(config_copy: Path, tmp_path: Path) -> None:
    with TestClient(create_app(db_path=tmp_path / "cfg.db")) as c:
        before = c.get("/api/config").json()["config_hash"]
        unchanged = c.post("/api/config/reload").json()
        assert unchanged == {"previous_hash": before, "config_hash": before, "changed": False}
        costs = config_copy / "costs.yaml"
        costs.write_text(costs.read_text(encoding="utf-8") + "\n# surprise round edit\n", encoding="utf-8")
        changed = c.post("/api/config/reload").json()
        assert changed["changed"] is False  # comments do not change the parsed config
        text = costs.read_text(encoding="utf-8")
        costs.write_text(text.replace("missed_emergency: 20.0", "missed_emergency: 25.0"), encoding="utf-8")
        changed = c.post("/api/config/reload").json()
        assert changed["changed"] is True
        assert c.get("/api/config").json()["costs"]["missed_emergency"] == 25
        assert c.get("/api/health").json()["versions"]["config"] == changed["config_hash"]
        costs.write_text("missed_emergency: [unclosed", encoding="utf-8")
        assert c.post("/api/config/reload").status_code == 422
        assert c.get("/api/config").json()["config_hash"] == changed["config_hash"]  # old config kept
        audit = c.get("/api/audit").json()
        assert [e["action"] for e in audit["entries"]] == ["config_reload"] * 3
        assert audit["chain_valid"] is True


# --- printable slip ----------------------------------------------------------------------------------


def test_slip(client: TestClient) -> None:
    _post_triage(client, "OPD-SLIP0001", chief_complaint="<script>alert(1)</script> chakkar", **L1_VITALS)
    resp = client.get("/api/queue/OPD-SLIP0001/slip")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/html")
    html = resp.text
    assert "OPD-SLIP0001" in html
    assert "Level 1" in html
    assert "<script>alert" not in html  # form text is escaped
    assert "&lt;script&gt;" in html
    assert "the triage nurse decides" in html
    client.post(
        "/api/queue/OPD-SLIP0001/action",
        json={"action": "override", "new_level": 3, "reason": "re-measured", "role": "doctor"},
    )
    assert "Changed by staff: triaged 1, now 3" in client.get("/api/queue/OPD-SLIP0001/slip").text
    assert client.get("/api/queue/OPD-NOPE0000/slip").status_code == 404
