"""F48 medicines from a prescription photo (LLM layer on only). Owner: L1.

docs/specs/features/01-LAPTOP-1-SPEC.md F48. Reuses ``nexus.llm.vision`` (same Gemini call, key handling,
guard, cache and image shrinking) with a prescription prompt: the medicine names and doses written on
the paper, nothing else. The result only pre-fills ``current_medications`` as a draft for the nurse to
check; it never sets a level, flag or department. Off (``None``) unless the vision layer is available.
Only synthetic or blank prescriptions may be sent while on Gemini's free tier.
"""

from __future__ import annotations

from typing import Any

import httpx
from pydantic import BaseModel

from nexus.config import Settings
from nexus.llm.vision import _call, _clean_text, _image_part, _shrink_jpeg, _spec, available

SYSTEM = (
    "You read a photo of a doctor's prescription. List each medicine written on it with its strength "
    "and how often, exactly as written (for example 'amoxicillin 500 mg TDS'). Copy names as written, "
    "including brand names. Do not add, explain, correct or guess a medicine that is not written. "
    "confidence is 0 to 1: how sure you are the line is exactly what is written. "
    "Set unreadable to true if the photo is not a prescription or nothing can be read."
)
_RESPONSE: dict[str, Any] = {
    "type": "OBJECT",
    "required": ["medicines", "unreadable"],
    "properties": {
        "medicines": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "required": ["line", "confidence"],
                "properties": {"line": {"type": "STRING"}, "confidence": {"type": "NUMBER"}},
            },
        },
        "unreadable": {"type": "BOOLEAN"},
    },
}
_GUARD: dict[str, Any] = {
    "type": "object",
    "required": ["medicines"],
    "properties": {
        "medicines": {
            "type": "array",
            "maxItems": 20,
            "items": {
                "type": "object",
                "required": ["line"],
                "properties": {
                    "line": {"type": "string", "maxLength": 200},
                    "confidence": {"type": "number"},
                },
            },
        },
        "unreadable": {"type": "boolean"},
    },
}


class PrescriptionLine(BaseModel):
    line: str
    confidence: float


class PrescriptionDraft(BaseModel):
    lines: list[PrescriptionLine]
    current_medications: str
    unreadable: bool


def read_prescription(
    image: bytes, cfg: Settings, *, client: httpx.Client | None = None
) -> PrescriptionDraft | None:
    """Medicines Gemini read from a prescription photo, as a draft; ``None`` when off or on any failure."""
    if not available(cfg):
        return None
    jpeg = _shrink_jpeg(image, int(_spec(cfg).get("max_upload_side_px", 1600)))
    if jpeg is None:
        return None
    parts = [{"text": "The prescription:"}, _image_part(jpeg, "image/jpeg")]
    value = _call(parts, SYSTEM, _RESPONSE, _GUARD, cfg, client)
    if value is None:
        return None
    lines: list[PrescriptionLine] = []
    for item in value.get("medicines", []):
        text = _clean_text(item.get("line"))
        conf = item.get("confidence", 0.0)
        if text:
            c = min(1.0, max(0.0, float(conf))) if isinstance(conf, int | float) else 0.0
            lines.append(PrescriptionLine(line=text, confidence=round(c, 3)))
    return PrescriptionDraft(
        lines=lines,
        current_medications="; ".join(x.line for x in lines),
        unreadable=bool(value.get("unreadable", False)) or not lines,
    )
