"""``/api/llm/*``: the optional LLM layer (Part C ``nexus.llm``), off by default, outside the decision path.

- ``GET /api/llm/status``: whether the layer is on (the UI hides every LLM control when it is not).
- ``POST /api/llm/translate``: explanation reason lines in Hindi or Telugu.
- ``POST /api/llm/ask``: a question about the triage primer, answered with section citations.
- ``POST /api/llm/transcribe``: a recorded complaint (audio upload) as text for the complaint box.

Each returns 503 when the layer is off or no provider answers in time; none of them triages, queues or
audits anything, and none can change a level, flag or department.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, Field

from nexus import llm
from nexus.config import get_settings
from nexus.llm.qa import PrimerAnswer

router = APIRouter(prefix="/llm", tags=["llm"])
UNAVAILABLE: dict[int | str, dict[str, Any]] = {
    503: {"description": "LLM layer off or no provider answered in time"}
}


class LlmStatus(BaseModel):
    enabled: bool
    languages: list[str]
    voice: bool


class TranslateRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={"examples": [{"reasons": ["SpO2 88 is below 90: Level 1"], "lang": "hi"}]}
    )

    reasons: Annotated[list[Annotated[str, Field(max_length=300)]], Field(min_length=1, max_length=12)]
    lang: Literal["hi", "te"]


class TranslateResponse(BaseModel):
    lang: str
    lines: list[str]


class AskRequest(BaseModel):
    question: Annotated[str, Field(min_length=3, max_length=500)]


class TranscribeResponse(BaseModel):
    text: str


def _unavailable() -> HTTPException:
    return HTTPException(status_code=503, detail="LLM layer off or no provider answered in time")


@router.get("/status", response_model=LlmStatus, summary="Is the optional LLM layer on?")
def status() -> LlmStatus:
    cfg = get_settings()
    on = llm.enabled(cfg)
    langs = sorted(cfg.llm.get("translate", {}).get("languages", {}))
    return LlmStatus(enabled=on, languages=langs if on else [], voice=on and bool(cfg.llm.get("voice")))


@router.post(
    "/translate", response_model=TranslateResponse, responses=UNAVAILABLE, summary="Translate reasons"
)
async def translate(req: TranslateRequest) -> TranslateResponse:
    lines = await run_in_threadpool(llm.translate_reasons, req.reasons, req.lang, get_settings())
    if lines is None:
        raise _unavailable()
    return TranslateResponse(lang=req.lang, lines=lines)


@router.post("/ask", response_model=PrimerAnswer, responses=UNAVAILABLE, summary="Ask the triage primer")
async def ask(req: AskRequest) -> PrimerAnswer:
    answer = await run_in_threadpool(llm.ask_primer, req.question, get_settings())
    if answer is None:
        raise _unavailable()
    return answer


@router.post(
    "/transcribe",
    response_model=TranscribeResponse,
    responses={**UNAVAILABLE, 413: {"description": "audio too large"}},
    summary="Voice intake: complaint audio to text",
)
async def transcribe(file: UploadFile) -> TranscribeResponse:
    cfg = get_settings()
    limit = int(cfg.llm.get("voice", {}).get("max_audio_bytes", 2_000_000))
    audio = await file.read(limit + 1)
    if len(audio) > limit:
        raise HTTPException(status_code=413, detail=f"audio larger than {limit} bytes")
    text = await run_in_threadpool(
        lambda: llm.transcribe(audio, file.filename or "complaint.webm", cfg,
                               content_type=file.content_type or "audio/webm")
    )  # fmt: skip
    if text is None:
        raise _unavailable()
    return TranscribeResponse(text=text)
