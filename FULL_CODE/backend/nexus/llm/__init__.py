"""Optional LLM layer, Wave 3, off by default (Part C spec "Optional LLM layer").

Outside the decision path: nothing in ``nexus.pipeline`` imports this package. Two uses, both returning
``None`` when the layer is off (``LLM_ENABLED`` unset/false), no key or server is available, a call
exceeds ``llm.yaml: timeout_s`` (1.5 s), or the reply fails its JSON-schema check; the UI then hides the
feature:

- ``translate_reasons(reasons, "hi" | "te", cfg)``: explanation lines in Hindi/Telugu for the nurse;
- ``ask_primer(question, cfg)``: an answer from ``triage_primer.md`` citing section numbers;
- ``transcribe(audio, filename, cfg)``: voice intake (Whisper on Groq), text for the nurse to check;
- ``read_handwriting(crops, cfg)`` / ``read_any_form(image, cfg)``: paper form scan (Gemini vision), a draft
  for the nurse to check (synthetic forms only on the free tier).

Both take and return plain text, so the LLM can never change a level, a flag or a department.
Providers: Groq, Gemini (synthetic data only), Ollama (local), tried in ``llm.yaml: providers`` order.
"""

from __future__ import annotations

from nexus.llm.providers import enabled
from nexus.llm.qa import PrimerAnswer, ask_primer
from nexus.llm.translate import translate_reasons
from nexus.llm.vision import AnyFormResult, read_any_form, read_handwriting
from nexus.llm.voice import transcribe

__all__ = [
    "AnyFormResult",
    "PrimerAnswer",
    "ask_primer",
    "enabled",
    "read_any_form",
    "read_handwriting",
    "transcribe",
    "translate_reasons",
]
