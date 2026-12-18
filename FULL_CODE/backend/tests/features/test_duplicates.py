"""F22 duplicate-registration detection (docs/specs/features/01-LAPTOP-1-SPEC.md F22)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import get_settings
from nexus.features.l1.duplicates import match, normalise, similarity
from tests.conftest import make_record

T0 = datetime(2026, 8, 10, 10, 0)
COMPLAINT = "bukhar hai 4 din se, body pain"


@pytest.fixture
def cfg() -> dict[str, Any]:
    dup: dict[str, Any] = get_settings().features["duplicates"]
    return dup


def _rec(visit_id: str, minutes: float = 0, **fields: Any) -> Any:
    base = {"visit_id": visit_id, "arrival_ts": T0 + timedelta(minutes=minutes), "age_years": 34, "sex": "M",
            "chief_complaint": COMPLAINT}  # fmt: skip
    return make_record(**{**base, **fields})


def test_normalise_and_similarity() -> None:
    assert normalise("  Bukhar HAI!!  4 din-se ") == "bukhar hai 4 din se"
    assert normalise("बुखार है।") == "बुखार है"
    assert similarity("bukhar hai 4 din se", "Bukhar hai, 4 din se!") == 1.0
    assert similarity("bukhar hai 4 din se", "bukhaar hai 4 din se") > 0.9
    assert similarity("", "fever") == 0.0


def test_a_respelled_registration_matches_with_reasons(cfg: dict[str, Any]) -> None:
    hit = match(_rec("B", 25, age_years=35, chief_complaint="bukhaar hai 4 din se body pian"), _rec("A"), cfg)
    assert hit is not None
    score, reasons = hit
    assert score >= cfg["min_text_similarity"]
    assert reasons == ["same sex (M)", "age 34 and 35 (within 1 y)", f"complaint similarity {score:.2f}",
                       "arrived 25 min apart"]  # fmt: skip


@pytest.mark.parametrize(
    ("change", "why"),
    [
        ({"sex": "F"}, "different sex"),
        ({"age_years": 37}, "age outside the tolerance"),
        ({"chief_complaint": "knee pain after a fall"}, "different complaint"),
        ({"chief_complaint": "fever"}, "complaint too short to tell patients apart"),
    ],
    ids=["sex", "age", "complaint", "short"],
)
def test_each_check_can_rule_a_pair_out(change: dict[str, Any], why: str, cfg: dict[str, Any]) -> None:
    other = _rec("A", chief_complaint="fever") if change.get("chief_complaint") == "fever" else _rec("A")
    assert match(_rec("B", 10, **change), other, cfg) is None, why


def test_window_and_day_bound_the_search(cfg: dict[str, Any]) -> None:
    assert match(_rec("B", 120), _rec("A"), cfg) is not None
    assert match(_rec("B", 121), _rec("A"), cfg) is None
    late = _rec("A", arrival_ts=datetime(2026, 8, 9, 23, 50))
    assert match(_rec("B", arrival_ts=datetime(2026, 8, 10, 0, 5)), late, cfg) is None  # another day
    assert match(_rec("A"), _rec("A"), cfg) is None  # the same visit
    assert match(_rec("B", 10, sex="F"), _rec("A"), {**cfg, "require_same_sex": False}) is not None


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "duplicates.db")) as c:
        yield c


def _post(client: TestClient, visit_id: str, minutes: float, **fields: Any) -> dict[str, Any]:
    form = _rec(visit_id, minutes, **fields).model_dump(mode="json")
    out: dict[str, Any] = client.post("/api/triage", json=form).json()
    return out


def _queue(client: TestClient) -> dict[str, Any]:
    return {i["visit_id"]: i for i in client.get("/api/queue").json()}


def _audit(client: TestClient, action: str) -> list[dict[str, Any]]:
    return [e for e in client.get("/api/audit").json()["entries"] if e["action"] == action]


def test_suspicion_is_stored_once_and_published(client: TestClient) -> None:
    _post(client, "OPD-DUPA0001", 0)
    _post(client, "OPD-DUPZ0009", 5, sex="F", chief_complaint="pet dard since morning")  # unrelated
    with client.websocket_connect("/api/queue/stream") as ws:
        _post(client, "OPD-DUPB0002", 20, chief_complaint="bukhaar hai 4 din se body pian")
        events = [ws.receive_json() for _ in range(4)]  # 2 queued items on connect, the upsert, the suspicion
    suspected = [e for e in events if e["type"] == "duplicates.suspected"]
    assert len(suspected) == 1
    assert suspected[0]["duplicate"]["visit_id"] == "OPD-DUPB0002"
    assert suspected[0]["duplicate"]["other_id"] == "OPD-DUPA0001"
    _post(
        client, "OPD-DUPB0002", 20, chief_complaint="bukhaar hai 4 din se body pian"
    )  # re-triage: no repeat
    open_ = client.get("/api/duplicates", params={"status": "open"}).json()
    assert [(d["visit_id"], d["other_id"], d["heuristic"]) for d in open_] == [
        ("OPD-DUPB0002", "OPD-DUPA0001", True)
    ]
    assert open_[0]["reasons"][0] == "same sex (M)"


def test_replay_and_batch_sources_are_not_checked(client: TestClient) -> None:
    _post(client, "OPD-DUPA0001", 0)
    form = _rec("OPD-DUPB0002", 10).model_dump(mode="json")
    client.post("/api/triage", json={**form, "source": "batch"})
    assert client.get("/api/duplicates").json() == []


def test_same_patient_keeps_the_more_urgent_visit_and_marks_the_other_seen(client: TestClient) -> None:
    _post(client, "OPD-DUPA0001", 0)
    _post(client, "OPD-DUPB0002", 15, chief_complaint="bukhaar hai 4 din se body pian, bleeding gums")
    q = _queue(client)
    assert q["OPD-DUPB0002"]["level"] == 2  # the later registration says more: RF_DENGUE_WARNING
    assert q["OPD-DUPA0001"]["level"] != 2
    dup = client.get("/api/duplicates", params={"status": "open"}).json()[0]

    out = client.post(
        f"/api/duplicates/{dup['id']}", json={"decision": "same_patient", "role": "nurse"}
    ).json()
    assert (out["status"], out["kept"], out["decided_role"]) == ("same_patient", "OPD-DUPB0002", "nurse")
    q = _queue(client)
    assert "OPD-DUPB0002" in q
    assert "OPD-DUPA0001" not in q  # seen leaves the queue
    seen = _audit(client, "seen")
    assert [(e["visit_id"], e["reason"]) for e in seen] == [("OPD-DUPA0001", "duplicate of OPD-DUPB0002")]
    decided = _audit(client, "duplicates_decide")
    assert decided[0]["reason"] == "same patient: kept OPD-DUPB0002, OPD-DUPA0001 marked seen as a duplicate"
    assert client.get("/api/duplicates", params={"status": "open"}).json() == []

    again = client.post(f"/api/duplicates/{dup['id']}", json={"decision": "different"})
    assert again.status_code == 409
    assert client.post("/api/duplicates/9999", json={"decision": "different"}).status_code == 404


def test_same_patient_on_a_tie_keeps_the_earlier_visit(client: TestClient) -> None:
    _post(client, "OPD-DUPA0001", 0)
    _post(client, "OPD-DUPB0002", 15, chief_complaint="bukhaar hai 4 din se body pian")
    q = _queue(client)
    assert q["OPD-DUPA0001"]["level"] == q["OPD-DUPB0002"]["level"]
    dup = client.get("/api/duplicates").json()[0]
    out = client.post(f"/api/duplicates/{dup['id']}", json={"decision": "same_patient"}).json()
    assert out["kept"] == "OPD-DUPA0001"
    assert set(_queue(client)) == {"OPD-DUPA0001"}


def test_different_closes_the_suspicion_and_changes_nothing_else(client: TestClient) -> None:
    _post(client, "OPD-DUPA0001", 0)
    _post(client, "OPD-DUPB0002", 15, chief_complaint="bukhaar hai 4 din se body pian")
    dup = client.get("/api/duplicates").json()[0]
    out = client.post(f"/api/duplicates/{dup['id']}", json={"decision": "different", "role": "doctor"}).json()
    assert (out["status"], out["kept"]) == ("different", None)
    assert set(_queue(client)) == {"OPD-DUPA0001", "OPD-DUPB0002"}
    assert _audit(client, "seen") == []
    entry = _audit(client, "duplicates_decide")[0]
    assert (entry["actor_role"], entry["reason"]) == (
        "doctor",
        "different patients: OPD-DUPB0002 and OPD-DUPA0001",
    )
    assert client.get("/api/duplicates", params={"status": "different"}).json()[0]["id"] == dup["id"]
