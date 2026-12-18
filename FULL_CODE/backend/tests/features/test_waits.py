"""F4 predicted wait (owner L2): seeded estimates, called/seen excluded, order follows ``list_queue``."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from nexus.config import Settings
from nexus.contracts import LevelOrAbstain
from nexus.db import Database, open_database
from nexus.db.queue import Actor, QueueItem, apply_action, list_queue, record_triage
from nexus.features.l2.waits import ASSUMES, consult_distribution, predict_waits, wait_config
from nexus.pipeline import triage
from tests.conftest import make_record

NOW = datetime(2026, 8, 25, 10, 0)
NURSE = Actor(role="nurse", config_hash="cfg", manifest_version="stub")


def _item(vid: str, level: LevelOrAbstain, minutes_ago: float, status: str = "waiting") -> QueueItem:
    return QueueItem(
        visit_id=vid, level=level, triaged_level=level, department="", red_flags=[],
        arrival_ts=NOW - timedelta(minutes=minutes_ago), waited_min=minutes_ago, status=status,
        overdue=False, lane="main",
    )  # fmt: skip


def test_constant_consult_gives_exact_two_doctor_waits(base_settings: Settings) -> None:
    items = [_item(f"V{i}", 4, 10 - i) for i in range(5)]
    est = predict_waits(items, NOW, base_settings, consult=np.array([1.0]))
    # two doctors, 1 min each, everyone present: starts 0, 0, 1, 1, 2
    assert [est[f"V{i}"].minutes_p50 for i in range(5)] == [0.0, 0.0, 1.0, 1.0, 2.0]
    assert est["V4"].minutes_p10 == est["V4"].minutes_p90 == 2.0
    assert est["V4"].ahead == {"4": 4}
    assert est["V0"].assumes == ASSUMES


def test_seeded_p50_is_fixed_and_banded(base_settings: Settings) -> None:
    items = [_item("A", 2, 1), _item("B", 3, 30), _item("C", 3, 20), _item("D", 5, 50)]
    pool = np.array([0.5, 1.0, 2.0])
    first = predict_waits(items, NOW, base_settings, consult=pool)
    again = predict_waits(items, NOW, base_settings, consult=pool)
    assert first == again  # seeded (waits.yaml seed)
    d = first["D"]
    assert d.position == 4
    assert d.ahead == {"2": 1, "3": 2}
    assert d.minutes_p10 <= d.minutes_p50 <= d.minutes_p90
    # D waits for the earliest of two doctors after A, B, C: between 0.5 and 3.0 min
    assert 0.5 <= d.minutes_p50 <= 3.0
    assert wait_config(base_settings).draws == 300


def test_called_and_seen_are_excluded_and_called_keeps_a_doctor_busy(base_settings: Settings) -> None:
    items = [_item("C1", 2, 5, "called"), _item("S1", 2, 6, "seen"), _item("W1", 3, 4), _item("W2", 3, 3)]
    est = predict_waits(items, NOW, base_settings, consult=np.array([1.0]))
    assert set(est) == {"W1", "W2"}
    assert est["W1"].position == 1
    assert est["W1"].minutes_p50 == 0.0  # the second doctor is free
    assert 0.0 < est["W2"].minutes_p90 <= 1.0  # waits for the called patient's remaining consult


def test_empty_queue(base_settings: Settings) -> None:
    assert predict_waits([], NOW, base_settings) == {}


def test_consult_distribution_falls_back_without_the_pack(base_settings: Settings, tmp_path: Path) -> None:
    cfg = base_settings.model_copy(update={"data_dir": tmp_path})
    assert consult_distribution(cfg).tolist() == [wait_config(cfg).consult_minutes_fallback]


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = open_database(tmp_path / "waits.db")
    yield database
    database.dispose()


def test_positions_follow_list_queue_order(db: Database, base_settings: Settings) -> None:
    cases = [
        ("Q1", 40, {"chief_complaint": "need medicine refill"}),
        ("Q2", 30, {"chief_complaint": "chest pain since morning, sweating", "pulse_bpm": 130.0}),
        ("Q3", 20, {"chief_complaint": "aankh aayi hai"}),
        ("Q4", 10, {"chief_complaint": "daant mein dard"}),
    ]
    for vid, ago, fields in cases:
        arrival = NOW - timedelta(minutes=ago)
        record_triage(db, triage(make_record(visit_id=vid, arrival_ts=arrival, **fields), explain=False),
                      arrival, NURSE)  # fmt: skip
    queue = list_queue(db, base_settings.policy, NOW)
    est = predict_waits(queue, NOW, base_settings, consult=np.array([1.0]))
    assert [est[i.visit_id].position for i in queue] == [1, 2, 3, 4]
    p50 = [est[i.visit_id].minutes_p50 for i in queue]
    assert p50 == sorted(p50)

    apply_action(db, queue[0].visit_id, "remeasure", None, "", NURSE, base_settings)
    queue = list_queue(db, base_settings.policy, NOW)
    est = predict_waits(queue, NOW, base_settings, consult=np.array([1.0]))
    assert [est[i.visit_id].position for i in queue] == [1, 2, 3, 4]  # only called/seen drop out
