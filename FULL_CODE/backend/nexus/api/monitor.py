"""Model monitoring: drift, abstain rate, nurse-vs-AI disagreement (F15, F24). Owner: L3 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

Scaffold stub: routes are added by the owner laptop; registered in ``nexus.api.ROUTERS``.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["monitor"])
