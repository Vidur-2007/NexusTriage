"""Paper intake form: printable template (``layout``, ``render``) and its offline photo reader (``reader``).

The form only pre-fills the console's intake form for the nurse to check: it never triages.
Geometry, thresholds and labels come from ``config/intake_form.yaml`` (``Settings.intake_form``).
"""

from nexus.scan.layout import Element, FormLayout, form_layout
from nexus.scan.models import FieldGuess, FormScan, IntakeDraft
from nexus.scan.reader import ImageTooLargeError, read_form
from nexus.scan.render import render_form_html

__all__ = [
    "Element",
    "FieldGuess",
    "FormLayout",
    "FormScan",
    "ImageTooLargeError",
    "IntakeDraft",
    "form_layout",
    "read_form",
    "render_form_html",
]
