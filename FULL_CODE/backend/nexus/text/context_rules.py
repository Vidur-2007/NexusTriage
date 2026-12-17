"""Context rules: lexicon hits -> red flags or candidate flags (Part C spec, step 7; primer Section 4).

Each ``config/lexicon/RF_<CODE>.yaml`` holds one or more routes. The top-level ``phrases`` /
``requires`` / ``excludes`` / ``age_min`` / ``age_max`` / ``sex`` / ``context`` / ``fever_days`` form
the route "main"; ``routes:`` adds more (e.g. CHEST_PAIN_CARDIAC's cardiac-equivalent route). A route
passes when:

- a trigger phrase (``phrases``, by language; ``@concept`` allowed) is present and not negated;
- every ``requires`` group (a list of phrases / ``@concepts``) has a hit;
- no ``excludes`` phrase is present;
- the age is in [age_min, age_max) years, ``sex`` matches, any one ``context`` item holds (a
  ContextFlags name such as ``postpartum``, or ``age>=50``);
- ``fever_days: [min, max]`` holds (``fever_days_unknown: true`` lets a complaint with no duration pass).

The first passing route emits a ``FlagHit`` (source "lexicon", the trigger's words and span in the
original complaint, ``context_rule`` saying what fired) into ``flags`` when the route emits
(``emit_threshold`` >= 1, or ``emit: true``), else into ``candidate_flags``. A trigger whose routes all
fail becomes a candidate with the reason, as a feature for B's models; it is never emitted alone.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from nexus.config import Settings
from nexus.contracts import ContextFlags, FlagHit
from nexus.text.lexicon import Doc, RawHit, Vocabulary, phrase_list, translations

CANDIDATE_SCORE = 0.5


@dataclass(frozen=True)
class Route:
    code: str
    name: str
    triggers: frozenset[int]
    requires: tuple[frozenset[int], ...]
    excludes: frozenset[int]
    age_min: float | None
    age_max: float | None
    sex: str | None
    context: tuple[str, ...]
    fever_days: tuple[float, float] | None
    fever_days_unknown: bool
    emit: bool


@dataclass(frozen=True)
class Evidence:
    """What the rules see for one complaint."""

    doc: Doc
    hits: dict[int, list[RawHit]]  # phrase id -> non-negated hits
    age: float
    sex: str
    context: ContextFlags
    fever_days: float | None


def _groups(value: Any) -> list[list[str]]:
    if not value:
        return []
    if isinstance(value, str):
        return [[value]]
    return [phrase_list(g) if not isinstance(g, str) else [g] for g in value]


def _route(
    code: str, name: str, spec: dict[str, Any], default_emit: bool, vocab: Vocabulary, cfg: Settings
) -> Route:
    fd = spec.get("fever_days")
    return Route(
        code=code,
        name=name,
        triggers=vocab.resolve(phrase_list(spec.get("phrases")), cfg),
        requires=tuple(vocab.resolve(g, cfg) for g in _groups(spec.get("requires"))),
        excludes=vocab.resolve(phrase_list(spec.get("excludes")), cfg),
        age_min=spec.get("age_min"),
        age_max=spec.get("age_max"),
        sex=spec.get("sex"),
        context=tuple(str(c) for c in spec.get("context") or []),
        fever_days=(float(fd[0]), float(fd[1])) if fd else None,
        fever_days_unknown=bool(spec.get("fever_days_unknown", True)),
        emit=bool(spec.get("emit", default_emit)),
    )


def compile_routes(code: str, spec: dict[str, Any], vocab: Vocabulary, cfg: Settings) -> list[Route]:
    """The routes of one spec: "main" from the top-level keys (if it has phrases), then ``routes:``."""
    default_emit = float(spec.get("emit_threshold", 1.0)) >= 1.0
    routes = [_route(code, "main", spec, default_emit, vocab, cfg)] if spec.get("phrases") else []
    for i, extra in enumerate(spec.get("routes") or []):
        routes.append(_route(code, str(extra.get("name", f"route{i + 1}")), extra, default_emit, vocab, cfg))
    return routes


def register(vocab: Vocabulary, cfg: Settings) -> list[Route]:
    """Compile every lexicon file into routes (registering their phrases in the vocabulary)."""
    routes: list[Route] = []
    extra = translations(cfg, "codes")
    codes = {str(spec.get("code", stem)) for stem, spec in cfg.lexicon.items() if isinstance(spec, dict)}
    if set(extra) - codes:
        raise KeyError(f"config/text/translations.yaml: unknown codes {sorted(set(extra) - codes)}")
    for stem, spec in sorted(cfg.lexicon.items()):
        if isinstance(spec, dict):
            code = str(spec.get("code", stem))
            routes += compile_routes(code, _with_translations(code, spec, extra.get(code) or {}), vocab, cfg)
    return routes


def _with_translations(code: str, spec: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    """Append translated trigger phrases to a code's "main" route or to a named route."""
    if not extra:
        return spec
    spec = dict(spec)
    routes = [dict(r) for r in spec.get("routes") or []]
    for route_name, phrases in extra.items():
        target = (
            spec if route_name == "main" else next((r for r in routes if r.get("name") == route_name), None)
        )
        if target is None or not target.get("phrases"):
            raise KeyError(f"config/text/translations.yaml: {code} has no route {route_name!r} with phrases")
        target["phrases"] = phrase_list(target["phrases"]) + phrase_list(phrases)
    spec["routes"] = routes
    return spec


def _context_ok(route: Route, ev: Evidence) -> bool:
    if not route.context:
        return True
    for item in route.context:
        if item.startswith("age>="):
            if ev.age >= float(item[5:]):
                return True
        elif bool(getattr(ev.context, item, False)):
            return True
    return False


def _failure(route: Route, ev: Evidence) -> str | None:
    """Why the route does not pass (None if it passes), given that a trigger is present."""
    present = ev.hits.keys()
    for group in route.requires:
        if not group & present:
            return "co-term missing"
    if route.excludes & present:
        return "excluded term " + repr(_first_phrase(route.excludes, ev))
    if route.age_min is not None and ev.age < route.age_min:
        return f"age < {route.age_min:g}"
    if route.age_max is not None and ev.age >= route.age_max:
        return f"age >= {route.age_max:g}"
    if route.sex and ev.sex != route.sex:
        return f"sex is not {route.sex}"
    if not _context_ok(route, ev):
        return "context " + "/".join(route.context) + " absent"
    if route.fever_days is not None:
        if ev.fever_days is None:
            if not route.fever_days_unknown:
                return "fever duration unknown"
        elif not route.fever_days[0] <= ev.fever_days <= route.fever_days[1]:
            return f"fever {ev.fever_days:g} days outside {route.fever_days[0]:g}-{route.fever_days[1]:g}"
    return None


def _first_phrase(pids: Iterable[int], ev: Evidence) -> str:
    hits = [h for pid in pids for h in ev.hits.get(pid, [])]
    if not hits:
        return ""
    h = min(hits, key=lambda x: (x.tok_start, -x.tok_end))
    start, end = ev.doc.original_span(h.tok_start, h.tok_end)
    return ev.doc.original[start:end]


def _describe(route: Route, ev: Evidence, trigger: str) -> str:
    parts = [f"'{trigger}'"]
    parts += [f"'{_first_phrase(g, ev)}'" for g in route.requires]
    if route.fever_days is not None and ev.fever_days is not None:
        parts.append(f"fever {ev.fever_days:g} days")
    if route.context:
        held = [c for c in route.context if c.startswith("age>=") and ev.age >= float(c[5:])]
        held += [c for c in route.context if not c.startswith("age>=") and getattr(ev.context, c, False)]
        parts.append("/".join(held))
    text = f"{route.name}: " + " + ".join(parts)
    if route.excludes:
        text += "; no excluding context"
    return text


def _trigger_hit(route: Route, ev: Evidence) -> RawHit | None:
    hits = [h for pid in route.triggers for h in ev.hits.get(pid, [])]
    return min(hits, key=lambda h: (h.tok_start, -h.tok_end)) if hits else None


def passes(route: Route, ev: Evidence) -> RawHit | None:
    """The trigger hit if the route passes for this complaint, else None."""
    hit = _trigger_hit(route, ev)
    return hit if hit is not None and _failure(route, ev) is None else None


def apply_rules(routes: list[Route], ev: Evidence) -> tuple[list[FlagHit], list[FlagHit]]:
    """(flags, candidate_flags) for one complaint; at most one FlagHit per code in each list."""
    flags: dict[str, FlagHit] = {}
    candidates: dict[str, FlagHit] = {}
    for route in routes:
        if route.code in flags:
            continue
        hit = _trigger_hit(route, ev)
        if hit is None:
            continue
        span = ev.doc.original_span(hit.tok_start, hit.tok_end)
        trigger = ev.doc.original[span[0] : span[1]]
        reason = _failure(route, ev)
        if reason is None:
            fh = FlagHit(code=route.code, source="lexicon", phrase=trigger, span=span,
                         context_rule=_describe(route, ev, trigger), score=1.0)  # fmt: skip
            if route.emit:
                flags[route.code] = fh
                candidates.pop(route.code, None)
            else:
                candidates.setdefault(route.code, fh)
        elif route.code not in candidates:
            candidates[route.code] = FlagHit(code=route.code, source="lexicon", phrase=trigger, span=span,
                                             context_rule=f"candidate ({route.name}): {reason}",
                                             score=CANDIDATE_SCORE)  # fmt: skip
    return sorted(flags.values(), key=lambda f: f.code), sorted(candidates.values(), key=lambda f: f.code)


__all__ = ["Evidence", "Route", "apply_rules", "compile_routes", "passes", "register"]
