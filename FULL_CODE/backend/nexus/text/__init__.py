"""STUB owned by Part C. Replace on branch part-c/language-sim.

Public function: ``analyse(rec, cfg) -> TextAnalysis`` (master spec Sections 4 and 7).
Stub behaviour: lowercase/strip the complaint, ``is_junk`` from the 20 uninformative strings,
no flags, ``context.age_band`` from age, every other field empty/None.
The 20-string junk list is exact: with ``vitals.usable_count <= 1`` it reproduces
``train_labels.assessable`` on all 21,455 training rows (primer Section 7). Keep it when replacing.
"""

from __future__ import annotations

from typing import Literal

from nexus.config import Settings
from nexus.contracts import ContextFlags, IntakeRecord, TextAnalysis

AgeBand = Literal["<3m", "<1y", "<5y", "<8y", "<12y", "<15y", "<16y", ">=16y"]

# The 20 uninformative complaints (lowercased, stripped). "" covers blank cells; "nan" covers a
# blank cell that was stringified upstream.
JUNK_STRINGS: frozenset[str] = frozenset(
    {
        "",
        "-",
        "--",
        ".",
        "....",
        "?",
        "??",
        "na",
        "nan",
        "xx",
        "asdf",
        "opd",
        "opd ticket",
        "same",
        "check",
        "dikhana hai",
        "dr ko dikhana hai",
        "doctor se milna hai",
        "pt lang not understood",
        "patient not able to explain",
    }
)

# Upper bound (years, exclusive) of each age band, in order.
_AGE_BANDS: tuple[tuple[float, AgeBand], ...] = (
    (0.25, "<3m"),
    (1.0, "<1y"),
    (5.0, "<5y"),
    (8.0, "<8y"),
    (12.0, "<12y"),
    (15.0, "<15y"),
    (16.0, "<16y"),
)


def age_band(age_years: float) -> AgeBand:
    """Map an age in years (months/12 for infants) to the ContextFlags age band."""
    for upper, band in _AGE_BANDS:
        if age_years < upper:
            return band
    return ">=16y"


def analyse(rec: IntakeRecord, cfg: Settings) -> TextAnalysis:
    """Stub text analysis: junk detection and age band only (Part C replaces this)."""
    original = rec.chief_complaint or ""
    normalised = original.lower().strip()
    return TextAnalysis(
        original=original,
        normalised=normalised,
        language="unknown",
        is_junk=normalised in JUNK_STRINGS,
        context=ContextFlags(age_band=age_band(rec.age), pregnant=rec.pregnant == "Y"),
        flags=[],
        candidate_flags=[],
        level1_signs=[],
        negated=[],
        fever_days=None,
        complaint_category="",
        specialty_locked=False,
        dept_hint=None,
        resource_estimate=None,
        resource_evidence=[],
    )


__all__ = ["JUNK_STRINGS", "age_band", "analyse"]
