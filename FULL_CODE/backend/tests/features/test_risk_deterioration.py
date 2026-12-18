"""F27 risk badges and vital bands, F28 visit history and deterioration (01-LAPTOP-1-SPEC.md F27, F28)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import get_settings
from nexus.db.queue import LANE_RANK
from nexus.features.l1.deterioration import HistoryEntry, deterioration
from nexus.features.l1.risk import risk_badges, vital_bands
from nexus.pipeline import triage
from tests.conftest import make_record

T0 = datetime(2026, 8, 10, 10, 12)


def test_bands_follow_the_rules_at_each_age() -> None:
    s = get_settings()
    adult = vital_bands(34, None, False, s)
    assert adult["spo2_pct"].normal == (93.0, 100.0)
    assert {z.rule_id for z in adult["spo2_pct"].zones} >= {"B.SPO2_LT_92", "C.SPO2_92_93"}
    assert adult["pulse_bpm"].normal == (40.0, 111.0)
    assert adult["bp_diastolic"].zones == []  # no rule for a non-pregnant adult
    assert vital_bands(3, None, False, s)["pulse_bpm"].normal == (60.0, 140.0)
    infant = vital_bands(0, 1, False, s)
    assert infant["temp_c"].normal == (36.0, 38.0)
    assert infant["pulse_bpm"].normal == (60.0, 180.0)
    assert vital_bands(7, None, False, s)["bp_systolic"].normal[0] == 84.0  # PALS 70 + 2 x age
    preg = vital_bands(26, None, True, s)
    assert preg["bp_systolic"].normal == (90.0, 140.0)
    assert preg["bp_diastolic"].normal == (20.0, 90.0)


@pytest.mark.parametrize(
    ("fields", "codes"),
    [
        ({"age_years": 0, "age_months": 1}, ["infant"]),
        ({"age_years": 3}, ["child"]),
        ({"age_years": 70, "arrival_mode": "ambulance-referred"}, ["elderly", "ambulance"]),
        ({"age_years": 26, "sex": "F", "pregnant": "Y"}, ["pregnant"]),
        ({"age_years": 50, "known_conditions": "diabetes", "current_medications": "insulin"}, ["insulin"]),
        ({"age_years": 40}, []),
    ],
)
def test_risk_badges(fields: dict[str, Any], codes: list[str]) -> None:
    record = make_record(**{"chief_complaint": "weakness", "arrival_mode": "walk-in", **fields})
    cfg = get_settings().features["reference"]["risk_badges"]
    assert [b.code for b in risk_badges(record, triage(record, explain=False), cfg)] == codes


def _entry(minutes: int, flags: list[str] | None = None, **vitals: float | None) -> HistoryEntry:
    return HistoryEntry(at=T0 + timedelta(minutes=minutes), source="recheck", level="3", red_flags=flags or [],
                        vitals=vitals)  # fmt: skip


def test_deterioration_thresholds() -> None:
    cfg = get_settings().features["emergency"]
    first = _entry(0, spo2_pct=96, pulse_bpm=90, bp_systolic=120, temp_c=37.0)
    worse = _entry(30, ["RF_RESP_DISTRESS"], spo2_pct=93, pulse_bpm=110, bp_systolic=100, temp_c=38.4)
    found = deterioration([first, worse], cfg)
    assert [f.code for f in found] == ["spo2_drop", "pulse_rise", "systolic_drop", "new_fever", "new_flag"]
    assert found[0].message == "SpO2 96 → 93"
    just_under = _entry(30, spo2_pct=94, pulse_bpm=109, bp_systolic=101, temp_c=37.9)
    assert deterioration([first, just_under], cfg) == []
    assert deterioration([first], cfg) == []
    assert deterioration([first, _entry(30, spo2_pct=None)], cfg) == []  # a missing reading is not a drop


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "f28.db")) as c:
        yield c


def _level(client: TestClient, visit_id: str) -> Any:
    return next(i["level"] for i in client.get("/api/queue").json() if i["visit_id"] == visit_id)


def test_recheck_flow_finds_the_deterioration_and_never_lowers_the_level(client: TestClient) -> None:
    base = make_record(visit_id="OPD-F28TEST1", arrival_ts=T0, age_years=45, chief_complaint="khansi aur bukhar",
                       spo2_pct=96, pulse_bpm=88, temp_c=37.6, bp_systolic=124, bp_diastolic=80)  # fmt: skip
    first = client.post("/api/triage", json=base.model_dump(mode="json")).json()
    hist = client.get("/api/visits/OPD-F28TEST1/history").json()
    assert (len(hist["entries"]), hist["findings"]) == (1, [])

    # /console?load=OPD-F28TEST1&recheck=1 sends the stored form back with re-measured vitals and source "recheck"
    stored = client.get("/api/queue/OPD-F28TEST1/record").json()
    worse = {**stored, "spo2_pct": 91, "pulse_bpm": 112, "source": "recheck"}
    second = client.post("/api/triage", json=worse).json()
    hist = client.get("/api/visits/OPD-F28TEST1/history").json()
    assert [e["source"] for e in hist["entries"]] == ["console", "recheck"]
    assert [f["message"] for f in hist["findings"]] == ["SpO2 96 → 91", "pulse 88 → 112"]
    assert hist["since"] == hist["entries"][0]["at"]
    assert second["level"] == 2  # SpO2 < 92
    assert LANE_RANK[str(_level(client, "OPD-F28TEST1"))] <= LANE_RANK[str(first["level"])]

    # better vitals later: the pipeline says less urgent, the queue keeps the more urgent level
    better = {**stored, "spo2_pct": 98, "pulse_bpm": 84, "source": "recheck"}
    third = client.post("/api/triage", json=better).json()
    assert LANE_RANK[str(third["level"])] > LANE_RANK["2"]
    assert _level(client, "OPD-F28TEST1") == 2

    # one-click escalate is the existing audited action
    out = client.post("/api/queue/OPD-F28TEST1/action",
                      json={"action": "escalate", "reason": "deterioration since 10:12: SpO2 96 → 91", "role": "nurse"})  # fmt: skip
    assert out.json()["level"] == 1
    audit = [e for e in client.get("/api/audit").json()["entries"] if e["action"] == "escalate"]
    assert audit[0]["reason"] == "deterioration since 10:12: SpO2 96 → 91"
    assert client.get("/api/visits/OPD-NOPE/history").status_code == 404


def test_risk_and_band_endpoints(client: TestClient) -> None:
    form = make_record(
        visit_id="OPD-F27TEST1", age_years=70, arrival_mode="ambulance-referred", chief_complaint="weakness"
    )
    client.post("/api/triage", json=form.model_dump(mode="json"))
    assert [b["code"] for b in client.get("/api/quality/OPD-F27TEST1/risk").json()] == [
        "elderly",
        "ambulance",
    ]
    assert client.get("/api/quality/OPD-NOPE/risk").status_code == 404
    bands = client.get("/api/reference/vital-bands", params={"age_years": 0, "age_months": 1}).json()
    assert bands["temp_c"]["normal"] == [36.0, 38.0]
    assert client.get("/api/reference/vital-bands", params={"age_years": 200}).status_code == 422
