"""FastAPI backend (master spec Section 8): ``create_app()`` builds the app; every route is under ``/api``.

Wave 1 routes: health, triage, rules, rules/test, metrics, demo-cases. Models load once at startup
(a warm-up triage in the lifespan), CORS is limited to the web origins in ``policy.yaml``.
Run with ``python -m nexus serve``; export the schema with ``python -m nexus openapi``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from nexus import __version__
from nexus.api import demo, health, metrics, rules, triage
from nexus.config import get_settings
from nexus.contracts import IntakeRecord
from nexus.pipeline import triage as run_triage

log = logging.getLogger(__name__)

TAGS = [
    {"name": "health", "description": "Liveness and versions"},
    {"name": "triage", "description": "Triage one intake form (clinician-assisting; the nurse decides)"},
    {"name": "rules", "description": "Hard-coded escalation rules for critical vitals (primer Section 8)"},
    {"name": "metrics", "description": "Holdout score, emergency recall, ladder and reports"},
    {"name": "demo", "description": "The demo cases"},
]

_WARMUP = IntakeRecord(
    visit_id="WARMUP",
    arrival_ts="2026-08-25T09:00:00",
    age_years=40,
    sex="M",
    arrival_mode="walk-in",
    chief_complaint="warm-up",
)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Load models once (first triage) and remember their manifest version."""
    result = run_triage(_WARMUP, explain=True)
    app.state.manifest_version = result.versions["models"]
    log.info("Nexus API ready: config %s, models %s", result.versions["config"], result.versions["models"])
    yield


def create_app() -> FastAPI:
    """Build the FastAPI application."""
    cfg = get_settings()
    app = FastAPI(
        title="Nexus Triage API",
        version=__version__,
        description="Clinician-assisting OPD triage. Synthetic data only; not for clinical use.",
        openapi_tags=TAGS,
        lifespan=_lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.policy.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    for module in (health, triage, rules, metrics, demo):
        app.include_router(module.router, prefix="/api")
    return app


__all__ = ["create_app"]
