"""F29 offline fallback: the hard vital rules in machine form, and the agreement cases for the TS port.

Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F29; primer Sections 3, 7 and 8).

``offline_rules`` is what the console caches in IndexedDB: the rules of ``rules.yaml`` that need
only vitals and age (no complaint text, so ``red_flag``, ``text_sign`` and ``requires_flag`` rules
are left out), the ``vitals.yaml`` cleaning settings and ``policy.escalate_on_doubt``. The web port
in ``web/src/lib/offline/rules.ts`` runs these with no server; it never replaces the full triage.

Run ``python -m nexus.features.l1.offline <path>`` to rewrite the agreement file the web test reads
(``web/src/lib/offline/agreement.json``); ``tests/features/test_offline_prealert.py`` checks that
the committed file still matches ``POST /api/rules/test``.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

from nexus import text
from nexus.config import Rule, Settings, get_settings
from nexus.contracts import IntakeRecord
from nexus.rules import rule_floor
from nexus.vitals import clean_vitals

_VITALS = ("bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct")
_KINDS = (*_VITALS, "doubt", "age_only")
_PARTNER = {"bp_systolic": ("bp_diastolic", 40.0), "bp_diastolic": ("bp_systolic", 150.0)}


def _offline(rule: Rule) -> bool:
    return rule.vital in _KINDS and rule.requires_flag is None


def offline_rules(cfg: Settings) -> dict[str, Any]:
    """The vital-only rules, the cleaning settings and the doubt policy, as JSON for the web cache."""
    return {
        "config_hash": cfg.config_hash,
        "rules": [r.model_dump(mode="json") for r in cfg.rules.rules if _offline(r)],
        "vitals": cfg.vitals.model_dump(mode="json"),
        "escalate_on_doubt": cfg.policy.escalate_on_doubt,
    }


def _age(rule: Rule) -> dict[str, Any]:
    """A request age inside the rule's window (months for infant windows)."""
    if rule.age_max_months is not None or rule.age_min_months is not None:
        m_lo, m_hi = rule.age_min_months or 0, rule.age_max_months or 24
        return {"age_years": 0 if m_hi <= 12 else 1, "age_months": min(max(m_lo, 1), m_hi - 1)}
    lo = rule.age_min or 0.0
    hi = rule.age_max if rule.age_max is not None else 121.0
    if hi <= 1:  # an infant window in years (0.25 = 3 months)
        return {"age_years": 0, "age_months": max(1, math.ceil(lo * 12))}
    if lo > 0:
        return {"age_years": math.ceil(lo)}
    return {"age_years": 40 if hi > 40 else math.ceil(hi) - 1}


def _values(rule: Rule, age_years: float) -> list[float]:
    if isinstance(rule.value, tuple):
        lo, hi = rule.value
        return [lo - 1, lo, hi, hi + 1]
    if not isinstance(rule.value, int | float):
        return []
    t = float(rule.value) + rule.value_per_year * int(age_years)
    step = 0.1 if rule.vital == "temp_c" else 1.0
    return [round(t - step, 1), t, round(t + step, 1)]


def _requests() -> list[tuple[str, dict[str, Any]]]:
    cfg = get_settings()
    out: list[tuple[str, dict[str, Any]]] = []
    for rule in cfg.rules.rules:
        if not _offline(rule) or rule.vital in ("doubt", "age_only"):
            continue
        base = _age(rule)
        if rule.pregnant:
            base["pregnant"] = "Y"
        age = base["age_months"] / 12 if "age_months" in base else base["age_years"]
        for v in _values(rule, age):
            req = {**base, rule.vital: v}
            if rule.vital in _PARTNER:
                other, normal = _PARTNER[rule.vital]
                req[other] = normal
            out.append((f"{rule.id}@{v:g}", req))
    extra: list[tuple[str, dict[str, Any]]] = [
        ("infant_never_l5", {"age_years": 0, "age_months": 2}),
        ("doubt_spo2_8_8", {"age_years": 40, "spo2_pct": 8.8}),
        ("temp_f_102", {"age_years": 30, "temp_c": 102.0}),
        ("temp_slip_3_95", {"age_years": 30, "temp_c": 3.95}),
        ("temp_slip_392", {"age_years": 30, "temp_c": 392}),
        ("temp_nonsense", {"age_years": 30, "temp_c": 70}),
        ("bp_swapped", {"age_years": 50, "bp_systolic": 60, "bp_diastolic": 120}),
        ("bp_half_blank", {"age_years": 50, "bp_systolic": 70}),
        ("bp_implausible", {"age_years": 50, "bp_systolic": 300, "bp_diastolic": 80}),
        ("pulse_zero", {"age_years": 50, "pulse_bpm": 0}),
        (
            "all_normal",
            {
                "age_years": 35,
                "bp_systolic": 120,
                "bp_diastolic": 80,
                "pulse_bpm": 80,
                "temp_c": 36.8,
                "spo2_pct": 98,
            },
        ),
        (
            "everything_bad",
            {
                "age_years": 70,
                "bp_systolic": 70,
                "bp_diastolic": 40,
                "pulse_bpm": 150,
                "temp_c": 40.2,
                "spo2_pct": 82,
            },
        ),
        ("pregnant_bp", {"age_years": 28, "pregnant": "Y", "bp_systolic": 165, "bp_diastolic": 112}),
        ("child_3_pulse", {"age_years": 3, "pulse_bpm": 175}),
    ]
    fixture = Path(__file__).parents[4] / "web" / "src" / "mocks" / "fixtures" / "rules_test.json"
    if fixture.exists():
        cases = json.loads(fixture.read_text(encoding="utf-8"))
        extra += [(f"fixture:{name}", case["request"]) for name, case in cases.items()]
    return out + extra


def _expect(req: dict[str, Any], cfg: Settings) -> dict[str, Any]:
    rec = IntakeRecord(
        visit_id="RULES-TEST", arrival_ts="2026-08-25T09:00:00",
        sex="F" if req.get("pregnant") == "Y" else "Other", arrival_mode="walk-in", **req,
    )  # fmt: skip
    vitals = clean_vitals(rec, cfg)
    floor = rule_floor(rec, vitals, text.analyse(rec, cfg), cfg)
    return {
        "readings": {n: [r.state, r.value, r.note] for n, r in vitals.readings.items()},
        "level": floor.max_allowed_level,
        "hits": [[h.rule_id, h.max_level, h.reason] for h in floor.hits],
    }


def agreement_file() -> dict[str, Any]:
    """Machine rules plus every test request with the backend's answer (the web port must agree)."""
    cfg = get_settings()
    cases = {name: {"request": req, "expect": _expect(req, cfg)} for name, req in _requests()}
    return {"offline_rules": offline_rules(cfg), "cases": cases}


if __name__ == "__main__":  # pragma: no cover - developer tool
    data = agreement_file()
    data["offline_rules"].pop("config_hash")
    Path(sys.argv[1]).write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
