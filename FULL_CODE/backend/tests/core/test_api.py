"""API smoke tests (TestClient; owner A). Runs offline; the demo-case listing needs the pack."""

from __future__ import annotations

import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nexus import cli
from nexus.api import create_app
from nexus.api.schemas import INTAKE_EXAMPLE
from nexus.config import Settings
from nexus.contracts import TriageResult


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(create_app()) as c:
        yield c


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
