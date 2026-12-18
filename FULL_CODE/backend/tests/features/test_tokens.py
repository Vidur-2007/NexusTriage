"""F6 tokens (owner L2): numbering from the pack and for live visits, call-next order, a display payload
with no clinical fields."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest

from nexus.config import Settings, get_settings
from nexus.contracts import LevelOrAbstain
from nexus.db import Database, open_database
from nexus.db.queue import Actor, QueueItem, list_queue, record_triage
from nexus.features.l2.tokens import Call, DisplayPayload, build_display, pick_next, token_for
from nexus.pipeline import triage
from tests.conftest import make_record

NOW = datetime(2026, 8, 25, 10, 0)
NURSE = Actor(role="nurse", config_hash="cfg", manifest_version="stub")


def _item(vid: str, level: LevelOrAbstain, minutes_ago: float, status: str = "waiting") -> QueueItem:
    return QueueItem(
        visit_id=vid, level=level, triaged_level=level, department="Cardiology", red_flags=["RF_CHEST_PAIN"],
        arrival_ts=NOW - timedelta(minutes=minutes_ago), waited_min=minutes_ago, status=status, overdue=False,
        lane="main",
    )  # fmt: skip


@pytest.mark.usefixtures("synthetic_env")
def test_pack_visit_keeps_its_token_and_live_visits_go_above(synthetic_data_dir: Path) -> None:
    cfg = get_settings()
    log = pd.read_csv(synthetic_data_dir / "arrival_log.csv", dtype={"visit_id": str})
    row = log.iloc[5]
    day = date.fromisoformat(str(row["opd_date"]))
    assert token_for(str(row["visit_id"]), day, cfg, issued=[]) == int(row["token_no"])
    pack_max = int(log.loc[log["opd_date"] == row["opd_date"], "token_no"].max())
    assert token_for("LIVE-1", day, cfg, issued=[1, 2]) == pack_max + 1
    assert token_for("LIVE-2", day, cfg, issued=[pack_max + 1]) == pack_max + 2


def test_live_visit_on_a_day_outside_the_pack(base_settings: Settings, tmp_path: Path) -> None:
    cfg = base_settings.model_copy(update={"data_dir": tmp_path})  # no pack at all
    today = date(2026, 12, 18)
    assert token_for("LIVE-1", today, cfg, issued=[]) == 1
    assert token_for("LIVE-2", today, cfg, issued=[1, 2, 7]) == 8


def test_pick_next_skips_called_and_seen() -> None:
    items = [_item("A", 2, 5, "called"), _item("B", 3, 30, "seen"), _item("C", 4, 50)]
    nxt = pick_next(items)
    assert nxt is not None
    assert nxt.visit_id == "C"
    assert pick_next([_item("A", 2, 5, "called")]) is None


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = open_database(tmp_path / "tokens.db")
    yield database
    database.dispose()


def test_call_next_takes_a_level_2_over_an_earlier_level_4(db: Database, base_settings: Settings) -> None:
    early = NOW - timedelta(minutes=40)
    later = NOW - timedelta(minutes=2)
    l4 = triage(
        make_record(visit_id="EARLY-L4", arrival_ts=early, chief_complaint="daant mein dard"), explain=False
    )
    l2 = triage(
        make_record(
            visit_id="LATE-L2",
            arrival_ts=later,
            chief_complaint="chest pain since morning, sweating",
            pulse_bpm=135.0,
        ),
        explain=False,
    )
    assert str(l2.level) in ("1", "2")
    assert str(l4.level) in ("4", "5")
    record_triage(db, l4, early, NURSE)
    record_triage(db, l2, later, NURSE)
    nxt = pick_next(list_queue(db, base_settings.policy, NOW))
    assert nxt is not None
    assert nxt.visit_id == "LATE-L2"


CLINICAL = {
    "level",
    "triaged_level",
    "department",
    "red_flags",
    "complaint",
    "complaint_text",
    "chief_complaint",
    "visit_id",
    "flags",
}


def test_display_payload_has_no_clinical_fields(base_settings: Settings) -> None:
    items = [_item("A", 2, 5), _item("B", 4, 30), _item("C", 5, 50, "called"), _item("D", 3, 9)]
    tokens = {"A": 12, "B": 4, "C": 2, "D": 15}
    calls = [
        Call(token=1, room="Room 1", called_at=NOW - timedelta(minutes=9)),
        Call(token=2, room="Room 1", called_at=NOW - timedelta(minutes=1)),
        Call(token=3, room="Room 2", called_at=NOW - timedelta(minutes=4)),
    ]
    payload = build_display(items, tokens, calls, {"A": 1.0, "B": 3.0, "D": 2.0}, NOW, base_settings)
    assert [(c.token, c.room) for c in payload.now_calling] == [(2, "Room 1"), (3, "Room 2")]
    assert payload.next_tokens == [12, 4, 15]  # queue order, called patient left out
    assert payload.waiting == 3
    assert payload.typical_wait_min == 2.0

    def keys(obj: object) -> set[str]:
        if isinstance(obj, dict):
            return set(obj) | {k for v in obj.values() for k in keys(v)}
        if isinstance(obj, list):
            return {k for v in obj for k in keys(v)}
        return set()

    dumped = payload.model_dump(mode="json")
    assert not keys(dumped) & CLINICAL
    text = payload.model_dump_json()
    assert "Cardiology" not in text
    assert "RF_" not in text
    assert set(DisplayPayload.model_fields) == {
        "now_calling", "next_tokens", "waiting", "typical_wait_min", "missed", "rotate_languages_s", "announce",
        "updated_at",
    }  # fmt: skip
