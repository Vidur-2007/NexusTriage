"""``GET /api/rules`` and ``POST /api/rules/test``: the hard-coded escalation rules (primer Sections 3 and 8).

This is mandatory demo item 1: every rule in ``config/rules.yaml`` with a readable description, its
condition, the level it forces and how many holdout rows it fired on; plus a box that runs vital
cleaning and the rule floor on vitals typed in live.
"""

from __future__ import annotations

import re

from fastapi import APIRouter

from nexus import text
from nexus.api import store
from nexus.api.schemas import RuleInfo, RulesTestRequest, RulesTestResponse
from nexus.config import Rule, get_settings
from nexus.contracts import IntakeRecord
from nexus.rules import rule_floor
from nexus.vitals import clean_vitals

router = APIRouter(tags=["rules"])

# Template placeholders are filled with real values at triage time; for the list they are dropped.
_PLACEHOLDERS = (
    (r"\s*\{value\} °C", ""),
    (r" at age \{age\}", ""),
    (r"\s*\(\{age\}\)", ""),
    (r":\s*\{sign\}", ""),
    (r"\s*\(\{sign\}\)", ""),
    (r"\s*\{(value|code|limit|age|sign)\}", ""),
)
_SPECIAL = {
    "red_flag": "any red flag (Section 4) found in the complaint",
    "text_sign": "any level-1 sign described in the complaint",
    "doubt": "an implausible reading whose only sensible value is critical",
    "age_only": "age alone",
}


def describe(rule: Rule) -> str:
    """The rule's reason template without its value placeholders."""
    desc = rule.reason
    for pattern, repl in _PLACEHOLDERS:
        desc = re.sub(pattern, repl, desc)
    return desc


def _fmt(value: float) -> str:
    return f"{value:g}"


def _age(years: float) -> str:
    return f"{years * 12:g} months" if 0 < years < 1 else f"{years:g} y"


def _months(n: int) -> str:
    return f"{n} month" if n == 1 else f"{n} months"


def _window(lo: str | None, hi: str | None) -> str:
    if lo is None:
        return f"age < {hi}"
    return f"age ≥ {lo}" if hi is None else f"age {lo} to < {hi}"


def condition(rule: Rule) -> str:
    """The rule's machine condition in words, e.g. ``bp_systolic < 70 + 2 × age (years); age 1–<10 y``."""
    if rule.vital in _SPECIAL:
        parts = [_SPECIAL[rule.vital]]
    elif rule.op == "between" and isinstance(rule.value, tuple):
        parts = [f"{rule.vital} {_fmt(rule.value[0])}–{_fmt(rule.value[1])}"]
    else:
        target = _fmt(float(rule.value)) if isinstance(rule.value, int | float) else str(rule.value)
        if rule.value_per_year:
            target += f" + {_fmt(rule.value_per_year)} × age (years)"
        parts = [f"{rule.vital} {rule.op} {target}"]
    if rule.age_min is not None or rule.age_max is not None:
        lo = _age(rule.age_min) if rule.age_min else None
        parts.append(_window(lo, _age(rule.age_max) if rule.age_max is not None else None))
    if rule.age_min_months is not None or rule.age_max_months is not None:
        lo_m = _months(rule.age_min_months) if rule.age_min_months else None
        hi_m = _months(rule.age_max_months) if rule.age_max_months is not None else None
        parts.append(_window(lo_m, hi_m))
    if rule.pregnant:
        parts.append("pregnant = Y")
    if rule.requires_flag:
        parts.append(f"{rule.requires_flag} present")
    return "; ".join(parts)


@router.get("/rules", response_model=list[RuleInfo], summary="Every escalation rule, with holdout hit counts")
def list_rules() -> list[RuleInfo]:
    cfg = get_settings()
    hits = store.rule_hits(cfg)
    return [
        RuleInfo(
            rule_id=r.id,
            step=r.step,
            description=describe(r),
            condition=condition(r),
            max_level=r.max_level,
            primer_ref=r.primer_ref,
            hits_on_holdout=None if hits is None else hits.get(r.id, 0),
        )
        for r in cfg.rules.rules
    ]


@router.post("/rules/test", response_model=RulesTestResponse, summary="Clean vitals and apply the rule floor")
def try_rules(req: RulesTestRequest) -> RulesTestResponse:
    cfg = get_settings()
    rec = IntakeRecord(
        visit_id="RULES-TEST",
        arrival_ts="2026-08-25T09:00:00",
        sex="F" if req.pregnant == "Y" else "Other",
        arrival_mode="walk-in",
        **req.model_dump(),
    )
    vitals = clean_vitals(rec, cfg)
    return RulesTestResponse(vitals=vitals, floor=rule_floor(rec, vitals, text.analyse(rec, cfg), cfg))
