"""Doctor view: room, call next, consult note, mark seen (F17, F49). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

Scaffold stub: routes are added by the owner laptop; registered in ``nexus.api.ROUTERS``.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["doctor"])
