"""Questions about ``triage_primer.md``, answered with section citations (Part C spec "Optional LLM layer").

``ask_primer(question, cfg)`` picks the ``qa.top_sections`` primer sections ("## N. Title") that share the
most words with the question, sends only those, and accepts an answer only if every cited section
number is one of them. The answer is information for the nurse: it never changes a level, flag or
department. ``None`` when the layer is off, the primer is missing or no provider answers validly.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from nexus.config import Settings
from nexus.llm.guard import GuardError
from nexus.llm.providers import complete_json

_HEADING = re.compile(r"^## (\d+)\.\s*(.+)$", re.MULTILINE)
_WORD = re.compile(r"[a-z0-9]{3,}")


class PrimerAnswer(BaseModel):
    answer: str
    answerable: bool
    citations: list[str]  # primer section numbers, e.g. ["3", "4"]
    provider: str


@lru_cache(maxsize=4)
def _sections(path: Path, mtime: float) -> list[tuple[str, str, str]]:
    """``(number, title, body)`` for every top-level numbered section of the primer."""
    text = path.read_text(encoding="utf-8")
    heads = list(_HEADING.finditer(text))
    return [
        (
            m.group(1),
            m.group(2).strip(),
            text[m.end() : heads[i + 1].start() if i + 1 < len(heads) else None].strip(),
        )
        for i, m in enumerate(heads)
    ]


def _pick(question: str, sections: list[tuple[str, str, str]], k: int) -> list[tuple[str, str, str]]:
    """Top-``k`` sections by idf-weighted word overlap with the question (ties keep primer order)."""
    docs = [Counter(_WORD.findall(f"{title} {body}".lower())) for _, title, body in sections]
    df = Counter(w for d in docs for w in d)
    q = set(_WORD.findall(question.lower()))
    scores = [sum(math.log(1 + len(docs) / df[w]) for w in q if w in d) for d in docs]
    order = sorted(range(len(sections)), key=lambda i: (-scores[i], i))
    return [sections[i] for i in order[:k] if scores[i] > 0] or sections[:k]


def ask_primer(question: str, cfg: Settings, *, client: httpx.Client | None = None) -> PrimerAnswer | None:
    """Answer ``question`` from the primer with section citations, or ``None`` if unavailable."""
    spec = cfg.llm.get("qa", {})
    path = cfg.data_path("primer")
    question = question.strip()[: int(spec.get("max_question_chars", 500))]
    if not question or not path.is_file():
        return None
    picked = _pick(question, _sections(path, path.stat().st_mtime), int(spec.get("top_sections", 3)))
    allowed = [num for num, _, _ in picked]
    schema: dict[str, Any] = {
        "type": "object",
        "required": ["answer", "answerable", "citations"],
        "additionalProperties": False,
        "properties": {
            "answer": {
                "type": "string",
                "minLength": 1,
                "maxLength": int(spec.get("max_answer_chars", 1200)),
            },
            "answerable": {"type": "boolean"},
            "citations": {
                "type": "array",
                "maxItems": len(allowed),
                "items": {"type": "string", "enum": allowed},
            },
        },
    }
    system = (
        "You answer questions from OPD triage nurses using ONLY the primer sections provided. Cite the section "
        'numbers you used. If the sections do not answer the question, set "answerable" to false and say so. '
        "Do not triage a patient, do not change or suggest a level, red flag or department for a patient, "
        'and do not give treatment advice. Reply with JSON only: {"answer": "...", "answerable": true, '
        '"citations": ["3"]}.'
    )
    context = "\n\n".join(f"[Section {num}] {title}\n{body}" for num, title, body in picked)
    user = f"Primer sections:\n{context}\n\nQuestion: {question}"

    def cites_when_answerable(value: Any) -> None:
        if value["answerable"] and not value["citations"]:
            raise GuardError("an answer must cite at least one section")

    result = complete_json(system, user, schema, cfg, check=cites_when_answerable, client=client)
    if result is None:
        return None
    value, provider = result
    return PrimerAnswer(
        answer=value["answer"],
        answerable=value["answerable"],
        citations=sorted(set(value["citations"]), key=allowed.index),
        provider=provider,
    )


__all__ = ["PrimerAnswer", "ask_primer"]
