"""Paper intake form (``/api/intake-form``): the printable template and, later, its photo reader.

``GET /api/intake-form`` returns the blank A4 form generated from ``config/intake_form.yaml``. The scan
only pre-fills the console's intake form for the nurse to check; it never triages.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from nexus.config import get_settings
from nexus.scan import render_form_html

router = APIRouter(prefix="/intake-form", tags=["scan"])


@router.get("", response_class=HTMLResponse)
def intake_form() -> HTMLResponse:
    """The blank paper intake form (print at 100% on A4)."""
    cfg = get_settings().intake_form
    if not cfg:
        raise HTTPException(status_code=404, detail="config/intake_form.yaml is missing")
    return HTMLResponse(render_form_html(cfg))
