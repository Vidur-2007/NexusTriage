"""``GET /api/config`` (effective config + hash) and ``POST /api/config/reload`` (hot reload, audited)."""

from __future__ import annotations

import yaml
from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool

from nexus.api import deps
from nexus.api.schemas import ConfigResponse, ReloadResponse
from nexus.audit import append_entry
from nexus.config import get_settings, load_settings, reload_settings
from nexus.decide import cost_matrix

router = APIRouter(tags=["config"])


@router.get("/config", response_model=ConfigResponse, summary="Effective configuration and its hash")
def get_config() -> ConfigResponse:
    cfg = get_settings()
    return ConfigResponse(
        config_hash=cfg.config_hash,
        costs=cfg.costs,
        cost_matrix={opt: dict(row) for opt, row in cost_matrix(cfg.costs).items()},
        policy=cfg.policy,
        vitals=cfg.vitals,
        departments=cfg.departments,
        models=cfg.models,
        sim=cfg.sim,
    )


def _audit_reload(request: Request, previous: str, current: str) -> None:
    db = deps.database(request)
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action="config_reload", actor_role="system", config_hash=current,
            manifest_version=deps.manifest_version(request), before_level="", after_level="",
            reason=f"config {previous} -> {current}",
        )  # fmt: skip


@router.post(
    "/config/reload",
    response_model=ReloadResponse,
    summary="Re-read config/*.yaml (after a YAML edit) and return the new hash",
    responses={422: {"description": "invalid YAML; running config kept"}},
    description="Invalid YAML leaves the running config unchanged and returns 422. Audited.",
)
async def reload(request: Request) -> ReloadResponse:
    previous = get_settings().config_hash
    try:
        await run_in_threadpool(load_settings)  # validate first: a bad YAML must not empty the cache
    except (ValueError, yaml.YAMLError, OSError) as exc:
        raise HTTPException(status_code=422, detail=f"config not reloaded: {exc}") from exc
    current = reload_settings().config_hash
    await run_in_threadpool(_audit_reload, request, previous, current)
    return ReloadResponse(previous_hash=previous, config_hash=current, changed=current != previous)
