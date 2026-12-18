"""Staff-vs-AI disagreement (L3 spec F15; catalogue 89, 162): what staff did with the AI's suggestion.

From the ``actions`` table: each visit's last accept / escalate / override. The suggestion is the visit's
triaged level (``triage_history``; the action's ``before_level`` when the history has none). A visit agrees
when it was accepted or its final level equals the suggestion. Real clicks only: nothing here is simulated.
"""

from __future__ import annotations

import re
from collections import Counter
from datetime import date

from fastapi import FastAPI
from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.db.models import ActionRow, TriageHistoryRow

LEVELS = ["1", "2", "3", "4", "5", "ABSTAIN"]
DECISIONS = ("accept", "escalate", "override")


class RoleAgreement(BaseModel):
    role: str
    visits: int
    agreed: int
    rate: float | None


class Reason(BaseModel):
    text: str
    count: int


class Disagreement(BaseModel):
    visit_id: str
    suggested: str
    final: str
    action: str
    role: str
    reason: str
    at: str
    direction: str = Field(description="up = more urgent than suggested, down = less urgent")


class DisagreementResponse(BaseModel):
    date: str | None
    visits: int = Field(description="visits with at least one accept / escalate / override")
    accepted: int
    agreed: int
    agreement_rate: float | None
    matrix: dict[str, dict[str, int]] = Field(description="suggested level -> final level -> visits")
    by_role: list[RoleAgreement]
    top_reasons: list[Reason]
    disagreements: list[Disagreement]
    simulated: bool = False


def _urgency(level: str) -> int:
    return {"1": 0, "ABSTAIN": 1, "2": 2, "3": 3, "4": 4, "5": 5}.get(level, 3)


def _group(reason: str) -> str:
    """Grouped reason text: lower case, no punctuation or digits, first six words."""
    words = re.sub(r"[^\w\s]|\d", " ", reason.lower()).split()
    return " ".join(words[:6])


def disagreement(app: FastAPI, day: date | None = None, top_reasons: int = 8) -> DisagreementResponse:
    """Agreement rate, the 6x6 matrix, by role, top reasons and the list (``day`` filters on action time)."""
    with app.state.db.sessions() as s:
        acts = [a for a in s.scalars(select(ActionRow).order_by(ActionRow.id)) if a.action in DECISIONS]
        if day is not None:
            acts = [a for a in acts if a.ts.date() == day]
        triaged: dict[str, str] = {}
        ids = list({a.visit_id for a in acts})
        for h in s.scalars(
            select(TriageHistoryRow).where(TriageHistoryRow.visit_id.in_(ids)).order_by(TriageHistoryRow.id)
        ):
            if h.source != "recheck" or h.visit_id not in triaged:
                triaged[h.visit_id] = _level_of(h.result_json)
    last: dict[str, ActionRow] = {}
    first_before: dict[str, str] = {}
    for a in acts:
        first_before.setdefault(a.visit_id, a.before_level)
        last[a.visit_id] = a
    matrix = {r: dict.fromkeys(LEVELS, 0) for r in LEVELS}
    roles: dict[str, list[bool]] = {}
    reasons: Counter[str] = Counter()
    rows: list[Disagreement] = []
    accepted = agreed = 0
    for vid, a in last.items():
        suggested = triaged.get(vid) or first_before[vid]
        final = suggested if a.action == "accept" else a.after_level
        ok = a.action == "accept" or final == suggested
        accepted += a.action == "accept"
        agreed += ok
        if suggested in matrix and final in matrix[suggested]:
            matrix[suggested][final] += 1
        roles.setdefault(a.actor_role, []).append(ok)
        if not ok:
            if a.reason.strip():
                reasons[_group(a.reason)] += 1
            rows.append(
                Disagreement(
                    visit_id=vid, suggested=suggested, final=final, action=a.action, role=a.actor_role,
                    reason=a.reason, at=a.ts.isoformat(timespec="minutes"),
                    direction="up" if _urgency(final) < _urgency(suggested) else "down",
                )
            )  # fmt: skip
    n = len(last)
    return DisagreementResponse(
        date=day.isoformat() if day else None, visits=n, accepted=accepted, agreed=agreed,
        agreement_rate=round(agreed / n, 4) if n else None, matrix=matrix,
        by_role=[RoleAgreement(role=r, visits=len(v), agreed=sum(v), rate=round(sum(v) / len(v), 4)) for r, v in sorted(roles.items())],
        top_reasons=[Reason(text=t, count=c) for t, c in reasons.most_common(top_reasons)],
        disagreements=sorted(rows, key=lambda d: d.at, reverse=True),
    )  # fmt: skip


def _level_of(result_json: str) -> str:
    m = re.search(r'"level"\s*:\s*"([^"]+)"', result_json)
    return m.group(1) if m else ""


__all__ = ["DisagreementResponse", "disagreement"]
