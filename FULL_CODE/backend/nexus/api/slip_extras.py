"""Extra sections on the printable triage slip (docs/specs/features/00-OVERALL-SPEC.md Section 4.1).

A feature registers ``fn(result, item, request) -> str`` with ``register(order, fn)``; ``slip.py`` renders
every section after "Decision", lowest ``order`` first. ``fn`` returns an HTML fragment and must escape
every value it puts in it (``html.escape``, as ``slip.py`` does). A section that raises is left out and
logged, so a broken feature never breaks the slip.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

from fastapi import Request

from nexus.contracts import TriageResult
from nexus.db.queue import QueueItem

log = logging.getLogger(__name__)

SlipSection = Callable[[TriageResult, QueueItem | None, Request], str]

_sections: list[tuple[int, SlipSection]] = []


def register(order: int, fn: SlipSection) -> SlipSection:
    """Add a slip section; ``order`` sorts sections (lower first). Returns ``fn``."""
    _sections.append((order, fn))
    return fn


def render(result: TriageResult, item: QueueItem | None, request: Request) -> str:
    """Every registered section's HTML, in order."""
    parts: list[str] = []
    for _, fn in sorted(_sections, key=lambda s: s[0]):
        try:
            parts.append(fn(result, item, request))
        except Exception:
            log.exception("slip section %s failed", getattr(fn, "__qualname__", fn))
    return "\n".join(parts)
