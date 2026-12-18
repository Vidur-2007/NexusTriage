"""Sign-in with roles and session timeout (F18, F43). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

Scaffold stub: routes are added by the owner laptop; registered in ``nexus.api.ROUTERS``.
"""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter(tags=["auth"])
