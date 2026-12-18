"""F26 structured complaint view, alternative departments, "possible" flags (01-LAPTOP-1-SPEC.md F26).

``structure_complaint(result, cfg)`` reads what the pipeline already produced and never changes a level:
- ``parts``: the complaint split on commas, full stops, "+", "and", "aur", "mariyu", "&";
- ``symptoms``: one chip per part with its span in the original text, the red flag whose matched phrase
  falls inside it, and whether the text reader marked it negated ("ulti nahi", "no breathlessness");
- ``duration`` (the first "3 din", "2 days", "since morning"…), ``fever_days`` and ``severity_words``
  (``config/features/reference.yaml``);
- ``departments``: the top 3 of ``model.dept_probs``; ``possible_flags``: the weak lexicon hits the
  reader kept as model features (``candidate_flags``), never raised as red flags: "ask the patient".
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from nexus.contracts import TriageResult

SPLIT = re.compile(r"\s*(?:[,.;।+&]|\b(?:and|aur|mariyu)\b)\s*", re.IGNORECASE)
_NUM = r"(?:\d+(?:\.\d+)?|ek|do|teen|char|paanch|one|two|three|four|five|oka|rendu|moodu)"
_UNIT = r"(?:din|dino|days?|hafte|hafta|weeks?|mahine|mahina|months?|ghante|ghanta|hours?|hrs?|rojulu|roju|saal|years?|varam|nelalu)"
DURATION = re.compile(
    rf"\b{_NUM}\s*{_UNIT}\b|\b(?:since|from)\s+(?:morning|yesterday|last night|\w+day)\b|\b(?:kal|raat|subah|parso)\s+se\b",
    re.IGNORECASE,
)


class Symptom(BaseModel):
    phrase: str
    span: tuple[int, int] = Field(description="character span in the original complaint")
    flag: str | None = Field(default=None, description="the red flag whose phrase is in this part")
    negated: bool = False


class DepartmentProb(BaseModel):
    department: str
    probability: float


class PossibleFlag(BaseModel):
    code: str
    phrase: str


class ComplaintStructure(BaseModel):
    visit_id: str
    parts: list[str]
    symptoms: list[Symptom]
    duration: str | None
    fever_days: float | None
    severity_words: list[str]
    negated: list[str]
    departments: list[DepartmentProb] = Field(description="top 3 of the model's department probabilities")
    possible_flags: list[PossibleFlag] = Field(description="weak hits, never raised: ask the patient")


def split_parts(text: str) -> list[tuple[str, int, int]]:
    """``(part, start, end)`` for each non-empty piece of ``text`` between the separators."""
    out, start = [], 0
    for m in [*SPLIT.finditer(text), None]:
        end = m.start() if m else len(text)
        piece = text[start:end]
        if piece.strip():
            lead = len(piece) - len(piece.lstrip())
            out.append((piece.strip(), start + lead, start + lead + len(piece.strip())))
        if m:
            start = m.end()
    return out


def _has(text: str, word: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(word.lower())}(?!\w)", text.lower()) is not None


def structure_complaint(result: TriageResult, cfg: dict[str, Any]) -> ComplaintStructure:
    """The structured view of the complaint of ``result`` (it never changes the level)."""
    text = result.text.original or ""
    negated = list(dict.fromkeys(result.text.negated))
    symptoms = []
    for phrase, start, end in split_parts(text):
        flag = next(
            (h.code for h in result.text.flags if h.span and start <= h.span[0] and h.span[1] <= end), None
        )  # fmt: skip
        symptoms.append(
            Symptom(
                phrase=phrase, span=(start, end), flag=flag, negated=any(_has(phrase, n) for n in negated)
            )
        )
    duration = DURATION.search(text)
    severity = [w for w in cfg.get("severity_words", []) if _has(text, str(w))]
    top = sorted(result.model.dept_probs.items(), key=lambda kv: -kv[1])[:3]
    confirmed = set(result.red_flags) | {h.code for h in result.text.flags}
    possible = {
        h.code: PossibleFlag(code=h.code, phrase=h.phrase)
        for h in result.text.candidate_flags
        if h.code not in confirmed
    }
    return ComplaintStructure(
        visit_id=result.visit_id, parts=[s.phrase for s in symptoms], symptoms=symptoms,
        duration=duration.group(0) if duration else None, fever_days=result.text.fever_days, severity_words=severity,
        negated=negated, departments=[DepartmentProb(department=d, probability=round(p, 4)) for d, p in top],
        possible_flags=list(possible.values()),
    )  # fmt: skip
