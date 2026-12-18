"""F10 input quality score, out-of-distribution warning, contradiction checker (01-LAPTOP-1-SPEC.md F10).

``assess_quality(record, result, cfg)`` reads what the pipeline already produced (vital states,
``usable_count``, ``is_junk``, the language, the top similar fitting case) plus the form, and returns a
0-100 score with a band, the items that cost points, the contradictions found by the declarative rules of
``config/features/quality.yaml``, and whether the complaint is unusual (top-1 similarity below the holdout's
1st percentile, ``tools/quality_reference.py``). It never changes a level: it tells the nurse what to check.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field

from nexus.contracts import IntakeRecord, TriageResult, VitalName

Severity = Literal["info", "warn", "alert"]
VITALS = ("bp", "pulse_bpm", "temp_c", "spo2_pct")
READINGS: dict[str, tuple[VitalName, ...]] = {
    "bp": ("bp_systolic", "bp_diastolic"), "pulse_bpm": ("pulse_bpm",), "temp_c": ("temp_c",), "spo2_pct": ("spo2_pct",),
}  # fmt: skip
VITAL_LABEL = {"bp": "BP", "pulse_bpm": "pulse", "temp_c": "temperature", "spo2_pct": "SpO2"}
VITAL_FIELDS = {"bp": ["bp_systolic", "bp_diastolic"], "pulse_bpm": ["pulse_bpm"], "temp_c": ["temp_c"],
                "spo2_pct": ["spo2_pct"]}  # fmt: skip
CONDITIONS = {
    "sex", "pregnant", "arrival_mode", "age_outside", "age_months_set", "age_years_min",
    "diastolic_ge_systolic", "fever_in_text", "temp_below", "level1_sign", "child_words",
}  # fmt: skip
POOR_LOW_LEVEL = "Check the form before accepting: a low-quality form can hide an emergency"


class QualityItem(BaseModel):
    code: str
    severity: Severity
    message: str
    penalty: float = 0.0
    fields: list[str] = Field(default=[], description="form fields to ring for the nurse to check")


class Contradiction(BaseModel):
    id: str
    message: str
    fields: list[str]


class OodCheck(BaseModel):
    similarity: float | None = Field(description="top-1 similar fitting case; null when not computed")
    threshold: float
    unusual: bool
    note: str = ""


class QualityReport(BaseModel):
    visit_id: str
    score: float = Field(description="0-100; it never changes the level")
    band: Literal["good", "check", "poor"]
    items: list[QualityItem]
    contradictions: list[Contradiction]
    ood: OodCheck


def _num(value: float | None) -> str:
    return "" if value is None else f"{value:g}"


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def _has_word(text: str, words: list[str]) -> bool:
    found = set(_words(text))
    return any(w.lower() in found if re.fullmatch(r"\w+", w) else w.lower() in text.lower() for w in words)


def _facts(record: IntakeRecord, result: TriageResult, cfg: dict[str, Any]) -> dict[str, Any]:
    temp = result.vitals.readings.get("temp_c")
    text = f"{result.text.original} {result.text.normalised}"
    fever_flag = any("FEVER" in h.code for h in [*result.text.flags, *result.text.candidate_flags])
    return {
        "sex": record.sex,
        "pregnant": record.pregnant,
        "arrival_mode": record.arrival_mode,
        "age": record.age,
        "age_years": record.age_years,
        "age_months": record.age_months,
        "sys": record.bp_systolic,
        "dia": record.bp_diastolic,
        "temp": temp.value if temp is not None else None,
        "fever_in_text": result.text.fever_days is not None
        or fever_flag
        or _has_word(text, cfg.get("fever_words", [])),
        "level1_signs": set(result.text.level1_signs),
        "child_words": _has_word(text, cfg.get("child_words", [])),
    }


def _holds(key: str, want: Any, f: dict[str, Any]) -> bool:
    if key in ("sex", "pregnant", "arrival_mode"):
        return bool(f[key] == want)
    if key == "age_outside":
        lo, hi = want
        return bool(f["age"] < lo or f["age"] > hi)
    if key == "age_months_set":
        return (f["age_months"] is not None) == bool(want)
    if key == "age_years_min":
        return bool(f["age_years"] >= want)
    if key == "diastolic_ge_systolic":
        both = f["sys"] is not None and f["dia"] is not None and f["sys"] > 0 and f["dia"] > 0
        return (both and f["dia"] >= f["sys"]) == bool(want)
    if key == "fever_in_text":
        return bool(f["fever_in_text"]) == bool(want)
    if key == "temp_below":
        return f["temp"] is not None and bool(f["temp"] < want)
    if key == "level1_sign":
        return want in f["level1_signs"]
    if key == "child_words":
        return bool(f["child_words"]) == bool(want)
    raise ValueError(f"quality.yaml: unknown contradiction condition {key!r} (known: {sorted(CONDITIONS)})")


def contradictions(record: IntakeRecord, result: TriageResult, cfg: dict[str, Any]) -> list[Contradiction]:
    """Every rule of ``quality.yaml: contradictions`` whose ``when`` conditions all hold."""
    facts = _facts(record, result, cfg)
    words = {"age": _num(facts["age"]), "age_years": facts["age_years"], "sys": _num(facts["sys"]),
             "dia": _num(facts["dia"]), "temp": _num(facts["temp"])}  # fmt: skip
    found = []
    for rule in cfg.get("contradictions", []):
        if all(_holds(k, v, facts) for k, v in rule["when"].items()):
            found.append(
                Contradiction(
                    id=rule["id"], message=rule["say"].format(**words), fields=list(rule.get("fields", []))
                )
            )
    return found


def _vital_items(result: TriageResult, w: dict[str, Any]) -> list[QualityItem]:
    rd = result.vitals.readings
    items = []
    for name in VITALS:
        readings = [rd.get(n) for n in READINGS[name]]
        states = {r.state for r in readings if r is not None} or {"missing"}
        label, fields = VITAL_LABEL[name], VITAL_FIELDS[name]
        if "implausible" in states:
            raw = " / ".join(_num(r.raw) for r in readings if r is not None)
            items.append(QualityItem(code=f"Q.IMPLAUSIBLE.{name}", severity="alert", fields=fields,
                                     penalty=float(w.get("implausible_vital", 10)),
                                     message=f"{label} {raw} is not a possible reading: re-measure"))  # fmt: skip
        elif "missing" in states:
            items.append(QualityItem(code=f"Q.MISSING.{name}", severity="warn", fields=fields,
                                     penalty=float(w.get("missing_vital", 10)), message=f"{label} not recorded"))  # fmt: skip
        elif "recovered" in states:
            note = "; ".join(dict.fromkeys(r.note for r in readings if r is not None and r.note))  # BP: once
            items.append(QualityItem(code=f"Q.RECOVERED.{name}", severity="info", fields=fields,
                                     message=f"{label} read as a typo: {note}"))  # fmt: skip
    return items


def _complaint_items(result: TriageResult, w: dict[str, Any], cfg: dict[str, Any]) -> list[QualityItem]:
    text = result.text.original.strip()
    field = ["chief_complaint"]
    if not text:
        return [QualityItem(code="Q.COMPLAINT_EMPTY", severity="alert", fields=field,
                            penalty=float(w.get("empty_complaint", 35)), message="No complaint written")]  # fmt: skip
    items = []
    if result.text.is_junk:
        items.append(QualityItem(code="Q.COMPLAINT_JUNK", severity="alert", fields=field,
                                 penalty=float(w.get("junk_complaint", 35)),
                                 message=f'Complaint "{text}" says nothing clinical: ask what the problem is'))  # fmt: skip
    elif len(_words(text)) < int(cfg.get("short_complaint_words", 3)):
        items.append(QualityItem(code="Q.COMPLAINT_SHORT", severity="warn", fields=field,
                                 penalty=float(w.get("short_complaint", 10)),
                                 message="Complaint is very short: a few more words help"))  # fmt: skip
    if result.text.language == "unknown":
        items.append(QualityItem(code="Q.LANGUAGE_UNKNOWN", severity="warn", fields=field,
                                 penalty=float(w.get("unknown_language", 10)),
                                 message="Language not recognised: the red-flag phrase list may miss words"))  # fmt: skip
    return items


def _ood(result: TriageResult, cfg: dict[str, Any]) -> OodCheck:
    threshold = float(cfg.get("ood_similarity_threshold", 0.0))
    if result.model.blend_method == "stub":
        return OodCheck(similarity=None, threshold=threshold, unusual=False, note="no trained models loaded")
    if result.explanation is None:
        return OodCheck(similarity=None, threshold=threshold, unusual=False, note="explanation not computed")
    cases = result.explanation.similar_cases
    similarity = cases[0].similarity if cases else 0.0
    return OodCheck(similarity=round(similarity, 4), threshold=threshold, unusual=similarity < threshold)


def assess_quality(record: IntakeRecord, result: TriageResult, cfg: dict[str, Any]) -> QualityReport:
    """The form's quality report (``cfg`` is ``config/features/quality.yaml``). Never changes a level."""
    w: dict[str, Any] = cfg.get("weights", {})
    items = _vital_items(result, w) + _complaint_items(result, w, cfg)
    ood = _ood(result, cfg)
    if ood.unusual:
        items.append(QualityItem(code="Q.OOD", severity="warn", fields=["chief_complaint"],
                                 penalty=float(w.get("out_of_distribution", 20)),
                                 message=f"Unusual complaint: less like our fitting data than 99% of real ones "
                                         f"(similarity {ood.similarity:g} < {ood.threshold:g}); read it yourself"))  # fmt: skip
    found = contradictions(record, result, cfg)
    for c in found:
        items.append(QualityItem(code=c.id, severity="warn", message=c.message, fields=c.fields,
                                 penalty=float(w.get("contradiction", 10))))  # fmt: skip
    score = max(0.0, 100.0 - sum(i.penalty for i in items))
    bands = cfg.get("bands", {"good": 80, "check": 50})
    band: Literal["good", "check", "poor"] = (
        "good" if score >= bands["good"] else "check" if score >= bands["check"] else "poor"
    )
    if band == "poor" and str(result.level) in ("3", "4", "5"):
        items.insert(0, QualityItem(code="Q.POOR_LOW_LEVEL", severity="alert", message=POOR_LOW_LEVEL))
    return QualityReport(
        visit_id=result.visit_id, score=score, band=band, items=items, contradictions=found, ood=ood
    )
