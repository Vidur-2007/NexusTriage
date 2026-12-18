"""F46 allergy and medicine checks: a small class dictionary, not an interaction database. Owner: L1.

docs/specs/features/01-LAPTOP-1-SPEC.md F46. Allergies are an extra field stored outside
``IntakeRecord`` (``feature_records`` kind ``intake_extra``) and never reach the models. Two highlights,
both worded "Check with the doctor": an allergy that matches the class of a current medicine, and two
medicines of the same class. Classes and spellings live in ``config/features/meds.yaml``.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel

_SPLIT = re.compile(r"[,;/+\n]|\band\b|\baur\b|\bwith\b")


class Medicine(BaseModel):
    text: str
    classes: list[str]


class MedsHighlight(BaseModel):
    kind: Literal["allergy_class", "duplicate_class"]
    class_id: str
    class_label: str
    items: list[str]
    message: str


class MedsCheck(BaseModel):
    allergies: str
    medicines: list[Medicine]
    highlights: list[MedsHighlight]


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower().replace("-", " ")).split())


def _has(text: str, phrase: str) -> bool:
    return re.search(rf"(?<!\w){re.escape(_norm(phrase))}(?!\w)", text) is not None


def _classes(text: str, classes: dict[str, Any], *, allergy: bool = False) -> list[str]:
    norm = _norm(text)
    out = []
    for cid, spec in classes.items():
        words = list(spec.get("members", [])) + (list(spec.get("allergy_words", [])) if allergy else [])
        if any(_has(norm, w) for w in words):
            out.append(cid)
    return out


def check_meds(medications: str | None, allergies: str, cfg: dict[str, Any]) -> MedsCheck:
    """Classes of each listed medicine and the two highlights (allergy-class match, same class twice)."""
    classes: dict[str, Any] = cfg.get("classes", {})
    wording = str(cfg.get("wording", "Check with the doctor"))
    items = [p.strip() for p in _SPLIT.split(medications or "") if p and p.strip()]
    meds = [Medicine(text=i, classes=_classes(i, classes)) for i in items]
    highlights: list[MedsHighlight] = []
    allergy_classes = _classes(allergies, classes, allergy=True) if allergies.strip() else []
    for cid in allergy_classes:
        hit = [m.text for m in meds if cid in m.classes]
        if hit:
            label = str(classes[cid].get("label", cid))
            msg = f"Allergy: {allergies.strip()}. {', '.join(hit)}: {label}. {wording}."
            highlights.append(
                MedsHighlight(kind="allergy_class", class_id=cid, class_label=label, items=hit, message=msg)
            )
    for cid, spec in classes.items():
        same = [m.text for m in meds if cid in m.classes]
        if len(same) >= 2:
            label = str(spec.get("label", cid))
            msg = f"Two medicines of the same class ({label}): {', '.join(same)}. {wording}."
            highlights.append(
                MedsHighlight(
                    kind="duplicate_class", class_id=cid, class_label=label, items=same, message=msg
                )
            )
    return MedsCheck(allergies=allergies, medicines=meds, highlights=highlights)
