"""``GET /api/metrics``: safety dashboard data from files written by the CLI and Parts B/C."""

from __future__ import annotations

from fastapi import APIRouter

from nexus.api import store
from nexus.api.schemas import MetricsResponse
from nexus.config import get_settings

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
