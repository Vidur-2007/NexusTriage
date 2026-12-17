"""``GET /api/health``: liveness, versions, whether trained models are loaded."""

from __future__ import annotations

from fastapi import APIRouter, Request

from nexus.api.schemas import HealthResponse
from nexus.config import get_settings
from nexus.llm import enabled as llm_enabled

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse, summary="Liveness and versions")
def health(request: Request) -> HealthResponse:
    cfg = get_settings()
    manifest = str(getattr(request.app.state, "manifest_version", "unknown"))
    return HealthResponse(
        status="ok",
        versions={
            "pipeline": cfg.policy.pipeline_version,
            "config": cfg.config_hash,
            "models": manifest,
        },
        models_loaded=manifest not in ("stub", "unknown"),
        llm_enabled=llm_enabled(cfg),
    )
