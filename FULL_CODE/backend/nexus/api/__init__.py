"""FastAPI backend (master spec Section 8): ``create_app()`` builds the app; every route is under ``/api``.

Every Section 8 route (plus replay status/stop, batch download, the printable slip and the paper intake form). At startup the lifespan
loads the models (a warm-up triage), opens the SQLite queue/audit database (WAL) and reads the demo-case
records from intake_train.csv. CORS is limited to the web origins in ``policy.yaml``.
Run with ``python -m nexus serve``; export the schema with ``python -m nexus openapi``.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from nexus import __version__
from nexus.api import (
    audit,
    batch,
    config,
    demo,
    health,
    llm,
    metrics,
    queue,
    replay,
    rules,
    scan,
    sim,
    slip,
    store,
    triage,
)
from nexus.api.deps import QueueClock, QueueHub
from nexus.api.replay import Replayer
from nexus.config import get_settings
from nexus.contracts import IntakeRecord
from nexus.db import open_database
from nexus.db.queue import latest_arrival
from nexus.pipeline import triage as run_triage

log = logging.getLogger(__name__)

TAGS = [
    {"name": "health", "description": "Liveness and versions"},
    {"name": "triage", "description": "Triage one intake form (clinician-assisting; the nurse decides)"},
    {"name": "rules", "description": "Hard-coded escalation rules for critical vitals (primer Section 8)"},
    {"name": "metrics", "description": "Holdout score, emergency recall, ladder and reports"},
    {"name": "demo", "description": "The demo cases"},
    {"name": "queue", "description": "Live OPD queue; nurse/doctor actions under the override policy"},
    {"name": "simulation", "description": "FCFS vs Nexus queue simulation for one day"},
    {"name": "config", "description": "Effective config, its hash, hot reload"},
    {"name": "audit", "description": "Tamper-evident audit log (SHA-256 hash chain)"},
    {
        "name": "llm",
        "description": "Optional LLM layer (off by default): translate reasons, primer Q&A, voice",
    },
    {
        "name": "scan",
        "description": "Paper intake form: printable template and photo reader; fills the form for the nurse, never triages",
    },
]
ROUTERS = (health, triage, batch, rules, metrics, demo, queue, replay, slip, sim, config, audit, llm, scan)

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
    """Load models (first triage), open the database, read the demo records; close the DB on shutdown."""
    cfg = get_settings()
    result = run_triage(_WARMUP, explain=True)
    app.state.manifest_version = result.versions["models"]
    app.state.db = open_database(app.state.db_path or cfg.resolved_db_path)
    app.state.hub = QueueHub()
    app.state.clock = QueueClock()
    latest = latest_arrival(app.state.db)
    if latest is not None and latest.date() < datetime.now().date():
        # The saved queue is from an earlier day (a replay before the restart): keep its waits on that day.
        app.state.clock.freeze(latest)
    app.state.replayer = Replayer(app)
    app.state.demo_records = store.records_by_id(cfg, tuple(c.visit_id for c in cfg.demo.cases))
    log.info(
        "Nexus API ready: config %s, models %s, db %s, %d demo records",
        result.versions["config"], result.versions["models"], app.state.db.path, len(app.state.demo_records),
    )  # fmt: skip
    try:
        yield
    finally:
        await app.state.replayer.cancel()
        app.state.db.dispose()


def create_app(db_path: Path | None = None) -> FastAPI:
    """Build the FastAPI application; ``db_path`` overrides ``NEXUS_DB_PATH`` / backend/nexus.db."""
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
    app.state.db_path = db_path
    for module in ROUTERS:
        app.include_router(module.router, prefix="/api")
    return app


__all__ = ["create_app"]
