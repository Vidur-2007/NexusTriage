"""F44 FHIR R4 export of one triaged visit, built by hand (no FHIR library). Owner: L1.

docs/specs/features/01-LAPTOP-1-SPEC.md F44. A ``Bundle`` of type ``collection`` (a file, not a
transaction: nothing is exchanged with any server) holding an anonymous ``Patient`` (gender and age as
an extension, no name or identifier), the ``Encounter`` (class AMB, arrival time), one vital-signs
``Observation`` per usable cleaned reading (LOINC codes, UCUM units from ``config/features/interop.yaml``),
an ``Observation`` for the triage level, and a ``Flag`` per red flag (code text = the RF code). Every
reference is a ``urn:uuid`` that is the ``fullUrl`` of another entry in the same bundle.
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from nexus.contracts import IntakeRecord, TriageResult

UCUM = "http://unitsofmeasure.org"
LOINC = "http://loinc.org"
_NS = uuid.UUID("6f1c2d64-4a0e-4c43-9d0e-0f5e8f3b7a11")
_GENDER = {"M": "male", "F": "female", "Other": "other"}


def _id(visit_id: str, part: str) -> str:
    return str(uuid.uuid5(_NS, f"{visit_id}/{part}"))


def _when(ts: datetime | str, offset: str) -> str:
    text = ts.isoformat(timespec="seconds") if isinstance(ts, datetime) else str(ts)
    return text if text.endswith("Z") or "+" in text[10:] else f"{text}{offset}"


def _entry(rid: str, resource: dict[str, Any]) -> dict[str, Any]:
    return {"fullUrl": f"urn:uuid:{rid}", "resource": {"id": rid, **resource}}


def _age(rec: IntakeRecord, url: str) -> dict[str, Any]:
    if rec.age_months is not None and rec.age_years < 2:
        value: dict[str, Any] = {"value": rec.age_months, "unit": "months", "system": UCUM, "code": "mo"}
    else:
        value = {"value": rec.age_years, "unit": "years", "system": UCUM, "code": "a"}
    return {"url": url, "valueAge": value}


def fhir_bundle(rec: IntakeRecord, result: TriageResult, level: str, cfg: dict[str, Any]) -> dict[str, Any]:
    """The visit as a FHIR R4 collection Bundle (JSON-ready dict)."""
    offset = str(cfg.get("timezone_offset", "+05:30"))
    vid = rec.visit_id
    when = _when(rec.arrival_ts, offset)
    pid, eid = _id(vid, "patient"), _id(vid, "encounter")
    patient_ref, encounter_ref = {"reference": f"urn:uuid:{pid}"}, {"reference": f"urn:uuid:{eid}"}
    entries = [
        _entry(pid, {
            "resourceType": "Patient",
            "gender": _GENDER.get(rec.sex, "unknown"),
            "extension": [_age(rec, str(cfg.get("age_extension_url", "urn:nexus:patient-age")))],
        }),
        _entry(eid, {
            "resourceType": "Encounter",
            "status": "triaged",
            "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "AMB", "display": "ambulatory"},
            "subject": patient_ref,
            "period": {"start": when},
            "hospitalization": {"admitSource": {"text": rec.arrival_mode}},
            "reasonCode": [{"text": rec.chief_complaint}] if rec.chief_complaint else [],
        }),
    ]  # fmt: skip
    vitals: dict[str, dict[str, str]] = cfg.get("vitals", {})
    for name, spec in vitals.items():
        reading = result.vitals.readings.get(name)  # type: ignore[call-overload]
        if reading is None or reading.value is None or reading.state not in ("ok", "recovered"):
            continue
        entries.append(_entry(_id(vid, name), {
            "resourceType": "Observation",
            "status": "final",
            "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/observation-category", "code": "vital-signs"}]}],
            "code": {"coding": [{"system": LOINC, "code": spec["loinc"], "display": spec["display"]}], "text": spec["display"]},
            "subject": patient_ref,
            "encounter": encounter_ref,
            "effectiveDateTime": when,
            "valueQuantity": {"value": reading.value, "unit": spec["unit"], "system": UCUM, "code": spec["ucum"]},
            **({"note": [{"text": reading.note}]} if reading.note else {}),
        }))  # fmt: skip
    label = "send to nurse now (no level)" if level == "ABSTAIN" else f"Level {level}"
    entries.append(_entry(_id(vid, "triage-level"), {
        "resourceType": "Observation",
        "status": "final",
        "code": {"text": "Triage level (Nexus Triage, 1 = most urgent, 5 = least)"},
        "subject": patient_ref,
        "encounter": encounter_ref,
        "effectiveDateTime": when,
        "valueCodeableConcept": {"text": label},
        "note": [{"text": f"Department: {result.department or 'nurse to decide'}. Decision support only; the nurse decides."}],
    }))  # fmt: skip
    for code in result.red_flags:
        entries.append(_entry(_id(vid, f"flag/{code}"), {
            "resourceType": "Flag",
            "status": "active",
            "code": {"text": code},
            "subject": patient_ref,
            "encounter": encounter_ref,
            "period": {"start": when},
        }))  # fmt: skip
    return {
        "resourceType": "Bundle",
        "id": _id(vid, "bundle"),
        "type": "collection",
        "timestamp": _when(datetime.now().replace(microsecond=0), offset),
        "entry": entries,
    }
