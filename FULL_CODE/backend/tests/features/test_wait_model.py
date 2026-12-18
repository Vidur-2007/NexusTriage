"""F34 wait model v2 (owner L2): fallback to v1, v2 predictions, live accuracy, delay reasons."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import Settings, get_settings
from nexus.db.queue import QueueItem
from nexus.db.records import list_records
from nexus.features.l2 import wait_model
from nexus.features.l2.doctor import DoctorConfig
from nexus.features.l2.wait_model import FEATURES, QUANTILES, file_sha256, model_status
from nexus.features.l2.waits import predict_waits
from tests.conftest import make_record

TOOTH = {"chief_complaint": "daant mein dard since 2 days"}
CHEST = {"chief_complaint": "chest pain since morning, sweating", "pulse_bpm": 135.0}
NOW = datetime(2026, 8, 25, 10, 0)


def _tiny_bundle() -> dict[str, Any]:
    rng = np.random.default_rng(0)
    X = pd.DataFrame(rng.random((200, len(FEATURES))) * 10, columns=FEATURES)  # noqa: N806
    y = X["ahead_5"] * 2 + X["ahead_4"]
    models = {
        q: lgb.LGBMRegressor(objective="quantile", alpha=q, n_estimators=5, verbose=-1).fit(X, y)
        for q in QUANTILES
    }
    return {"models": models, "features": FEATURES}


@pytest.fixture
def models_dir(tmp_path: Path) -> tuple[Settings, Path, Path]:
    cfg = get_settings().model_copy(update={"models_dir": tmp_path / "models"})
    (tmp_path / "models").mkdir()
    return cfg, tmp_path / "models" / "wait_model.joblib", tmp_path / "wait_model.json"


def _report(path: Path, winner: str, sha: str) -> None:
    path.write_text(
        json.dumps(
            {
                "winner": winner,
                "model_sha256": sha,
                "v1": {"all": {"mae_min": 23.9}},
                "v2": {"all": {"mae_min": 5.67}},
            }
        )
    )


def test_v1_without_a_model_file_or_report(models_dir: tuple[Settings, Path, Path]) -> None:
    cfg, model, report = models_dir
    assert model_status(cfg, report).version == "v1"
    assert "has not been run" in model_status(cfg, report).reason
    joblib.dump(_tiny_bundle(), model)
    status = model_status(cfg, report)
    assert (status.version, status.reason) == (
        "v1",
        "wait model v2 has no report (backend/reports/wait_model.json)",
    )


def test_v1_when_v2_did_not_win_or_the_report_is_for_another_file(
    models_dir: tuple[Settings, Path, Path],
) -> None:
    cfg, model, report = models_dir
    joblib.dump(_tiny_bundle(), model)
    _report(report, "v1", file_sha256(model))
    assert model_status(cfg, report).version == "v1"
    assert "did not beat" in model_status(cfg, report).reason
    _report(report, "v2", "0" * 64)
    assert model_status(cfg, report).reason == "the report was written for another model file"


def test_v2_when_it_won_for_this_file(models_dir: tuple[Settings, Path, Path]) -> None:
    cfg, model, report = models_dir
    joblib.dump(_tiny_bundle(), model)
    _report(report, "v2", file_sha256(model))
    status = model_status(cfg, report)
    assert (status.version, status.v1_mae, status.v2_mae) == ("v2", 23.9, 5.67)


def _items(levels: list[int | str], status: str = "waiting") -> list[QueueItem]:
    return [
        QueueItem(visit_id=f"V{i}", level=lv, triaged_level=lv, department="", red_flags=[],  # type: ignore[arg-type]
                  arrival_ts=NOW - timedelta(minutes=30 - i), waited_min=30 - i, status=status, overdue=False, lane="main")
        for i, lv in enumerate(levels)
    ]  # fmt: skip


def test_predict_waits_uses_v2_only_when_active(monkeypatch: pytest.MonkeyPatch) -> None:
    cfg = get_settings()
    items = _items([4, 5, 5, 5])
    bundle = _tiny_bundle()
    monkeypatch.setattr(wait_model, "load_bundle", lambda _cfg: bundle)
    monkeypatch.setattr(
        wait_model, "model_status", lambda _cfg: wait_model.ModelStatus(version="v2", reason="test")
    )
    v2 = predict_waits(items, NOW, cfg)
    assert [e.position for e in v2.values()] == [1, 2, 3, 4]
    assert all(e.minutes_p10 <= e.minutes_p50 <= e.minutes_p90 for e in v2.values())
    direct = wait_model.predict_quantiles(
        bundle, wait_model.queue_features(items, NOW, 2, wait_model.arrivals_within(items, NOW), 0)
    )
    expected = np.maximum.accumulate(direct, axis=0)[:, 1]
    p50 = [e.minutes_p50 for e in v2.values()]
    assert p50 == [round(float(x), 1) for x in expected], "the bundle's p50, never below the one ahead"
    assert p50 == sorted(p50)
    forced = predict_waits(items, NOW, cfg, consult=np.array([1.0]))
    assert forced["V0"].minutes_p50 == 0.0, "consult= forces v1 (the backtest)"
    monkeypatch.setattr(
        wait_model, "model_status", lambda _cfg: wait_model.ModelStatus(version="v1", reason="test")
    )
    v1 = predict_waits(items, NOW, cfg)
    assert v1["V0"].minutes_p50 == 0.0
    assert v1 != v2


# --- API: model status, live accuracy, reasons ------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "wm.db")) as c:
        yield c


def _triage(
    client: TestClient, vid: str, minutes_ago: float, source: str | None = None, **fields: Any
) -> None:
    form = make_record(visit_id=vid, arrival_ts=datetime.now() - timedelta(minutes=minutes_ago), **fields)
    body = form.model_dump(mode="json") | ({"source": source} if source else {})
    assert client.post("/api/triage", json=body).status_code == 200


def test_waits_reports_the_model_in_use(client: TestClient) -> None:
    model = client.get("/api/waits").json()["model"]
    assert model["version"] in ("v1", "v2")
    assert model["reason"]


def test_live_accuracy_scores_the_estimate_given_at_triage(client: TestClient) -> None:
    _triage(client, "A", 10, **TOOTH)
    _triage(client, "B", 5, **TOOTH)
    db = client.app.state.db  # type: ignore[attr-defined]
    assert {r.visit_id for r in list_records(db, "wait_check", status="open")} == {"A", "B"}
    _triage(client, "B", 5, source="recheck", **TOOTH)
    assert len(list_records(db, "wait_check", visit_id="B")) == 1, "a re-check keeps the first estimate"
    assert client.get("/api/waits/accuracy").json()["n"] == 0
    client.post("/api/tokens/call-next", json={"room": "Room 1"})
    acc = client.get("/api/waits/accuracy").json()
    assert (acc["n"], acc["open"]) == (1, 1)
    level = next(iter(k for k in acc["by_level"] if k != "all"))
    assert acc["by_level"][level]["n"] == 1
    assert acc["by_level"]["all"]["mae_min"] is not None
    [done] = list_records(db, "wait_check", status="done")
    assert done.visit_id == "A"
    assert done.payload["actual"] >= 0
    from nexus.features.l2.wait_checks import record_estimate
    from nexus.features.l2.waits import WaitEstimate

    est = WaitEstimate(visit_id="B", position=1, ahead={}, minutes_p10=0, minutes_p50=1, minutes_p90=2)
    assert record_estimate(db, "B", "4", est, "v1", datetime.now()) is False, "an open estimate is kept"
    assert record_estimate(db, "B", "4", est, "v1", datetime.now(), reset=True) is True
    assert [r.status for r in list_records(db, "wait_check", visit_id="B")] == ["reset", "open"], (
        "a replay re-run resets"
    )


def test_emergencies_that_jumped_ahead_are_a_reason_and_reach_the_status_page(client: TestClient) -> None:
    _triage(client, "TOOTH", 20, **TOOTH)
    _triage(client, "CHEST", 2, **CHEST)
    reasons = client.get("/api/waits/TOOTH/reasons").json()
    assert {"code": "emergencies_ahead", "n": 1} in [{k: r[k] for k in ("code", "n")} for r in reasons]
    assert [r["code"] for r in client.get("/api/waits/CHEST/reasons").json()] == [], "nothing jumps a Level 2"
    token = next(t["token"] for t in client.get("/api/tokens").json()["tokens"] if t["visit_id"] == "TOOTH")
    status = client.get(f"/api/status/{token}").json()
    assert [r["code"] for r in status["delay_reasons"]] == ["emergencies_ahead"]
    assert "chest" not in json.dumps(status).lower()


def test_room_on_break_and_busier_than_usual(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    from nexus.features.l2 import delays

    now = datetime.now()
    start, end = (
        (now - timedelta(minutes=5)).strftime("%H:%M"),
        (now + timedelta(minutes=10)).strftime("%H:%M"),
    )
    monkeypatch.setattr(
        delays,
        "doctor_config",
        lambda _cfg: DoctorConfig(breaks=[{"room": "Room 2", "start": start, "end": end}]),
    )
    monkeypatch.setattr(delays, "usual_arrivals", lambda _cfg, _w, _h: 1.0)
    for n in range(7):
        _triage(client, f"V{n}", 30 - n, **TOOTH)
    reasons = {r["code"]: r for r in client.get("/api/waits/V6/reasons").json()}
    assert reasons["room_on_break"]["room"] == "Room 2"
    assert reasons["room_on_break"]["simulated"] is True
    assert (reasons["busier_than_usual"]["n"], reasons["busier_than_usual"]["usual"]) == (7, 1.0)
    monkeypatch.setattr(delays, "usual_arrivals", lambda _cfg, _w, _h: 10.0)
    assert "busier_than_usual" not in {r["code"] for r in client.get("/api/waits/V6/reasons").json()}
