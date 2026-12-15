"""Queue and override policy (owner A): a nurse can only make a case more urgent; de-escalation needs
role=doctor and a reason; every action is stored and audited."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from nexus.audit import verify_chain
from nexus.config import Settings
from nexus.db import Database, open_database
from nexus.db.models import ActionRow, AuditRow
from nexus.db.queue import Actor, QueueError, apply_action, check_level_change, list_queue, record_triage
from nexus.pipeline import triage
from tests.conftest import make_record

NURSE = Actor(role="nurse", config_hash="cfg", manifest_version="stub")
DOCTOR = Actor(role="doctor", config_hash="cfg", manifest_version="stub")
NOW = datetime(2026, 8, 25, 10, 0)


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = open_database(tmp_path / "queue.db")
    yield database
    database.dispose()


def _queue(db: Database, visit_id: str, minutes_ago: float = 0, **fields: object) -> str:
    arrival = NOW - timedelta(minutes=minutes_ago)
    result = triage(make_record(visit_id=visit_id, arrival_ts=arrival, **fields), explain=False)
    record_triage(db, result, arrival, NURSE)
    return str(result.level)


@pytest.mark.parametrize(
    ("before", "after", "action", "role", "reason", "status"),
    [
        ("4", "4", "override", "doctor", "x", 422),  # no change
        ("3", "4", "escalate", "doctor", "x", 422),  # escalate cannot de-escalate
        ("3", "4", "override", "nurse", "looks fine", 403),  # nurse cannot de-escalate
        ("2", "5", "override", "nurse", "", 403),
        ("3", "4", "override", "doctor", "", 403),  # doctor needs a reason
        ("3", "4", "override", "doctor", "   ", 403),
        ("1", "ABSTAIN", "override", "doctor", "", 403),  # ABSTAIN is less urgent than 1
        ("4", "2", "override", "nurse", "", 422),  # overrides always need a reason
    ],
)
def test_policy_rejects(
    base_settings: Settings, before: str, after: str, action: str, role: str, reason: str, status: int
) -> None:
    with pytest.raises(QueueError) as err:
        check_level_change(before, after, action, role, reason, base_settings.policy)  # type: ignore[arg-type]
    assert err.value.status == status


@pytest.mark.parametrize(
    ("before", "after", "action", "role", "reason"),
    [
        ("4", "3", "escalate", "nurse", ""),  # anyone may make it more urgent
        ("ABSTAIN", "1", "escalate", "nurse", ""),
        ("4", "2", "override", "nurse", "SpO2 dropped on re-check"),
        ("3", "5", "override", "doctor", "seen: minor"),  # doctor + reason may de-escalate
        ("2", "ABSTAIN", "override", "doctor", "form is wrong, re-assess"),
    ],
)
def test_policy_allows(
    base_settings: Settings, before: str, after: str, action: str, role: str, reason: str
) -> None:
    check_level_change(before, after, action, role, reason, base_settings.policy)  # type: ignore[arg-type]


def test_queue_order_lanes_then_overdue_then_arrival(db: Database, base_settings: Settings) -> None:
    _queue(db, "OPD-Q0000001", minutes_ago=5)  # healthy adult: level 3-5
    _queue(db, "OPD-Q0000002", minutes_ago=1, spo2_pct=85, bp_systolic=70, bp_diastolic=40)  # L1
    _queue(db, "OPD-Q0000003", minutes_ago=2, chief_complaint="OPD", bp_systolic=None, bp_diastolic=None,
           pulse_bpm=None, temp_c=None, spo2_pct=None)  # fmt: skip  # ABSTAIN
    items = list_queue(db, base_settings.policy, NOW)
    assert [i.visit_id for i in items] == ["OPD-Q0000002", "OPD-Q0000003", "OPD-Q0000001"]
    assert items[0].level == 1
    assert items[1].lane == "nurse_now"
    assert items[1].department == ""
    assert items[2].waited_min == 5.0


def test_overdue_flag(db: Database, base_settings: Settings) -> None:
    _queue(db, "OPD-Q0000004", minutes_ago=10, spo2_pct=85, bp_systolic=70, bp_diastolic=40)
    item = list_queue(db, base_settings.policy, NOW)[0]
    assert item.level == 1
    assert item.overdue is True  # level-1 target is 1 minute


def test_escalate_moves_one_level_and_audits(db: Database, base_settings: Settings) -> None:
    level = _queue(db, "OPD-Q0000005")
    assert level in ("3", "4", "5")
    row = apply_action(db, "OPD-Q0000005", "escalate", None, "", NURSE, base_settings)
    assert row.level == str(int(level) - 1)
    assert row.triaged_level == level
    assert row.status == "escalated"
    with db.sessions() as s:
        actions = list(s.scalars(select(ActionRow)))
        audit = list(s.scalars(select(AuditRow).order_by(AuditRow.id)))
    assert [(a.action, a.before_level, a.after_level) for a in actions] == [("escalate", level, row.level)]
    assert [a.action for a in audit] == ["triage", "escalate"]
    assert verify_chain(audit)


def test_escalate_to_level_2_sends_to_emergency(db: Database, base_settings: Settings) -> None:
    _queue(db, "OPD-Q0000006")
    row = apply_action(db, "OPD-Q0000006", "override", 2, "looks unwell", NURSE, base_settings)
    assert row.department == base_settings.departments.emergency_department


def test_rejected_action_changes_nothing(db: Database, base_settings: Settings) -> None:
    _queue(db, "OPD-Q0000007", spo2_pct=85, bp_systolic=70, bp_diastolic=40)
    with pytest.raises(QueueError) as err:
        apply_action(db, "OPD-Q0000007", "override", 4, "seems ok", NURSE, base_settings)
    assert err.value.status == 403
    with db.sessions() as s:
        assert list(s.scalars(select(ActionRow))) == []
        assert [a.action for a in s.scalars(select(AuditRow))] == ["triage"]
    assert list_queue(db, base_settings.policy, NOW)[0].level == 1


def test_doctor_deescalation_with_reason(db: Database, base_settings: Settings) -> None:
    _queue(db, "OPD-Q0000008", spo2_pct=85, bp_systolic=70, bp_diastolic=40)
    row = apply_action(
        db, "OPD-Q0000008", "override", 4, "probe artefact; re-measured 98%", DOCTOR, base_settings
    )
    assert (row.level, row.status) == ("4", "overridden")
    assert row.department != base_settings.departments.emergency_department


def test_accept_and_remeasure_keep_the_level(db: Database, base_settings: Settings) -> None:
    level = _queue(db, "OPD-Q0000009")
    assert apply_action(db, "OPD-Q0000009", "accept", None, "", NURSE, base_settings).level == level
    assert apply_action(db, "OPD-Q0000009", "remeasure", None, "", NURSE, base_settings).status == "remeasure"


def test_unknown_visit_and_override_without_level(db: Database, base_settings: Settings) -> None:
    with pytest.raises(QueueError) as missing:
        apply_action(db, "OPD-NOPE0000", "accept", None, "", NURSE, base_settings)
    assert missing.value.status == 404
    _queue(db, "OPD-Q0000010")
    with pytest.raises(QueueError) as no_level:
        apply_action(db, "OPD-Q0000010", "override", None, "x", DOCTOR, base_settings)
    assert no_level.value.status == 422


def test_retriage_refreshes_the_item(db: Database, base_settings: Settings) -> None:
    _queue(db, "OPD-Q0000011")
    _queue(db, "OPD-Q0000011", spo2_pct=85, bp_systolic=70, bp_diastolic=40)
    items = list_queue(db, base_settings.policy, NOW)
    assert len(items) == 1
    assert items[0].level == 1
