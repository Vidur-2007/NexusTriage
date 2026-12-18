"""F13 adaptive follow-up questions, then re-triage (docs/specs/features/01-LAPTOP-1-SPEC.md F13).

``pick_questions(result, record, cfg)`` picks at most ``max_questions`` questions from the bank in
``config/features/followup.yaml``, in bank order, whose ``when`` block holds for this triage (complaint
category, weak lexicon hits, fever without a duration, age, level, words in the complaint, flags not yet
raised, sex/pregnancy). ``apply_answers(record, answers, cfg)`` turns the nurse's answers into a changed
``IntakeRecord``: each ticked option appends a phrase the lexicon already reads to the complaint and/or
changes a form field. Nothing here decides a level: the changed form goes through the normal pipeline
(``POST /api/whatif`` for the preview, ``POST /api/triage`` with ``source=followup`` to use it), and the
queue's re-triage rule still keeps the more urgent of the new and the current level.
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from nexus.contracts import IntakeRecord, TriageResult
from nexus.decide import URGENCY_ORDER

Answers = dict[str, list[str]]
WHEN_KEYS = {
    "complaint_category", "candidate_flag", "fever_days_missing_with_fever", "fever", "age_below", "level_in",
    "words_any", "not_flag", "sex", "pregnant", "any",
}  # fmt: skip
LANGS = ("en", "hi", "te")


class FollowupOption(BaseModel):
    id: str
    label: dict[str, str] = Field(description="en/hi/te")
    none: bool = Field(default=False, description="'None of these' / 'Not sure': changes nothing")
    append: str | None = Field(
        default=None, description="phrase added to the complaint (the lexicon reads it)"
    )
    set: dict[str, Any] = Field(default={}, description="form fields changed by this answer")


class FollowupQuestion(BaseModel):
    id: str
    text: dict[str, str] = Field(description="en/hi/te")
    multi: bool = Field(default=False, description="a checklist: several options may be ticked")
    options: list[FollowupOption]


class QuestionSet(BaseModel):
    visit_id: str
    questions: list[FollowupQuestion]


class FollowupPreview(BaseModel):
    visit_id: str
    before: TriageResult
    after: TriageResult
    changed: bool = Field(description="level, department or red flags differ")
    summary: str = Field(description='e.g. "Level 3 → Level 2: RF_DENGUE_WARNING"')
    new_flags: list[str]
    kept_level: str | None = Field(
        default=None, description="the queue keeps this more urgent current level if the update is used"
    )
    record: dict[str, Any] = Field(description="the updated form, ready for POST /api/triage")


def bank(cfg: dict[str, Any]) -> list[FollowupQuestion]:
    """The question bank, validated (unknown ``when`` keys or a missing language raise ValueError)."""
    out = []
    for q in cfg.get("questions", []):
        _check_when(q.get("when", {}), q["id"])
        question = FollowupQuestion.model_validate({k: v for k, v in q.items() if k != "when"})
        for item in (question.text, *(o.label for o in question.options)):
            missing = [lang for lang in LANGS if not item.get(lang)]
            if missing:
                raise ValueError(f"{question.id}: missing {', '.join(missing)} text")
        for o in question.options:
            if not o.none and not o.append and not o.set:
                raise ValueError(f"{question.id}/{o.id}: an option needs an append phrase or a field change")
            unknown = set(o.set) - set(IntakeRecord.model_fields)
            if unknown:
                raise ValueError(f"{question.id}/{o.id}: unknown form field(s) {sorted(unknown)}")
        out.append(question)
    return out


def _check_when(when: dict[str, Any], qid: str) -> None:
    unknown = set(when) - WHEN_KEYS
    if unknown:
        raise ValueError(f"{qid}: unknown when key(s) {sorted(unknown)}")
    for sub in when.get("any", []):
        _check_when(sub, qid)


def _as_list(value: Any) -> list[str]:
    return [str(v) for v in value] if isinstance(value, list) else [str(value)]


def _has_word(text: str, words: list[str]) -> bool:
    return any(re.search(rf"(?<!\w){re.escape(w.lower())}(?!\w)", text) for w in words)


def _holds(when: dict[str, Any], result: TriageResult, record: IntakeRecord, cfg: dict[str, Any]) -> bool:
    text = (record.chief_complaint or "").lower()
    flags = set(result.red_flags) | {h.code for h in result.text.flags}
    has_fever = result.text.fever_days is not None or _has_word(text, list(cfg.get("fever_words", [])))
    checks = {
        "complaint_category": lambda v: result.text.complaint_category in _as_list(v),
        "candidate_flag": lambda v: bool({h.code for h in result.text.candidate_flags} & set(_as_list(v))),
        "fever_days_missing_with_fever": lambda v: bool(v) == (has_fever and result.text.fever_days is None),
        "fever": lambda v: bool(v) == has_fever,
        "age_below": lambda v: record.age < float(v),
        "level_in": lambda v: str(result.level) in _as_list(v),
        "words_any": lambda v: _has_word(text, _as_list(v)),
        "not_flag": lambda v: not flags & set(_as_list(v)),
        "sex": lambda v: record.sex in _as_list(v),
        "pregnant": lambda v: (record.pregnant or "") in _as_list(v),
        "any": lambda v: any(_holds(sub, result, record, cfg) for sub in v),
    }
    return all(checks[key](value) for key, value in when.items())


def pick_questions(result: TriageResult, record: IntakeRecord, cfg: dict[str, Any]) -> list[FollowupQuestion]:
    """The questions worth asking for this visit: bank order, at most ``max_questions``."""
    whens = {q["id"]: q.get("when", {}) for q in cfg.get("questions", [])}
    picked = [q for q in bank(cfg) if _holds(whens[q.id], result, record, cfg)]
    return picked[: int(cfg.get("max_questions", 3))]


def apply_answers(record: IntakeRecord, answers: Answers, cfg: dict[str, Any]) -> IntakeRecord:
    """The form with the answers applied: phrases appended to the complaint (bank order), fields set.

    ``answers`` maps a question id to the ticked option ids. Unknown ids, or several options on a
    single-choice question, raise ValueError.
    """
    questions = {q.id: q for q in bank(cfg)}
    unknown = sorted(set(answers) - set(questions))
    if unknown:
        raise ValueError(f"unknown question(s): {', '.join(unknown)}")
    phrases: list[str] = []
    changes: dict[str, Any] = {}
    for qid, question in questions.items():
        ticked = answers.get(qid, [])
        options = {o.id: o for o in question.options}
        bad = sorted(set(ticked) - set(options))
        if bad:
            raise ValueError(f"{qid}: unknown option(s): {', '.join(bad)}")
        if len(set(ticked)) > 1 and not question.multi:
            raise ValueError(f"{qid}: pick one option")
        for o in question.options:  # bank order, whatever order the answers came in
            if o.id in ticked and not o.none:
                if o.append:
                    phrases.append(o.append)
                changes.update(o.set)
    complaint = (record.chief_complaint or "").strip()
    new = [p for p in dict.fromkeys(phrases) if p.lower() not in complaint.lower()]
    if new:
        base = complaint.rstrip(" ,.;")
        changes["chief_complaint"] = ", ".join(([base] if base else []) + new)
    return IntakeRecord.model_validate({**record.model_dump(), **changes})


def _label(level: str) -> str:
    return "ABSTAIN" if level == "ABSTAIN" else f"Level {level}"


def preview(
    before: TriageResult, after: TriageResult, record: IntakeRecord, current_level: str | None = None
) -> FollowupPreview:
    """Compare the triage before and after the answers, in one line for the nurse."""
    b, a = str(before.level), str(after.level)
    new_flags = [f for f in after.red_flags if f not in before.red_flags]
    changed = a != b or after.department != before.department or set(after.red_flags) != set(before.red_flags)
    if a != b:
        summary = f"{_label(b)} → {_label(a)}" + (f": {', '.join(new_flags)}" if new_flags else "")
    elif new_flags:
        summary = f"{_label(b)}, unchanged: {', '.join(new_flags)}"
    else:
        summary = f"No change: {_label(b)}"
    current = current_level or b
    kept = current if URGENCY_ORDER.index(current) < URGENCY_ORDER.index(a) else None
    return FollowupPreview(
        visit_id=record.visit_id, before=before, after=after, changed=changed, summary=summary,
        new_flags=new_flags, kept_level=kept, record=record.model_dump(mode="json"),
    )  # fmt: skip
