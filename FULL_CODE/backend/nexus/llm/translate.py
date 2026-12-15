"""Translate explanation reason lines for the nurse (Part C spec "Optional LLM layer").

``translate_reasons(reasons, lang, cfg)`` returns the lines in Hindi or Telugu, one for one, or ``None``
when the layer is off or no provider gives a valid answer (the UI then shows English). It takes and
returns plain strings, so it cannot change a level, flag or department. The guard also rejects any
translation that adds, drops or alters a number or a code (``RF_*``, SpO2, BP, ...), so "SpO2 88" can
never come back as "SpO2 98".
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

import httpx

from nexus.config import Settings
from nexus.llm.guard import GuardError
from nexus.llm.providers import complete_json

# Numbers and Latin tokens that must survive translation unchanged: digits, codes, units, vital names.
_KEEP = re.compile(r"\d+(?:\.\d+)?|\bRF_[A-Z_]+\b|\b[A-Z][A-Za-z]*\d*[A-Z]+[A-Za-z0-9]*\b|\bmmHg\b")


def _protected(line: str) -> Counter[str]:
    return Counter(_KEEP.findall(line))


def translate_reasons(
    reasons: list[str], lang: str, cfg: Settings, *, client: httpx.Client | None = None
) -> list[str] | None:
    """``reasons`` translated to ``lang`` ("hi" or "te"), same order and count; ``None`` if unavailable."""
    spec = cfg.llm.get("translate", {})
    names: dict[str, str] = spec.get("languages", {})
    if lang not in names or not reasons:
        return None
    lines = [r[: int(spec.get("max_line_chars", 300))] for r in reasons[: int(spec.get("max_lines", 12))]]
    script = spec.get("script", {}).get(lang, names[lang])
    schema: dict[str, Any] = {
        "type": "object",
        "required": ["lines"],
        "additionalProperties": False,
        "properties": {
            "lines": {
                "type": "array",
                "minItems": len(lines),
                "maxItems": len(lines),
                "items": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 4 * int(spec.get("max_line_chars", 300)),
                },
            }
        },
    }
    system = (
        f"You translate short hospital triage explanation lines from English into {names[lang]} "
        f"({script} script) for an OPD triage nurse in India. Translate faithfully; do not add, drop or "
        "reinterpret anything; never give advice. Keep every number, unit and code exactly as written "
        "(for example 88, 39.3, mmHg, SpO2, BP, RF_CHEST_PAIN_CARDIAC) using Western digits. "
        'Reply with JSON only: {"lines": [...]} with one translated line per input line, in order.'
    )
    user = "\n".join(f"{i + 1}. {line}" for i, line in enumerate(lines))

    def same_numbers_and_codes(value: Any) -> None:
        for src, out in zip(lines, value["lines"], strict=True):
            if _protected(src) != _protected(out):
                raise GuardError("a number or code changed in translation")

    answer = complete_json(system, user, schema, cfg, check=same_numbers_and_codes, client=client)
    return None if answer is None else [str(x) for x in answer[0]["lines"]]


__all__ = ["translate_reasons"]
