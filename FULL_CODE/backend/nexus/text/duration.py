"""Fever duration in days (Part C spec, step 5; ``config/text/duration.yaml``).

``fever_days(doc, fever_tokens, cfg) -> float | None``: when the complaint has a fever word
(``fever_tokens`` = token positions of @fever hits), the duration nearest to it: "<number> <unit>"
("3 din", "teen din", "4 days", "13 din se", "6 roojula", "moonu naal"; "for 3 days" after shorthand
expansion of "x3d"), or a fixed phrase ("kal se" = 1, "parso se" = 2, "since morning" / "subah se" =
0.5, "ek hafte" = 7). Hours count as fractions of a day. None without a fever word or a duration.
"""

from __future__ import annotations

from dataclasses import dataclass

from nexus.config import Settings
from nexus.text._cache import compiled
from nexus.text.lexicon import Doc, make_doc


@dataclass(frozen=True)
class _DurationConfig:
    numbers: dict[str, float]
    units: dict[str, float]
    phrases: tuple[tuple[tuple[str, ...], float], ...]


def _build(cfg: Settings) -> _DurationConfig:
    raw = cfg.text.get("duration", {})
    phrases = []
    for text, days in (raw.get("phrases", {}) or {}).items():
        toks = tuple(make_doc(str(text), cfg).tokens)
        if toks:
            phrases.append((toks, float(days)))
    phrases.sort(key=lambda p: -len(p[0]))  # "kal raat se" before "raat se"
    return _DurationConfig(
        {str(k): float(v) for k, v in (raw.get("numbers", {}) or {}).items()},
        {str(k): float(v) for k, v in (raw.get("units", {}) or {}).items()},
        tuple(phrases),
    )


def _number(token: str, dc: _DurationConfig) -> float | None:
    if token.isdigit() and len(token) <= 3:
        return float(token)
    return dc.numbers.get(token)


def durations(doc: Doc, cfg: Settings) -> list[tuple[int, float]]:
    """Every duration in the complaint as (token position, days)."""
    dc = compiled(cfg, "duration", _build)
    toks = doc.tokens
    found: list[tuple[int, float]] = []
    used: set[int] = set()
    for phrase, days in dc.phrases:
        k = len(phrase)
        for i in range(len(toks) - k + 1):
            if tuple(toks[i : i + k]) == phrase and not used & set(range(i, i + k)):
                found.append((i, days))
                used.update(range(i, i + k))
    for i, tok in enumerate(toks[:-1]):
        n = _number(tok, dc)
        unit = dc.units.get(toks[i + 1])
        if n is not None and unit is not None and i not in used:
            found.append((i, round(n * unit, 3)))
    return sorted(found)


def fever_days(doc: Doc, fever_tokens: list[int], cfg: Settings) -> float | None:
    """Duration (days) nearest to a fever word, or None."""
    if not fever_tokens:
        return None
    found = durations(doc, cfg)
    if not found:
        return None
    _, days = min(found, key=lambda d: (min(abs(d[0] - f) for f in fever_tokens), d[0]))
    return days


__all__ = ["durations", "fever_days"]
