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
    alerts,
    analytics,
    audit,
    auth,
    batch,
    briefing,
    config,
    dataquality,
    demo,
    doctor,
    duplicates,
    emergency,
    followup,
    forecast,
    handover,
    health,
    interop,
    kiosk,
    llm,
    metrics,
    monitor,
    ops,
    prealert,
    quality,
    queue,
    reference,
    referrals,
    replay,
    rules,
    safetyboard,
    scan,
    sim,
    slip,
    status,
    store,
    system,
    tasks,
    tokens,
    trends,
    triage,
    twin,
    waits,
)
from nexus.api.deps import QueueClock, QueueHub
from nexus.api.events import middlewares, run_shutdown, run_startup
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
    # Feature packs (docs/specs/features/00-OVERALL-SPEC.md); owner laptop first.
    {"name": "alerts", "description": "L1: Emergency alerts, acknowledgement and escalation (F1)"},
    {"name": "handover", "description": "L1: Doctor handover summary (F2)"},
    {
        "name": "emergency",
        "description": "L1: Emergency board, case timeline, minutes saved vs FCFS, visit history (F3, F28)",
    },
    {
        "name": "quality",
        "description": "L1: Input quality, out-of-distribution warning, contradictions, structured complaint (F10, F26, F46)",
    },
    {"name": "followup", "description": "L1: Adaptive follow-up questions and re-triage (F13)"},
    {"name": "duplicates", "description": "L1: Duplicate-registration detection (F22)"},
    {"name": "reference", "description": "L1: Primer and red-flag reference panel (F25)"},
    {"name": "prealert", "description": "L1: Ambulance pre-alerts (F40)"},
    {"name": "interop", "description": "L1: FHIR R4 export of a visit, file only (F44)"},
    {"name": "waits", "description": "L2: Predicted wait per patient and wait model (F4, F34)"},
    {"name": "tokens", "description": "L2: Tokens, call next and the waiting-area display (F6, F31)"},
    {"name": "doctor", "description": "L2: Doctor view: room, call next, consult note, mark seen (F17, F49)"},
    {"name": "kiosk", "description": "L2: Self-registration kiosk drafts (F16, F47)"},
    {"name": "auth", "description": "L2: Sign-in with roles and session timeout (F18, F43)"},
    {"name": "status", "description": "L2: Patient status page and feedback (F30)"},
    {"name": "referrals", "description": "L2: Internal referral board (F32)"},
    {"name": "tasks", "description": "L2: Staff tasks and visit notes (F33)"},
    {"name": "ops", "description": "L3: OPD operations dashboard and department load (F8, F9, F45)"},
    {"name": "trends", "description": "L3: Fever, dengue and monsoon-complaint trends (F20)"},
    {"name": "briefing", "description": "L3: Daily OPD briefing (F21)"},
    {
        "name": "monitor",
        "description": "L3: Model monitoring: drift, abstain rate, nurse-vs-AI disagreement (F15, F24)",
    },
    {"name": "analytics", "description": "L3: Natural-language analytics on fixed query templates (F19)"},
    {"name": "twin", "description": "L3: Digital-twin scenario lab and staffing what-if (F7, F35)"},
    {"name": "forecast", "description": "L3: Forecasts, remaining capacity, staffing recommendation (F36)"},
    {"name": "dataquality", "description": "L3: Data-quality dashboard over the pack (F37)"},
    {"name": "safetyboard", "description": "L3: Patient-safety board and incident reporting (F38)"},
    {"name": "system", "description": "L3: System status, backup/restore, retention (F39)"},
]
CORE_ROUTERS = (
    health,
    triage,
    batch,
    rules,
    metrics,
    demo,
    queue,
    replay,
    slip,
    sim,
    config,
    audit,
    llm,
    scan,
)
FEATURE_ROUTERS = (
    alerts,
    handover,
    emergency,
    quality,
    followup,
    duplicates,
    reference,
    prealert,
    interop,
    waits,
    tokens,
    doctor,
    kiosk,
    auth,
    status,
    referrals,
    tasks,
    ops,
    trends,
    briefing,
    monitor,
    analytics,
    twin,
    forecast,
    dataquality,
    safetyboard,
    system,
)
ROUTERS = CORE_ROUTERS + FEATURE_ROUTERS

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
    """Load models (first triage), open the database, read the demo records, run feature startup hooks;
    on shutdown cancel the replay, run feature shutdown hooks and close the DB."""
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
    await run_startup(app)  # feature-pack hooks (nexus.api.events)
    log.info(
        "Nexus API ready: config %s, models %s, db %s, %d demo records",
        result.versions["config"], result.versions["models"], app.state.db.path, len(app.state.demo_records),
    )  # fmt: skip
    try:
        yield
    finally:
        await app.state.replayer.cancel()
        await run_shutdown(app)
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
    for cls, kwargs in middlewares():  # registered by feature packs (e.g. L2 sign-in)
        app.add_middleware(cls, **kwargs)
    app.state.db_path = db_path
    for module in ROUTERS:
        app.include_router(module.router, prefix="/api")
    return app


__all__ = ["create_app"]
