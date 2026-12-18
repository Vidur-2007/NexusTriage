"""F25 primer and red-flag reference panel. Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F25).

Read-only and offline: everything comes from the data pack and ``config/features/reference.yaml``.
- ``GET /api/reference/primer``: the primer's numbered sections (the parser of ``nexus.llm.qa``), each with
  its "Step A…D" subsections as anchors ``3A``…``3D`` (the rule hits cite "Primer 3B").
- ``GET /api/reference/red-flags``: ``red_flag_codes.csv``. ``GET /api/reference/departments``: ``departments.csv``.
- ``GET /api/reference/glossary``: en/hi/te glossary hints (Hindi and Telugu need proofreading).
503 when the data pack is not in ``FULL_CODE/data/``.
"""

from __future__ import annotations

import csv
import re
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from nexus.config import get_settings
from nexus.features.l1.offline import offline_rules
from nexus.features.l1.risk import Bands, vital_bands
from nexus.llm.qa import _sections

router = APIRouter(tags=["reference"])

_STEP = re.compile(r"^### Step ([A-Z]):?\s*(.*)$", re.MULTILINE)


class Subsection(BaseModel):
    anchor: str
    title: str


class PrimerSection(BaseModel):
    number: str
    title: str
    markdown: str
    subsections: list[Subsection]


class RedFlag(BaseModel):
    code: str
    definition: str


class Department(BaseModel):
    department: str
    typical_complaints: str


class GlossaryEntry(BaseModel):
    term: str
    en: str
    hi: str
    te: str


class Glossary(BaseModel):
    needs_proofreading: list[str]
    entries: list[GlossaryEntry]


def _path(key: str) -> Path:
    path = get_settings().data_path(key)
    if not path.exists():
        raise HTTPException(
            status_code=503, detail=f"the reference needs the data pack in FULL_CODE/data/ ({path.name})"
        )
    return path


def _rows(key: str) -> list[dict[str, str]]:
    with _path(key).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


@router.get("/reference/primer", response_model=list[PrimerSection], summary="Primer sections (read-only)")
def primer() -> list[PrimerSection]:
    path = _path("primer")
    return [
        PrimerSection(
            number=number,
            title=title,
            markdown=body,
            subsections=[
                Subsection(anchor=f"{number}{m.group(1)}", title=m.group(2).strip())
                for m in _STEP.finditer(body)
            ],
        )
        for number, title, body in _sections(path, path.stat().st_mtime)
    ]


@router.get(
    "/reference/red-flags", response_model=list[RedFlag], summary="The 30 red-flag codes and definitions"
)
def red_flags() -> list[RedFlag]:
    return [RedFlag(code=r["code"], definition=r["definition"]) for r in _rows("red_flag_codes")]


@router.get(
    "/reference/departments", response_model=list[Department], summary="Departments and typical complaints"
)
def departments() -> list[Department]:
    return [
        Department(department=r["department"], typical_complaints=r["typical_complaints"])
        for r in _rows("departments")
    ]


@router.get(
    "/reference/glossary",
    response_model=Glossary,
    summary="en/hi/te glossary hints (hi/te need proofreading)",
)
def glossary() -> Glossary:
    cfg: dict[str, Any] = get_settings().features.get("reference", {})
    return Glossary(
        needs_proofreading=list(cfg.get("glossary_needs_proofreading", ["hi", "te"])),
        entries=[GlossaryEntry.model_validate(e) for e in cfg.get("glossary", [])],
    )


@router.get(
    "/reference/vital-bands",
    response_model=dict[str, Bands],
    summary="Red/amber zones and the normal gap per vital at one age, from config/rules.yaml (F27)",
)
def bands(
    age_years: int = Query(ge=0, le=120),
    age_months: int | None = Query(default=None, ge=0, le=1440),
    pregnant: bool = False,
) -> dict[str, Bands]:
    return vital_bands(age_years, age_months, pregnant, get_settings())


@router.get(
    "/reference/offline-rules",
    summary="The vital-only rules, cleaning settings and doubt policy in machine form, for the offline cache (F29)",
    description="GET /api/rules gives the rules in words; this is what the console's TypeScript rule check runs.",
)
def offline() -> dict[str, Any]:
    return offline_rules(get_settings())
