"""Input quality, out-of-distribution warning, contradictions, structured complaint (F10, F26, F46). Owner: L1 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

Scaffold stub: routes are added by the owner laptop; registered in ``nexus.api.ROUTERS``.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["quality"])
