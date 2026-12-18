"""System status, backup and system events (L3 spec F39).

``GET /system``: versions, models loaded, journal mode, DB and WAL size, uptime, request latency
p50/p95 (``TimingMiddleware``, registered through ``events.add_middleware``), disk free, last backup,
the startup integrity check, recent system events and downtime. ``POST /system/backup``: an online
backup now (audited ``system_backup``; needs role ``admin`` once a sign-in pack is installed). A startup
task backs up every ``backup_every_min``. Start, stop, integrity and backups are recorded as
``feature_records(kind="system_event")``.
"""

from __future__ import annotations

import asyncio
import logging
import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nexus.api import deps, events
from nexus.audit import append_entry
from nexus.config import get_settings
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.system import (
    BackupInfo,
    Downtime,
    IntegrityResult,
    Latency,
    SystemEvent,
    TimingMiddleware,
    backup,
    disk_free,
    downtime,
    file_size,
    integrity,
    last_backup,
    record_event,
    resolve,
    versions,
)
from nexus.features.l3.system import events as system_events

log = logging.getLogger(__name__)
router = APIRouter(tags=["system"])
events.add_middleware(TimingMiddleware)


def _scfg() -> dict[str, Any]:
    return feature_cfg(get_settings(), "system")


class LatencyStats(BaseModel):
    p50_ms: float | None
    p95_ms: float | None
    window: int
    requests: int


class SystemStatus(BaseModel):
    versions: dict[str, str]
    packages: dict[str, str]
    python: str
    models_loaded: bool
    journal_mode: str
    db_path: str
    db_bytes: int
    wal_bytes: int
    started_at: datetime
    uptime_s: float
    latency: LatencyStats
    disk_free_bytes: int
    backups_dir: str
    backup_every_min: int
    last_backup: BackupInfo | None
    integrity: IntegrityResult | None
    events: list[SystemEvent] = Field(description="most recent first, at most 50")
    downtime: list[Downtime]


class BackupRequest(BaseModel):
    role: Literal["nurse", "doctor", "admin"] = "admin"


def _do_backup(app: FastAPI, why: str) -> BackupInfo:
    info = backup(app.state.db, app.state.backups_dir, int(_scfg().get("keep_backups", 24)))
    record_event(app.state.db, "backup", f"{why}: {info.file} ({info.size_bytes} bytes)")
    return info


async def _backup_loop(app: FastAPI, every_min: float, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=every_min * 60)
            return
        except TimeoutError:
            pass
        try:
            await run_in_threadpool(_do_backup, app, "automatic")
        except Exception as exc:  # a failed backup must not stop the loop
            log.exception("automatic backup failed")
            record_event(app.state.db, "backup_failed", str(exc)[:300])


@events.on_startup
async def _system_start(app: FastAPI) -> None:
    cfg = _scfg()
    app.state.latency = Latency(int(cfg.get("latency_window", 2000)))
    app.state.started_at, app.state.started_mono = datetime.now(), time.monotonic()
    if not isinstance(getattr(app.state, "backups_dir", None), Path):
        app.state.backups_dir = resolve(str(cfg.get("backups_dir", "backups")))
    record_event(app.state.db, "start", f"models {getattr(app.state, 'manifest_version', 'unknown')}")
    result = await run_in_threadpool(integrity, app.state.db, str(cfg.get("integrity_check", "full")))
    app.state.integrity = result
    record_event(app.state.db, "integrity", f"{result.mode}: {result.detail}")
    every = float(cfg.get("backup_every_min", 0) or 0)
    app.state.backup_stop = asyncio.Event()
    app.state.backup_task = (
        asyncio.create_task(_backup_loop(app, every, app.state.backup_stop)) if every > 0 else None
    )


@events.on_shutdown
async def _system_stop(app: FastAPI) -> None:
    stop: asyncio.Event | None = getattr(app.state, "backup_stop", None)
    task: asyncio.Task[None] | None = getattr(app.state, "backup_task", None)
    if stop is not None:
        stop.set()
    if task is not None:
        await task
    record_event(
        app.state.db,
        "stop",
        f"uptime {time.monotonic() - getattr(app.state, 'started_mono', time.monotonic()):.0f} s",
    )


@router.get(
    "/system",
    response_model=SystemStatus,
    summary="Versions, database, latency, disk, backups, integrity, events, downtime",
)
def system(request: Request) -> SystemStatus:
    app, cfg = request.app, get_settings()
    db = deps.database(request)
    manifest = str(getattr(app.state, "manifest_version", "unknown"))
    lat: Latency = getattr(app.state, "latency", Latency())
    p50, p95 = lat.quantiles()
    evs = system_events(db)
    folder: Path = app.state.backups_dir
    return SystemStatus(
        versions={"pipeline": cfg.policy.pipeline_version, "config": cfg.config_hash, "models": manifest},
        packages=versions(), python=platform.python_version(), models_loaded=manifest not in ("stub", "unknown"),
        journal_mode=db.journal_mode(), db_path=str(db.path), db_bytes=file_size(db.path),
        wal_bytes=file_size(db.path.with_name(db.path.name + "-wal")),
        started_at=app.state.started_at, uptime_s=round(time.monotonic() - app.state.started_mono, 1),
        latency=LatencyStats(p50_ms=p50, p95_ms=p95, window=len(lat.samples), requests=lat.total),
        disk_free_bytes=disk_free(db.path), backups_dir=str(folder), backup_every_min=int(_scfg().get("backup_every_min", 0) or 0),
        last_backup=last_backup(folder), integrity=getattr(app.state, "integrity", None),
        events=list(reversed(evs))[:50], downtime=downtime(evs),
    )  # fmt: skip


@router.post(
    "/system/backup",
    response_model=BackupInfo,
    summary="Back up the database now (SQLite online backup; audited system_backup)",
    responses={
        403: {"description": "a sign-in pack is installed and the role is not admin"},
        500: {"description": "backup failed"},
    },
)
async def system_backup(req: BackupRequest, request: Request) -> BackupInfo:
    app = request.app
    if any(str(getattr(r, "path", "")).startswith("/api/auth/") for r in app.routes) and req.role != "admin":
        raise HTTPException(status_code=403, detail="backups need the admin role")
    try:
        info = await run_in_threadpool(_do_backup, app, f"manual by {req.role}")
    except Exception as exc:
        record_event(app.state.db, "backup_failed", str(exc)[:300])
        raise HTTPException(status_code=500, detail=f"backup failed: {exc}") from exc
    db = deps.database(request)
    actor = deps.actor(request, req.role)
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(s, action="system_backup", actor_role=actor.role, config_hash=actor.config_hash,
                     manifest_version=actor.manifest_version, reason=f"{info.file}, {info.size_bytes} bytes")  # fmt: skip
    return info
