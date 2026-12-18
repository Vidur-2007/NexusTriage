"""Paper intake form: printable template (``layout``, ``render``) and, later, its photo reader.

The form only pre-fills the console's intake form for the nurse to check: it never triages.
Geometry, thresholds and labels come from ``config/intake_form.yaml`` (``Settings.intake_form``).
"""

from nexus.scan.layout import Element, FormLayout, form_layout
from nexus.scan.render import render_form_html

__all__ = ["Element", "FormLayout", "form_layout", "render_form_html"]
