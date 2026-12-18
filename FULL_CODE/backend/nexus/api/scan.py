"""Paper intake form (``/api/intake-form``): the printable template and its photo reader.

``GET /api/intake-form`` returns the blank A4 form generated from ``config/intake_form.yaml``.
``POST /api/intake-form/scan`` reads a photo of a filled form offline (markers, bubbles, tick-boxes) into
a draft. The scan only pre-fills the console's intake form for the nurse to check; it never triages.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse

from nexus.config import get_settings
from nexus.scan import FormScan, ImageTooLargeError, read_form, render_form_html

router = APIRouter(prefix="/intake-form", tags=["scan"])


def _form_cfg() -> dict[str, Any]:
    cfg = get_settings().intake_form
    if not cfg:
        raise HTTPException(status_code=404, detail="config/intake_form.yaml is missing")
    return cfg


@router.get("", response_class=HTMLResponse)
def intake_form() -> HTMLResponse:
    """The blank paper intake form (print at 100% on A4)."""
    return HTMLResponse(render_form_html(_form_cfg()))


@router.post("/scan", response_model=FormScan)
async def scan_form(file: UploadFile = File(...)) -> FormScan:  # noqa: B008 (FastAPI idiom)
    """Read a photo of a filled paper form into a draft (offline). 413 if too large, 422 if unreadable."""
    cfg = _form_cfg()
    limit = int(cfg["read"]["max_image_bytes"])
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"image is over {limit // 1_000_000} MB")
    try:
        return await run_in_threadpool(read_form, data, cfg)
    except ImageTooLargeError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422, detail="not a readable image (send a JPEG or PNG photo)"
        ) from exc
