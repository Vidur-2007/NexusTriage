"""F24 monitoring (PSI, statuses, file check) and F15 staff-vs-AI disagreement."""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

import pandas as pd
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import Settings, get_settings
from nexus.db.models import ActionRow, TriageHistoryRow
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.monitor import compare, psi, reference, statistics
from nexus.features.l3.opsdata import load_visits

MCFG = {"psi_watch": 0.1, "psi_drift": 0.25, "abstain_band": 0.05, "min_live": 30}


def test_psi_is_zero_for_the_same_mix_and_grows_with_the_shift() -> None:
    ref = {"en": 0.5, "hinglish": 0.4, "te-latn": 0.1}
    assert psi(ref, ref) == 0
    small = psi(ref, {"en": 0.48, "hinglish": 0.42, "te-latn": 0.1})
    big = psi(ref, {"en": 0.2, "hinglish": 0.2, "te-latn": 0.6})
    assert 0 < small < 0.1 < 0.25 < big
    assert psi({"a": 1.0}, {"a": 0.5, "b": 0.5}) > 0.25  # a new category counts (floored, not infinite)


def test_statuses_too_few_and_abstain_band() -> None:
    ref = {"level": {"4": 0.8, "ABSTAIN": 0.1, "2": 0.1}, "language": {"en": 0.5, "hinglish": 0.5}}
    same = compare(ref, ref, 200, MCFG)
    assert same[2] == "ok"
    assert {s.status for s in same[0]} == {"ok"}
    shifted = {
        "level": {"4": 0.6, "ABSTAIN": 0.3, "2": 0.1},
        "language": {"en": 0.1, "hinglish": 0.2, "te-latn": 0.7},
    }
    stats, abstain, overall = compare(ref, shifted, 200, MCFG)
    lang = next(s for s in stats if s.key == "language")
    assert lang.status == "drift"
    assert lang.line == "Language mix shifted: te-latn 70% vs 0% in holdout"
    assert abstain["status"] == "drift"  # 30% vs 10% is outside 2 x 0.05
    assert overall == "drift"
    assert compare(ref, shifted, 10, MCFG)[2] == "too_few"


def test_a_holdout_sample_stays_green(real_data: Path) -> None:
    cfg = get_settings()
    mcfg = feature_cfg(cfg, "monitor")
    v = load_visits(cfg, "2026-08-26").sample(200, random_state=1)
    live = statistics(v, mcfg, feature_cfg(cfg, "ops")["age_bands"])
    stats, abstain, overall = compare(reference(cfg)["stats"], live, len(v), mcfg)
    assert overall == "ok", [(s.key, s.psi) for s in stats if s.status != "ok"]
    assert abstain["status"] == "ok"


@pytest.fixture
def app(synthetic_env: Settings, tmp_path: Path) -> Iterator[FastAPI]:
    app = create_app(db_path=tmp_path / "monitor.db")
    with TestClient(app):
        yield app


def test_an_unusual_file_turns_inputs_amber_or_red(
    app: FastAPI, synthetic_data_dir: Path, synthetic_env: Settings
) -> None:
    pack = pd.read_csv(synthetic_data_dir / synthetic_env.paths.files["intake_train"]).head(60).copy()
    pack["arrival_mode"] = "ambulance-referred"
    for col in ("bp_systolic", "bp_diastolic", "pulse_bpm", "spo2_pct"):
        pack[col] = None
    buf = io.BytesIO(pack.to_csv(index=False).encode())
    res = TestClient(app).post("/api/monitor/file", files={"file": ("odd.csv", buf, "text/csv")})
    assert res.status_code == 200, res.text
    body = res.json()
    by_key = {s["key"]: s for s in body["stats"]}
    assert by_key["arrival_mode"]["status"] in ("watch", "drift")
    assert by_key["missing_spo2_pct"]["status"] == "drift"
    assert body["overall"] == "drift"
    assert body["live_label"] == "file odd.csv"
    empty = TestClient(app).get("/api/monitor").json()
    assert empty["live_n"] == 0
    assert empty["overall"] == "too_few"


def _act(s, vid: str, action: str, role: str, before: str, after: str, reason: str = "") -> None:  # type: ignore[no-untyped-def]
    s.add(ActionRow(visit_id=vid, action=action, actor_role=role, before_level=before, after_level=after,
                    reason=reason, ts=datetime(2026, 12, 18, 10, 0)))  # fmt: skip


def test_disagreement_matrix_roles_reasons(app: FastAPI) -> None:
    db = app.state.db
    with db.write_lock, db.sessions() as s, s.begin():
        for vid, lvl in (("A", "4"), ("B", "4"), ("C", "3"), ("D", "ABSTAIN"), ("E", "2")):
            s.add(
                TriageHistoryRow(
                    visit_id=vid,
                    result_json=json.dumps({"level": lvl}),
                    created_at=datetime(2026, 12, 18, 9),
                    source="console",
                )
            )
        _act(s, "A", "accept", "nurse", "4", "4")
        _act(s, "B", "escalate", "nurse", "4", "2", "Looks pale, sweating!!")
        _act(s, "C", "override", "doctor", "3", "4", "looks pale sweating")
        _act(s, "D", "escalate", "nurse", "ABSTAIN", "1", "")
        _act(s, "E", "override", "doctor", "2", "3", "known patient, stable")
        _act(s, "E", "override", "doctor", "3", "2", "on second look")  # back to the suggestion: agrees
        s.add(
            ActionRow(
                visit_id="F",
                action="remeasure",
                actor_role="nurse",
                before_level="4",
                after_level="4",
                reason="",
                ts=datetime(2026, 12, 18, 10),
            )
        )
    body = TestClient(app).get("/api/monitor/disagreement").json()
    assert body["visits"] == 5
    assert body["accepted"] == 1
    assert body["agreed"] == 2
    assert body["agreement_rate"] == 0.4
    assert body["matrix"]["4"]["2"] == 1
    assert body["matrix"]["3"]["4"] == 1
    assert body["matrix"]["ABSTAIN"]["1"] == 1
    assert body["matrix"]["2"]["2"] == 1
    roles = {r["role"]: r for r in body["by_role"]}
    assert roles["nurse"]["visits"] == 3
    assert roles["doctor"]["rate"] == 0.5
    assert body["top_reasons"][0] == {"text": "looks pale sweating", "count": 2}
    dirs = {d["visit_id"]: d["direction"] for d in body["disagreements"]}
    assert dirs == {"B": "up", "C": "down", "D": "up"}
    assert body["simulated"] is False
    assert TestClient(app).get("/api/monitor/disagreement?date=2026-01-01").json()["visits"] == 0
