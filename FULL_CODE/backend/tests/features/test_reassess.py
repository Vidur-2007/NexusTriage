"""F5 reassessment reminders (owner L2): due at the primer target, repeats, Level 5 courtesy, unattended,
and a re-check (``triage_history`` source "recheck" or a ``remeasure`` action) clears the due state."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import text

from nexus.config import Settings
from nexus.contracts import LevelOrAbstain
from nexus.db import Database, open_database
from nexus.db.queue import Actor, QueueItem, apply_action, list_queue, record_triage
from nexus.features.l2.reassess import (
    Checks,
    DueRecheck,
    compliance,
    compliance_from_checks,
    due_from_checks,
    due_rechecks,
)
from nexus.pipeline import triage
from tests.conftest import make_record

NOW = datetime(2026, 8, 25, 11, 0)
NURSE = Actor(role="nurse", config_hash="cfg", manifest_version="stub")


def _item(vid: str, level: LevelOrAbstain, waited: float, status: str = "waiting") -> QueueItem:
    return QueueItem(
        visit_id=vid, level=level, triaged_level=level, department="", red_flags=[],
        arrival_ts=NOW - timedelta(minutes=waited), waited_min=waited, status=status, overdue=False,
        lane="main",
    )  # fmt: skip


def _ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def _due(items: list[QueueItem], cfg: Settings, checks: Checks | None = None) -> dict[str, DueRecheck]:
    return {d.visit_id: d for d in due_from_checks(items, NOW, cfg, checks or Checks())}


def test_due_at_the_primer_target(base_settings: Settings) -> None:
    due = _due(
        [_item("L3a", 3, 59), _item("L3b", 3, 64), _item("L2", 2, 16), _item("L4", 4, 100)], base_settings
    )
    assert set(due) == {"L3b", "L2"}
    d = due_from_checks([_item("L3b", 3, 64)], NOW, base_settings, Checks())[0]
    assert d.reason == "Waited 64 min, Level 3 target is 60 min (primer Section 2)"
    assert d.kind == "first"
    assert d.due_since_min == pytest.approx(4.0)


def test_abstain_reason_names_the_nurse_now_lane(base_settings: Settings) -> None:
    d = due_from_checks([_item("AB", "ABSTAIN", 7)], NOW, base_settings, Checks())[0]
    assert d.reason == "Waited 7 min, nurse-now (ABSTAIN) target is 5 min (team-chosen)"


def test_level_1_and_called_or_seen_get_no_reminder(base_settings: Settings) -> None:
    items = [_item("L1", 1, 30), _item("C", 3, 90, "called"), _item("S", 3, 90, "seen")]
    assert _due(items, base_settings) == {}


def test_repeat_timing_after_a_recheck(base_settings: Settings) -> None:
    item = _item("L3", 3, 100)  # first due at 60 min waited, i.e. 40 min ago
    recent = Checks()
    recent.rechecks["L3"].append(_ago(25))  # re-checked 15 min after it fell due; next due in 5 min
    assert _due([item], base_settings, recent) == {}
    older = Checks()
    older.rechecks["L3"].append(_ago(35))  # next due 30 min after it: 5 min ago
    assert _due([item], base_settings, older)["L3"].due_since_min == pytest.approx(5.0)


def test_repeat_falls_due_and_says_so(base_settings: Settings) -> None:
    checks = Checks()
    checks.rechecks["L3"].append(_ago(45))
    d = due_from_checks([_item("L3", 3, 100)], NOW, base_settings, checks)[0]
    assert d.kind == "repeat"
    assert d.due_since_min == pytest.approx(15.0)  # 45 - 30
    assert "re-checks every 30 min" in d.reason
    assert d.unattended is False


def test_early_recheck_pushes_the_first_reminder(base_settings: Settings) -> None:
    checks = Checks()
    checks.rechecks["L3"].append(_ago(70 - 50))  # re-checked at 50 min waited; arrival 70 min ago
    assert _due([_item("L3", 3, 70)], base_settings, checks) == {}  # next due at 80 min waited


def test_level5_courtesy_check(base_settings: Settings) -> None:
    assert _due([_item("L5", 5, 179)], base_settings) == {}
    d = due_from_checks([_item("L5", 5, 185)], NOW, base_settings, Checks())[0]
    assert d.kind == "courtesy"
    assert d.reason.startswith("Waited 185 min; Level 5 courtesy check after 180 min")


def test_unattended_rule(base_settings: Settings) -> None:
    items = [_item("A", 3, 121), _item("B", 3, 119), _item("C", 3, 125)]
    checks = Checks()
    checks.actions["C"].append(_ago(100))  # an accept: some staff action happened
    due = {d.visit_id: d.unattended for d in due_from_checks(items, NOW, base_settings, checks)}
    assert due == {"A": True, "B": False, "C": False}


def test_compliance_counts_rechecks_within_repeat(base_settings: Settings) -> None:
    items = [_item("ok", 3, 100), _item("late", 3, 100), _item("open", 3, 65), _item("other_day", 3, 100)]
    items[3] = items[3].model_copy(update={"arrival_ts": NOW - timedelta(days=1, minutes=100)})
    checks = Checks()
    checks.rechecks["ok"].append(_ago(30))  # due 40 min ago, done 10 min later (within 30)
    checks.rechecks["late"].append(_ago(1))  # done 39 min after due
    res = compliance_from_checks(items, NOW.date(), NOW, base_settings, checks)
    # ok: met in time; its repeat is due at -0 min (now) and still open. late: missed. open: within window.
    assert (res.due, res.done_in_time) == (2, 1)
    assert res.share == 0.5
    assert res.by_level["3"].due == 2


# --- with the database: a re-check row or a remeasure action clears the due state ---------------------


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = open_database(tmp_path / "reassess.db")
    with database.engine.begin() as conn:  # the scaffold's table (create_all makes it once merged)
        conn.execute(
            text(
                "CREATE TABLE IF NOT EXISTS triage_history (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "visit_id VARCHAR(64), result_json TEXT, created_at DATETIME, source VARCHAR(16))"
            )
        )
    yield database
    database.dispose()


def _queue(db: Database, vid: str, minutes_ago: float) -> None:
    arrival = _ago(minutes_ago)
    result = triage(
        make_record(visit_id=vid, arrival_ts=arrival, complaint_text="daant mein dard"), explain=False
    )
    record_triage(db, result, arrival, NURSE)


def test_recheck_in_triage_history_clears_due(db: Database, base_settings: Settings) -> None:
    _queue(db, "V1", 200)  # well past any level's first due
    queue = list_queue(db, base_settings.policy, NOW)
    assert [d.visit_id for d in due_rechecks(db, queue, NOW, base_settings)] == ["V1"]
    with db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO triage_history (visit_id, result_json, created_at, source) VALUES (:v, '{}', :t, :s)"
            ),
            {"v": "V1", "t": _ago(2).isoformat(sep=" "), "s": "recheck"},
        )
    assert due_rechecks(db, queue, NOW, base_settings) == []


def test_console_triage_row_is_not_a_recheck(db: Database, base_settings: Settings) -> None:
    _queue(db, "V1", 200)
    with db.engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO triage_history (visit_id, result_json, created_at, source) VALUES (:v, '{}', :t, :s)"
            ),
            {"v": "V1", "t": _ago(2).isoformat(sep=" "), "s": "console"},
        )
    queue = list_queue(db, base_settings.policy, NOW)
    assert [d.visit_id for d in due_rechecks(db, queue, NOW, base_settings)] == ["V1"]


def test_remeasure_action_clears_due_with_time_mapping(db: Database, base_settings: Settings) -> None:
    _queue(db, "V1", 200)
    apply_action(db, "V1", "remeasure", None, "", NURSE, base_settings)  # stamped on the wall clock
    queue = list_queue(db, base_settings.policy, NOW)
    wall = datetime.now()

    def to_queue(ts: datetime) -> datetime:  # replay clock: wall "now" is queue NOW, 1x speed
        return NOW - (wall - ts)

    assert due_rechecks(db, queue, NOW, base_settings, to_queue) == []
    # without the mapping the wall-clock action lands months after NOW and does not count
    assert [d.visit_id for d in due_rechecks(db, queue, NOW, base_settings)] == ["V1"]
    res = compliance(db, date(2026, 8, 25), NOW, base_settings, to_queue)
    assert res.due == 1
