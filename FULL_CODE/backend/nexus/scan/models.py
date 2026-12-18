"""What the paper-form reader returns (mirrored in ``web/src/api/types.ts``).

A ``FormScan`` is a draft for the nurse, never a triage: every field carries how sure the reader is, vitals
are always empty (the nurse measures them) and nothing is invented when a mark can't be read.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

FieldSource = Literal["marks", "gemini", "none"]


class FieldGuess(BaseModel):
    value: str | None = None
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    source: FieldSource = "none"
    note: str = ""


class IntakeDraft(BaseModel):
    """The console intake form's fields as strings; vitals stay empty."""

    age_years: str = ""
    age_months: str = ""
    sex: str = ""
    pregnant: str = ""
    arrival_mode: str = ""
    chief_complaint: str = ""
    known_conditions: str = ""
    current_medications: str = ""
    bp_systolic: str = ""
    bp_diastolic: str = ""
    pulse_bpm: str = ""
    temp_c: str = ""
    spo2_pct: str = ""


class FormScan(BaseModel):
    template_found: bool
    fields: dict[str, FieldGuess] = Field(
        default_factory=dict
    )  # age_years, age_months, sex, pregnant, arrival_mode, days
    ticked: dict[str, list[str]] = Field(default_factory=dict)  # tick group -> item keys, in form order
    draft: IntakeDraft = Field(default_factory=IntakeDraft)
    crops: dict[str, str] = Field(default_factory=dict)  # handwriting box -> PNG data URL
    page_preview: str = ""  # small JPEG data URL of the straightened page
    warnings: list[str] = Field(default_factory=list)
