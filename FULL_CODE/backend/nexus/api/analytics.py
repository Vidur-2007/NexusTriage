"""``POST /api/analytics/ask``: a question in plain words → one of 12 fixed templates over the ops data (L3 F19)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from nexus.config import get_settings
from nexus.features.l3.analytics import Answer, answer

router = APIRouter(tags=["analytics"])


class AskRequest(BaseModel):
    question: str = Field(
        min_length=3, max_length=300, examples=["Which departments were busiest on 25 Aug?"]
    )


@router.post(
    "/analytics/ask",
    response_model=Answer,
    summary="Answer an ops question with a fixed template (LLM or keywords pick it; numbers come from the data)",
    responses={
        422: {"description": "the question could not be mapped to a template"},
        404: {"description": "no data for that day or range"},
        503: {"description": "data pack missing"},
    },
)
async def ask(req: AskRequest, request: Request) -> Answer:
    cfg = get_settings()
    if not cfg.data_path("arrival_log").is_file():
        raise HTTPException(status_code=503, detail="analytics needs the data pack in FULL_CODE/data/")
    try:
        return await run_in_threadpool(answer, req.question, cfg, request.app)
    except LookupError as e:
        status = 422 if "map" in str(e) else 404
        raise HTTPException(status_code=status, detail=str(e)) from e
