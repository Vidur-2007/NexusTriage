"""Paper form scan, Gemini side: handwriting in the form's boxes, and a photo of ANY paper intake form.

Follows ``voice.py``: off unless ``LLM_ENABLED``; the key comes only from the environment or
``backend/.env`` (``providers._env``), is sent only in the ``x-goog-api-key`` header and is never logged;
the reply must pass ``guard.check``; any failure returns ``None``; answers are cached by SHA-256.

- ``read_handwriting(crops, cfg)``: the text written in the ``describe`` and ``medicines`` boxes.
- ``read_any_form(image, cfg)``: a draft from a photo of a form without our corner markers.

Both only pre-fill the console's intake form for the nurse to check. Neither sets a level, flag or
department, and nothing in ``nexus.pipeline`` imports this module. Gemini's free tier may use what it is
sent, so only synthetic forms may be sent while on the free tier (``docs/limitations.md``).
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import re
from collections import OrderedDict
from typing import Any

import httpx
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field

from nexus.config import Settings
from nexus.llm import guard
from nexus.llm.providers import _env, enabled
from nexus.scan.models import FieldGuess, IntakeDraft

log = logging.getLogger(__name__)

PROMPT_VERSION = 1
MAX_TEXT_CHARS = 500
BOXES = ("describe", "medicines")
DRAFT_FIELDS = tuple(IntakeDraft.model_fields)
VITALS = ("bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct")
TEXT_FIELDS = ("chief_complaint", "known_conditions", "current_medications")
ARRIVAL_MODES = ("walk-in", "brought by family", "ambulance-referred")

HANDWRITING_SYSTEM = (
    "You transcribe handwriting from boxes cut out of a hospital intake form that a patient filled in. "
    "Each image is labelled with its box name. Transcribe exactly what is handwritten: English, Telugu, "
    "Hindi or a mix. Keep the patient's own words and spelling. After any Telugu or Hindi text, add a "
    "transliteration in Latin script in square brackets. Return an empty string for an empty box. "
    "Do not diagnose, explain, correct, summarise or add any word that is not written."
)
ANY_FORM_SYSTEM = (
    "You extract fields from a photo of a patient intake form. Extract only what is written on this form. "
    "Use null when a field is not on the form or cannot be read; list those field names in 'unreadable'. "
    "Vital signs only if they are written on the form. Never guess, infer or fill in a typical value. "
    "confidence is 0 to 1: how sure you are that the value is exactly what is written. "
    "sex is M, F or Other; pregnant is Y, N or unknown; arrival_mode is one of: walk-in, "
    "brought by family, ambulance-referred. Copy complaint, conditions and medicines in the patient's words."
)

_HANDWRITING_GUARD: dict[str, Any] = {
    "type": "object",
    "required": list(BOXES),
    "properties": {b: {"type": "string", "maxLength": 4000} for b in BOXES},
}
_HANDWRITING_RESPONSE: dict[str, Any] = {
    "type": "OBJECT",
    "required": list(BOXES),
    "properties": {b: {"type": "STRING"} for b in BOXES},
}
_FIELD_GUARD: dict[str, Any] = {
    "type": "object",
    "properties": {"confidence": {"type": "number"}},
}
_ANY_FORM_GUARD: dict[str, Any] = {
    "type": "object",
    "properties": {
        **dict.fromkeys(DRAFT_FIELDS, _FIELD_GUARD),
        "unreadable": {"type": "array", "items": {"type": "string"}, "maxItems": 40},
    },
}
_ANY_FORM_RESPONSE: dict[str, Any] = {
    "type": "OBJECT",
    "required": [*DRAFT_FIELDS, "unreadable"],
    "properties": {
        **{
            f: {
                "type": "OBJECT",
                "required": ["value", "confidence"],
                "properties": {
                    "value": {"type": "STRING", "nullable": True},
                    "confidence": {"type": "NUMBER"},
                },
            }
            for f in DRAFT_FIELDS
        },
        "unreadable": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
}

_cache: OrderedDict[str, Any] = OrderedDict()


class AnyFormResult(BaseModel):
    """What Gemini read from a non-template form, after validation (source ``gemini``)."""

    fields: dict[str, FieldGuess] = Field(default_factory=dict)
    draft: IntakeDraft = Field(default_factory=IntakeDraft)
    unreadable: list[str] = Field(default_factory=list)


def _spec(cfg: Settings) -> dict[str, Any]:
    spec: dict[str, Any] = cfg.intake_form.get("vision", {})
    return spec


def available(cfg: Settings) -> bool:
    """Layer on, a ``vision:`` block in intake_form.yaml and a Gemini key: a call would be attempted."""
    spec = _spec(cfg)
    return bool(enabled(cfg) and spec and _env(str(spec.get("key_env", "GEMINI_API_KEY"))))


def _call(
    parts: list[dict[str, Any]],
    system: str,
    response_schema: dict[str, Any],
    guard_schema: dict[str, Any],
    cfg: Settings,
    client: httpx.Client | None,
) -> Any | None:
    """One generateContent call; the guarded JSON, or None. Cached by SHA-256 of model, prompt and parts."""
    spec = _spec(cfg)
    if not spec or not enabled(cfg):
        return None
    key = _env(str(spec.get("key_env", "GEMINI_API_KEY")))
    if not key:
        return None
    model = str(spec.get("model", "gemini-3.8-flash"))
    raw = json.dumps([PROMPT_VERSION, model, system, parts], sort_keys=True, ensure_ascii=False)
    digest = hashlib.sha256(raw.encode("utf-8")).hexdigest()
    if digest in _cache:
        _cache.move_to_end(digest)
        return _cache[digest]
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": parts}],
        # No temperature: current Flash models removed the sampling parameters.
        "generationConfig": {
            "maxOutputTokens": int(spec.get("max_output_tokens", 800)),
            "responseMimeType": "application/json",
            "responseSchema": response_schema,
        },
    }
    own = client is None
    http = client or httpx.Client(timeout=float(spec.get("timeout_s", 20.0)))
    try:
        resp = http.post(str(spec["url"]).format(model=model), json=body, headers={"x-goog-api-key": key})
        resp.raise_for_status()
        reply = resp.json()["candidates"][0]["content"]["parts"]
        text = "".join(str(p.get("text", "")) for p in reply if not p.get("thought"))
        value = guard.check(text, guard_schema)
    except (httpx.HTTPError, KeyError, IndexError, TypeError, AttributeError, ValueError) as exc:
        log.info("gemini vision skipped: %s", type(exc).__name__)  # never the key, never the reply
        return None
    finally:
        if own:
            http.close()
    _cache[digest] = value
    while len(_cache) > int(cfg.llm.get("cache_max_entries", 512)):
        _cache.popitem(last=False)
    return value


def _clean_text(value: Any) -> str:
    return " ".join(str(value).split())[:MAX_TEXT_CHARS] if value is not None else ""


def _image_part(data: bytes, mime: str) -> dict[str, Any]:
    return {"inlineData": {"mimeType": mime, "data": base64.b64encode(data).decode("ascii")}}


def read_handwriting(
    crops: dict[str, bytes], cfg: Settings, *, client: httpx.Client | None = None
) -> dict[str, str] | None:
    """Text written in each box (``describe``, ``medicines``; "" when empty), or ``None`` if unavailable."""
    boxes = [b for b in BOXES if crops.get(b)]
    if not boxes:
        return None
    parts: list[dict[str, Any]] = []
    for name in boxes:
        parts.append({"text": f"Box: {name}"})
        parts.append(_image_part(crops[name], "image/png"))
    value = _call(parts, HANDWRITING_SYSTEM, _HANDWRITING_RESPONSE, _HANDWRITING_GUARD, cfg, client)
    if value is None:
        return None
    return {b: _clean_text(value.get(b, "")) if b in boxes else "" for b in BOXES}


# ------------------------------------------------------------------------------------- any form


def _shrink_jpeg(image: bytes, max_side: int) -> bytes | None:
    try:
        img = ImageOps.exif_transpose(Image.open(io.BytesIO(image))).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return None
    img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


_NUMBER = re.compile(r"^\s*(\d{1,3}(?:\.\d+)?)\s*(%|bpm|/min|mmhg|°c|c|kg|yrs?|years?|months?|m)?\s*$", re.I)
_SEX = {"m": "M", "male": "M", "f": "F", "female": "F", "other": "Other"}
_PREGNANT = {"y": "Y", "yes": "Y", "n": "N", "no": "N", "unknown": "unknown", "not sure": "unknown"}


def _number(value: str) -> float | None:
    m = _NUMBER.match(value)
    return float(m.group(1)) if m else None


def _validate(name: str, value: str, cfg: Settings) -> tuple[str | None, str]:
    """(clean value, note). None with a note when the value is out of range or not an allowed option."""
    if name in TEXT_FIELDS:
        return (_clean_text(value) or None), ""
    if name in ("sex", "pregnant", "arrival_mode"):
        table = {"sex": _SEX, "pregnant": _PREGNANT, "arrival_mode": {m: m for m in ARRIVAL_MODES}}[name]
        clean = table.get(value.strip().lower())
        return clean, "" if clean else f"dropped: {value!r} is not an allowed option"
    num = _number(value)
    if num is None:
        return None, f"dropped: {value!r} is not a number"
    v = cfg.vitals
    bounds: dict[str, tuple[float, float]] = {
        "age_years": (0, 120),
        "age_months": (0, 23),
        "bp_systolic": v.bp.plausible,
        "bp_diastolic": v.bp.plausible,
        "pulse_bpm": v.pulse_bpm.plausible,
        "temp_c": v.temp_c.plausible,
        "spo2_pct": v.spo2_pct.plausible,
        "weight_kg": (0.5, 250),
    }
    lo, hi = bounds[name]
    if not lo <= num <= hi or (name.startswith("age") and num != int(num)):
        return None, f"dropped: {value} is outside {lo:g}-{hi:g}"
    return (str(int(num)) if num == int(num) else str(num)), ""


def read_any_form(image: bytes, cfg: Settings, *, client: httpx.Client | None = None) -> AnyFormResult | None:
    """Fields Gemini read from a photo of any paper intake form, validated, or ``None`` if unavailable."""
    if not available(cfg):
        return None
    jpeg = _shrink_jpeg(image, int(_spec(cfg).get("max_upload_side_px", 1600)))
    if jpeg is None:
        return None
    parts = [{"text": "The patient intake form:"}, _image_part(jpeg, "image/jpeg")]
    value = _call(parts, ANY_FORM_SYSTEM, _ANY_FORM_RESPONSE, _ANY_FORM_GUARD, cfg, client)
    if value is None:
        return None
    fields: dict[str, FieldGuess] = {}
    draft: dict[str, str] = {}
    unreadable = [str(u) for u in value.get("unreadable", []) if str(u) in DRAFT_FIELDS]
    for name in DRAFT_FIELDS:
        item = value.get(name)
        raw = item.get("value") if isinstance(item, dict) else None
        if raw is None or str(raw).strip() == "":
            continue
        conf = item.get("confidence", 0.0) if isinstance(item, dict) else 0.0
        conf = min(1.0, max(0.0, float(conf))) if isinstance(conf, int | float) else 0.0
        clean, note = _validate(name, str(raw), cfg)
        if clean is None:
            fields[name] = FieldGuess(value=None, confidence=0.0, source="gemini", note=note)
            if name not in unreadable:
                unreadable.append(name)
            continue
        fields[name] = FieldGuess(value=clean, confidence=round(conf, 3), source="gemini")
        draft[name] = clean
    return AnyFormResult(fields=fields, draft=IntakeDraft(**draft), unreadable=unreadable)


def clear_cache() -> None:
    """Forget cached replies (tests)."""
    _cache.clear()


__all__ = ["AnyFormResult", "available", "clear_cache", "read_any_form", "read_handwriting"]
