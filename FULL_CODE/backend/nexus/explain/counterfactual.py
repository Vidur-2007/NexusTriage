"""Bounded input-sensitivity reruns through the actual safety rules and decision pipeline."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any

from nexus.config import Settings
from nexus.contracts import Counterfactual, IntakeRecord, TriageResult
from nexus.explain.shap_merge import VITALS
from nexus.ml.request_context import RECORDS


def counterfactuals(
    rec: IntakeRecord, result: TriageResult, rerun: Callable[[IntakeRecord], TriageResult], cfg: Settings
) -> list[Counterfactual]:
    started = time.perf_counter()
    budget = float(cfg.models.get("counterfactual_budget_ms", 100)) / 1000
    maximum = int(cfg.models.get("counterfactual_max", 3))
    defaults = cfg.models.get(
        "counterfactual_normals",
        {"bp_systolic": 120, "bp_diastolic": 80, "pulse_bpm": 80, "temp_c": 37, "spo2_pct": 98},
    )
    edits: list[tuple[str, dict[str, Any]]] = []
    for field, normal in defaults.items():
        if any(field in hit.inputs for hit in result.rule_floor.hits):
            raw = getattr(rec, field)
            if raw is not None and raw != normal:
                title, unit = VITALS.get(field, (field, ""))
                reading = result.vitals.readings.get(field)
                shown = reading.value if reading is not None and reading.value is not None else raw
                edits.append((f"{title} {shown:g}{unit} → {normal:g}{unit}", {field: normal}))
    for hit in result.text.flags:
        if hit.span and result.text.original[hit.span[0] : hit.span[1]]:
            start, end = hit.span
            complaint = result.text.original[:start] + " " + result.text.original[end:]
            edits.append(
                (f"remove phrase '{result.text.original[start:end]}'", {"chief_complaint": complaint})
            )
    found: list[Counterfactual] = []
    last_duration = 0.0
    for description, change in edits:
        elapsed = time.perf_counter() - started
        if len(found) >= maximum or elapsed + last_duration >= budget:
            break
        token = RECORDS.set(RECORDS.get())
        before = time.perf_counter()
        try:
            modified = rec.model_copy(update=change)
            candidate = rerun(modified)
        finally:
            RECORDS.reset(token)
        last_duration = time.perf_counter() - before
        if candidate.model.manifest_version != result.model.manifest_version:
            continue
        if candidate.level == result.level:
            continue
        if isinstance(candidate.level, int) and candidate.level > candidate.rule_floor.max_allowed_level:
            continue
        note = "Input-sensitivity example, not a treatment recommendation."
        if isinstance(candidate.level, int) and candidate.level > result.rule_floor.max_allowed_level:
            note += (
                f" Rule floor changed from {result.rule_floor.max_allowed_level} to "
                f"{candidate.rule_floor.max_allowed_level} because the input changed."
            )
        found.append(Counterfactual(change=description, new_level=candidate.level, note=note))
    return found
