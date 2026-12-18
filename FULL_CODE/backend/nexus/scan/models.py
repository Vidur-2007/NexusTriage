"""What the paper-form reader returns (mirrored in ``web/src/api/types.ts``).

A ``FormScan`` is a draft for the nurse, never a triage: every field carries how sure the reader is, and
nothing is invented when a mark can't be read. Vitals come from the staff section of the form (measured
first); blank there means not measured.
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
    """The console intake form's fields as strings ("" = not read). ``weight_kg`` is shown to the nurse
    but is not part of the triage record (``IntakeRecord`` has no weight)."""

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
    weight_kg: str = ""


class FormScan(BaseModel):
    template_found: bool
    # every digit group (vitals, weight, age, months, days) and choice group; "describe"/"medicines" from Gemini
    fields: dict[str, FieldGuess] = Field(default_factory=dict)
    ticked: dict[str, list[str]] = Field(default_factory=dict)  # tick group -> item keys, in form order
    # "group.key" -> the printed label per language ({"en", "hi", "te"}), for every ticked item
    tick_labels: dict[str, dict[str, str]] = Field(default_factory=dict)
    draft: IntakeDraft = Field(default_factory=IntakeDraft)
    crops: dict[str, str] = Field(default_factory=dict)  # handwriting box -> PNG data URL
    page_preview: str = ""  # small JPEG data URL of the straightened page
    warnings: list[str] = Field(default_factory=list)
