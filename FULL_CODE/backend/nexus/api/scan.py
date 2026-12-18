"""Paper intake form (``/api/intake-form``): the printable template and its photo reader.

- ``GET /api/intake-form``: the blank A4 form generated from ``config/intake_form.yaml``.
- ``GET /api/intake-form/status``: which readers will run (offline always; Gemini only when the LLM layer
  is on and a key is set), so the console can say what will happen.
- ``POST /api/intake-form/scan``: a photo of a filled form into a draft. Our form is read offline (markers,
  bubbles, tick-boxes); with Gemini on, its handwriting boxes are transcribed too, and a photo of any
  other paper form is read by Gemini.

The scan only pre-fills the console's intake form for the nurse to check; it never triages.
"""

from __future__ import annotations

import asyncio
import base64
from collections.abc import Callable
from functools import partial
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from nexus.config import Settings, get_settings
from nexus.llm import read_any_form, read_handwriting
from nexus.llm.vision import available
from nexus.scan import FieldGuess, FormScan, ImageTooLargeError, read_form, render_form_html

router = APIRouter(prefix="/intake-form", tags=["scan"])
ANY_FORM_WARNING = "Read by Gemini from a non-template form: check every field"
HANDWRITING_UNREAD = "Handwriting not read: check the boxes in the photo"
GEMINI_NOTE = "handwriting read by Gemini: check against the photo"
LANGS = ("en", "hi", "te")  # console languages; the scan draft is worded in the one sent


class ScanStatus(BaseModel):
    offline: bool
    handwriting: bool
    any_form: bool


def _form_cfg() -> dict[str, Any]:
    cfg = get_settings().intake_form
    if not cfg:
        raise HTTPException(status_code=404, detail="config/intake_form.yaml is missing")
    return cfg


@router.get("", response_class=HTMLResponse)
def intake_form() -> HTMLResponse:
    """The blank paper intake form (print at 100% on A4)."""
    return HTMLResponse(render_form_html(_form_cfg()))


@router.get("/status", response_model=ScanStatus)
def scan_status() -> ScanStatus:
    """Offline reader always; Gemini handwriting and any-form reading only when available."""
    gemini = available(get_settings())
    return ScanStatus(offline=True, handwriting=gemini, any_form=gemini)


async def _gemini(func: Callable[..., Any], *args: Any, settings: Settings) -> Any:
    """Run a blocking Gemini call in the threadpool under its own time limit; None on timeout."""
    limit = float(settings.intake_form.get("vision", {}).get("timeout_s", 20.0)) + 5.0
    try:
        return await asyncio.wait_for(run_in_threadpool(partial(func, *args, settings)), timeout=limit)
    except TimeoutError:
        return None


def _png(data_url: str) -> bytes:
    return base64.b64decode(data_url.split(",", 1)[1]) if "," in data_url else b""


def _add_handwriting(scan: FormScan, text: dict[str, str]) -> FormScan:
    """Append Gemini's transcription to the draft ("; " separator) and record it as gemini fields."""
    draft = scan.draft.model_copy()
    fields = dict(scan.fields)
    describe, medicines = text.get("describe", ""), text.get("medicines", "")
    if describe:
        draft.chief_complaint = "; ".join(p for p in (draft.chief_complaint, describe) if p)
        fields["describe"] = FieldGuess(value=describe, confidence=0.5, source="gemini", note=GEMINI_NOTE)
    if medicines:
        draft.current_medications = "; ".join(p for p in (draft.current_medications, medicines) if p)
        fields["medicines"] = FieldGuess(value=medicines, confidence=0.5, source="gemini", note=GEMINI_NOTE)
    warnings = [w for w in scan.warnings if not w.startswith("Handwriting in ")]
    return scan.model_copy(update={"draft": draft, "fields": fields, "warnings": warnings})


@router.post("/scan", response_model=FormScan)
async def scan_form(
    file: UploadFile = File(...),  # noqa: B008 (FastAPI idiom)
    lang: str = Form("en"),
) -> FormScan:
    """Read a photo of a filled paper form into a draft. 413 if too large, 422 if unreadable.

    ``lang`` (en, hi, te) is the console's language: ticked phrases are worded in it where triage allows."""
    cfg = _form_cfg()
    settings = get_settings()
    limit = int(cfg["read"]["max_image_bytes"])
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"image is over {limit // 1_000_000} MB")
    try:
        lang = lang if lang in LANGS else "en"
        scan: FormScan = await run_in_threadpool(read_form, data, cfg, lang)
    except ImageTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail="not a readable image (send a JPEG or PNG photo)"
        ) from exc

    if not available(settings):
        return scan
    if not scan.template_found:
        result = await _gemini(read_any_form, data, settings=settings)
        if result is None:
            return scan
        warnings = [ANY_FORM_WARNING]
        if result.unreadable:
            warnings.append("Not read: " + ", ".join(f.replace("_", " ") for f in result.unreadable))
        return FormScan(template_found=False, fields=result.fields, draft=result.draft, warnings=warnings)

    crops = {name: _png(url) for name, url in scan.crops.items()}
    text = await _gemini(read_handwriting, crops, settings=settings)
    if text is None:
        if any(w.startswith("Handwriting in ") for w in scan.warnings):
            return scan  # the offline warning already says which boxes to check
        return scan.model_copy(update={"warnings": [*scan.warnings, HANDWRITING_UNREAD]})
    return _add_handwriting(scan, text)
