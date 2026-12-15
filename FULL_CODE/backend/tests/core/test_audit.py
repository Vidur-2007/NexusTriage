"""Audit hash chain and SQLite storage (owner A): the chain verifies; any tampering breaks it."""

from __future__ import annotations

import itertools
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import delete, select, text

from nexus.audit import GENESIS_HASH, append_entry, canonical_json, compute_hash, entry_of, verify_chain
from nexus.db import Database, open_database
from nexus.db.models import AuditRow


@pytest.fixture
def db(tmp_path: Path) -> Iterator[Database]:
    database = open_database(tmp_path / "audit.db")
    yield database
    database.dispose()


def _append(db: Database, n: int) -> None:
    for i in range(n):
        with db.write_lock, db.sessions() as s, s.begin():
            append_entry(
                s, action="escalate" if i % 2 else "triage", actor_role="nurse", config_hash="cfg123",
                manifest_version="stub", visit_id=f"OPD-AUD{i:05d}", before_level="4", after_level="3",
                reason="बुखार - fever",  # non-ASCII survives canonical JSON
            )  # fmt: skip


def _rows(db: Database) -> list[AuditRow]:
    with db.sessions() as s:
        return list(s.scalars(select(AuditRow).order_by(AuditRow.id)))


def test_wal_mode(db: Database) -> None:
    assert db.journal_mode() == "wal"


def test_empty_chain_is_valid(db: Database) -> None:
    assert verify_chain(_rows(db)) is True


def test_chain_links_and_verifies(db: Database) -> None:
    _append(db, 5)
    rows = _rows(db)
    assert len(rows) == 5
    assert rows[0].prev_hash == GENESIS_HASH
    for prev, row in itertools.pairwise(rows):
        assert row.prev_hash == prev.hash
    assert all(compute_hash(entry_of(r)) == r.hash for r in rows)
    assert verify_chain(rows) is True


def test_canonical_json_is_order_independent() -> None:
    a = {"b": "2", "a": "1", "prev_hash": GENESIS_HASH}
    b = {"prev_hash": GENESIS_HASH, "a": "1", "b": "2"}
    assert canonical_json(a) == canonical_json(b)
    assert compute_hash(a) == compute_hash(b)


@pytest.mark.parametrize(
    ("column", "value"),
    [("reason", "edited"), ("after_level", "5"), ("actor_role", "doctor"), ("ts", "2020-01-01T00:00:00")],
)
def test_editing_a_row_breaks_the_chain(db: Database, column: str, value: str) -> None:
    _append(db, 4)
    with db.engine.begin() as conn:
        conn.execute(text(f"UPDATE audit_log SET {column} = :v WHERE id = 2"), {"v": value})
    assert verify_chain(_rows(db)) is False


def test_rehashing_an_edited_row_still_breaks_the_chain(db: Database) -> None:
    _append(db, 4)
    with db.sessions() as s, s.begin():
        row = s.get(AuditRow, 2)
        assert row is not None
        row.reason = "edited"
        row.hash = compute_hash(entry_of(row))  # attacker recomputes this row's hash...
    assert verify_chain(_rows(db)) is False  # ...but row 3 still points at the old hash


def test_deleting_a_row_breaks_the_chain(db: Database) -> None:
    _append(db, 4)
    with db.sessions() as s, s.begin():
        s.execute(delete(AuditRow).where(AuditRow.id == 2))
    assert verify_chain(_rows(db)) is False


def test_chain_survives_reopening(tmp_path: Path) -> None:
    first = open_database(tmp_path / "re.db")
    _append(first, 2)
    first.dispose()
    second = open_database(tmp_path / "re.db")
    _append(second, 2)
    rows = _rows(second)
    second.dispose()
    assert len(rows) == 4
    assert verify_chain(rows) is True
