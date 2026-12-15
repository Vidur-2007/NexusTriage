"""The triage pipeline (master spec Section 4): one record or a whole intake frame.

Stages, in order: vitals.clean_vitals (A) -> text.analyse (C) -> gate.check_assessable (A) ->
rules.rule_floor (A) -> ml.predict (B) -> decide.choose (A) -> departments.route (A) ->
flags.merge (A) -> explain.explain (B, optional).
``triage(rec)`` returns a full ``TriageResult`` with latency and versions; ``triage_frame(df)`` is
the batch path (``ml.predict_frame`` called once, explanations off unless asked).
"""

from __future__ import annotations

import math
import time
from collections.abc import Hashable
from pathlib import Path
from typing import Any

import pandas as pd

from nexus import explain as explain_pkg
from nexus import ml, text
from nexus.config import Settings, get_settings
from nexus.contracts import CleanVitals, IntakeRecord, ModelOutput, TriageResult
from nexus.decide import choose
from nexus.departments import route
from nexus.flags import merge
from nexus.gate import check_assessable
from nexus.rules import rule_floor
from nexus.stubs import stub_status
from nexus.vitals import clean_vitals

_TEXT_COLUMNS = ("chief_complaint", "known_conditions", "current_medications", "pregnant")


def read_intake_csv(path: Path) -> pd.DataFrame:
    """Read an intake CSV: blanks become NaN, text such as "NA" or "None" stays literal."""
    return pd.read_csv(path, keep_default_na=False, na_values=[""], encoding="utf-8")


def _clean_row(row: dict[Hashable, Any]) -> dict[str, Any]:
    out = {str(k): (None if isinstance(v, float) and math.isnan(v) else v) for k, v in row.items()}
    months = out.get("age_months")
    if months is not None:
        out["age_months"] = int(months)
    for key in _TEXT_COLUMNS:
        if out.get(key) is not None:
            out[key] = str(out[key])
    return out


def records_from_frame(df: pd.DataFrame) -> list[IntakeRecord]:
    """Convert an intake frame (pack columns) into validated ``IntakeRecord``s."""
    return [IntakeRecord(**_clean_row(row)) for row in df.to_dict("records")]


def _confidence(level: object, model: ModelOutput) -> float | None:
    if level == "ABSTAIN":
        return None
    if level in (1, 2):
        return round(model.p_emergency, 4)
    cond = {str(k): v for k, v in model.p_level_given_non_emergency.items()}
    return round((1 - model.p_emergency) * cond.get(str(level), 0.0), 4)


def _versions(cfg: Settings, model: ModelOutput) -> dict[str, str]:
    stubs = sorted(name.split(".")[1] for name, is_stub in stub_status().items() if is_stub)
    return {
        "pipeline": cfg.policy.pipeline_version,
        "config": cfg.config_hash,
        "models": model.manifest_version,
        "stubs": ",".join(stubs),
    }


def _run(rec: IntakeRecord, model: ModelOutput | None, cfg: Settings, start: float) -> TriageResult:
    vitals: CleanVitals = clean_vitals(rec, cfg)
    analysis = text.analyse(rec, cfg)
    gate = check_assessable(rec, vitals, analysis, cfg)
    floor = rule_floor(rec, vitals, analysis, cfg)
    model = model or ml.predict(rec, vitals, analysis, floor)
    decision = choose(floor, model, gate, cfg)
    return TriageResult(
        visit_id=rec.visit_id,
        level=decision.level,
        department=route(rec, analysis, model, decision.level, cfg),
        red_flags=merge(analysis, model, vitals, decision.level, cfg),
        confidence=_confidence(decision.level, model),
        vitals=vitals,
        gate=gate,
        text=analysis,
        rule_floor=floor,
        model=model,
        decision=decision,
        explanation=None,
        latency_ms=round((time.perf_counter() - start) * 1000, 3),
        versions=_versions(cfg, model),
    )


def triage(rec: IntakeRecord, *, explain: bool = True) -> TriageResult:
    """Triage one intake record end to end."""
    start = time.perf_counter()
    result = _run(rec, None, get_settings(), start)
    if explain:
        result.explanation = explain_pkg.explain(result, lambda r: triage(r, explain=False))
        result.latency_ms = round((time.perf_counter() - start) * 1000, 3)
    return result


def triage_frame(df: pd.DataFrame, *, explain: bool = False) -> list[TriageResult]:
    """Batch triage of an intake frame; one ``ml.predict_frame`` call for all rows."""
    cfg = get_settings()
    records = records_from_frame(df)
    outputs = ml.predict_frame(df)
    results = []
    for rec, model in zip(records, outputs, strict=True):
        result = _run(rec, model, cfg, time.perf_counter())
        if explain:
            result.explanation = explain_pkg.explain(result, lambda r: triage(r, explain=False))
        results.append(result)
    return results
