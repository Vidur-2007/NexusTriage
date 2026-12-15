"""``GET /api/metrics`` (safety dashboard), ``GET /api/models`` (manifest) and ``GET /api/model-card``.

All read files written by the CLI and Parts B/C; nothing heavy runs per request.
"""

from __future__ import annotations

from typing import Any

import yaml
from fastapi import APIRouter, Request
from fastapi.responses import PlainTextResponse

from nexus.api import store
from nexus.api.schemas import MetricsResponse
from nexus.config import FULL_CODE_DIR, get_settings

router = APIRouter(tags=["metrics"])


@router.get("/metrics", response_model=MetricsResponse, summary="Latest holdout score, ladder and reports")
def metrics() -> MetricsResponse:
    cfg = get_settings()
    run_id, score = store.latest_score(cfg)
    abstain_rate = None
    if score:
        abstain_rate = round(score["n_abstain"] / max(int(score["n_scored"]), 1), 6)
    fairness = {
        "model": store.read_report("fairness.json"),
        "language": store.read_report("fairness_language.json"),
    }
    return MetricsResponse(
        run_id=run_id,
        score=score,
        ladder=store.read_ladder(cfg),
        fairness=fairness,
        latency=store.read_json(cfg.resolved_results_dir / "latency.json") or {},
        abstain_rate=abstain_rate,
        calibration=store.read_report("calibration.json"),
    )


@router.get("/models", summary="Model manifest: models, weights, blend method, holdout metrics")
def models(request: Request) -> dict[str, Any]:
    path = get_settings().resolved_models_dir / "manifest.yaml"
    if path.is_file():
        manifest: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return manifest
    version = str(getattr(request.app.state, "manifest_version", "stub"))
    return {"version": version, "models": [], "blend_method": "stub", "holdout_metrics": {}, "trained": False}


@router.get(
    "/model-card",
    response_class=PlainTextResponse,
    summary="Model card (markdown)",
    responses={200: {"content": {"text/markdown": {}}}},
)
def model_card() -> PlainTextResponse:
    path = FULL_CODE_DIR / "docs" / "model-card.md"
    text = (
        path.read_text(encoding="utf-8")
        if path.is_file()
        else ("# Nexus Triage model card\n\nNot written yet: Part B publishes it with the trained models.\n")
    )
    return PlainTextResponse(text, media_type="text/markdown")
