"""F13 adaptive follow-up questions, then re-triage (docs/specs/features/01-LAPTOP-1-SPEC.md F13)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import get_settings
from nexus.features.l1.followup import apply_answers, bank, pick_questions, preview
from nexus.pipeline import triage
from tests.conftest import make_record

PREG = {"sex": "F", "pregnant": "Y", "age_years": 26}


@pytest.fixture
def cfg() -> dict[str, Any]:
    followup: dict[str, Any] = get_settings().features["followup"]
    return followup


def _picked(cfg: dict[str, Any], **fields: Any) -> list[str]:
    record = make_record(**fields)
    return [q.id for q in pick_questions(triage(record, explain=False), record, cfg)]


# a form, the question it should raise first
PICKS = [
    ({"chief_complaint": "pet mein gas", "age_years": 58}, "Q.CHEST"),
    ({"chief_complaint": "bukhar hai"}, "Q.FEVER_DAYS"),
    ({"chief_complaint": "fever 4 days"}, "Q.FEVER_SIGNS"),
    ({"chief_complaint": "loose motion", "age_years": 3}, "Q.CHILD_DIARRHOEA"),
    ({"chief_complaint": "sar dard"}, "Q.HEADACHE"),
    ({"chief_complaint": "pregnant, pet dard", **PREG}, "Q.PREGNANCY"),
    ({"chief_complaint": "fell down, leg pain"}, "Q.INJURY"),
    ({"chief_complaint": "kuch ne kaat liya"}, "Q.BITE"),
]  # fmt: skip


def test_bank_is_complete_in_three_languages(cfg: dict[str, Any]) -> None:
    questions = bank(cfg)
    assert len(questions) >= 8
    for q in questions:
        assert all(q.text[lang] for lang in ("en", "hi", "te"))
        assert all(o.none or o.append or o.set for o in q.options)


def test_bank_rejects_unknown_when_keys_and_fields(cfg: dict[str, Any]) -> None:
    q = {"id": "Q.X", "text": {"en": "a", "hi": "b", "te": "c"},
         "options": [{"id": "o", "append": "x", "label": {"en": "a", "hi": "b", "te": "c"}}]}  # fmt: skip
    with pytest.raises(ValueError, match="unknown when"):
        bank({"questions": [{**q, "when": {"colour": "red"}}]})
    with pytest.raises(ValueError, match="unknown form field"):
        bank({"questions": [{**q, "options": [{**q["options"][0], "set": {"shoe_size": 9}}]}]})  # type: ignore[dict-item]
    with pytest.raises(ValueError, match="missing te"):
        bank({"questions": [{**q, "text": {"en": "a", "hi": "b"}}]})


@pytest.mark.parametrize(("fields", "first"), PICKS, ids=[p[1] for p in PICKS])
def test_each_starter_question_is_picked_for_its_case(
    fields: dict[str, Any], first: str, cfg: dict[str, Any]
) -> None:
    assert _picked(cfg, **fields)[0] == first


def test_nothing_is_asked_once_the_flag_is_raised_or_the_case_is_urgent(cfg: dict[str, Any]) -> None:
    assert _picked(cfg, chief_complaint="chest pain") == []  # already RF_CHEST_PAIN_CARDIAC, Level 2
    assert _picked(cfg, chief_complaint="fever 4 days, bleeding gums") == []
    assert _picked(cfg, chief_complaint="loose motion", age_years=30) == []  # adult: no child question
    assert _picked(cfg, chief_complaint="pet dard", sex="M", age_years=30) == []  # no pregnancy question


def test_fever_duration_only_when_missing(cfg: dict[str, Any]) -> None:
    assert "Q.FEVER_DAYS" in _picked(cfg, chief_complaint="bukhar hai")
    assert "Q.FEVER_DAYS" not in _picked(cfg, chief_complaint="bukhar 4 din se")


def test_at_most_max_questions_in_bank_order(cfg: dict[str, Any]) -> None:
    fields = {"chief_complaint": "bukhar hai, sar dard, gir gaya, seene mein jalan", "age_years": 40}
    picked = _picked(cfg, **fields)
    order = [q.id for q in bank(cfg)]
    assert len(picked) == cfg["max_questions"] == 3
    assert picked == sorted(picked, key=order.index)
    assert _picked({**cfg, "max_questions": 1}, **fields) == picked[:1]


def test_apply_answers_appends_phrases_in_bank_order_and_sets_fields(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="fever 4 days.", sex="F", age_years=24, pregnant="unknown")
    updated = apply_answers(
        record, {"Q.FEVER_SIGNS": ["vomiting", "gums"], "Q.PREGNANCY": ["movements"], "Q.HEADACHE": []}, cfg
    )
    assert (
        updated.chief_complaint == "fever 4 days, bleeding gums, vomiting everything, baby movements reduced"
    )
    assert updated.pregnant == "Y"
    assert updated.visit_id == record.visit_id
    assert updated.arrival_ts == record.arrival_ts
    assert record.chief_complaint == "fever 4 days."  # the input is not changed


def test_none_of_these_changes_nothing_and_phrases_are_not_repeated(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="fever 4 days, bleeding gums")
    assert apply_answers(record, {"Q.FEVER_SIGNS": ["none"]}, cfg) == record
    assert apply_answers(record, {"Q.FEVER_SIGNS": ["gums"]}, cfg).chief_complaint == record.chief_complaint
    empty = make_record(chief_complaint=None)
    assert apply_answers(empty, {"Q.BITE": ["snake"]}, cfg).chief_complaint == "snake bite"


def test_apply_answers_rejects_bad_answers(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="kuch ne kaat liya")
    with pytest.raises(ValueError, match="unknown question"):
        apply_answers(record, {"Q.NOPE": ["x"]}, cfg)
    with pytest.raises(ValueError, match="unknown option"):
        apply_answers(record, {"Q.BITE": ["shark"]}, cfg)
    with pytest.raises(ValueError, match="pick one"):
        apply_answers(record, {"Q.BITE": ["snake", "dog"]}, cfg)


def test_answers_raise_the_flag_they_target(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="fever 4 days")
    before = triage(record, explain=False)
    updated = apply_answers(record, {"Q.FEVER_SIGNS": ["gums"]}, cfg)
    after = triage(updated, explain=False)
    out = preview(before, after, updated)
    assert "RF_DENGUE_WARNING" in after.red_flags
    assert out.new_flags == ["RF_DENGUE_WARNING"]
    assert out.changed
    assert out.summary == f"Level {before.level} → Level 2: RF_DENGUE_WARNING"
    assert out.kept_level is None
    assert out.record["chief_complaint"] == "fever 4 days, bleeding gums"


def test_preview_says_no_change_and_which_level_the_queue_keeps(cfg: dict[str, Any]) -> None:
    record = make_record(chief_complaint="kuch ne kaat liya")
    before = triage(record, explain=False)
    updated = apply_answers(record, {"Q.BITE": ["unknown"]}, cfg)
    out = preview(before, triage(updated, explain=False), updated)
    assert not out.changed
    assert out.summary == f"No change: Level {before.level}"
    out = preview(before, triage(updated, explain=False), updated, current_level="2")  # nurse escalated
    assert out.kept_level == "2"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "followup.db")) as c:
        yield c


def test_endpoints_preview_without_queueing_then_apply_is_audited(client: TestClient) -> None:
    form = {**make_record(chief_complaint="fever 4 days").model_dump(mode="json"), "visit_id": "OPD-F13TEST1"}
    first = client.post("/api/triage", json=form).json()
    assert client.post("/api/followup/questions", json={"visit_id": "OPD-NOPE"}).status_code == 404

    qs = client.post("/api/followup/questions", json={"visit_id": "OPD-F13TEST1"}).json()
    assert [q["id"] for q in qs["questions"]] == ["Q.FEVER_SIGNS"]
    assert {"en", "hi", "te"} <= set(qs["questions"][0]["options"][0]["label"])

    bad = client.post(
        "/api/followup/preview", json={"visit_id": "OPD-F13TEST1", "answers": {"Q.FEVER_SIGNS": ["x"]}}
    )
    assert bad.status_code == 422
    body = {"visit_id": "OPD-F13TEST1", "answers": {"Q.FEVER_SIGNS": ["gums"]}}
    pv = client.post("/api/followup/preview", json=body).json()
    assert pv["changed"]
    assert pv["after"]["level"] == 2
    assert pv["before"]["level"] == first["level"]
    assert pv["summary"] == f"Level {first['level']} → Level 2: RF_DENGUE_WARNING"
    queue = client.get("/api/queue").json()
    items = queue["items"] if isinstance(queue, dict) else queue
    assert [i["level"] for i in items if i["visit_id"] == "OPD-F13TEST1"] == [
        first["level"]
    ]  # nothing queued

    used = client.post("/api/triage", json={**pv["record"], "source": "followup"}).json()
    assert used["level"] == 2
    assert used["visit_id"] == "OPD-F13TEST1"
    entries = client.get("/api/audit").json()
    entries = entries["entries"] if isinstance(entries, dict) else entries
    applied = [e for e in entries if e["action"] == "followup_apply"]
    assert len(applied) == 1
    assert applied[0]["visit_id"] == "OPD-F13TEST1"
    assert (applied[0]["before_level"], applied[0]["after_level"]) == (str(first["level"]), "2")
