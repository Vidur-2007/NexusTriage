"""Level-1 signs described in the complaint (Part C spec, step 8; primer Section 3, Level 1).

``config/text/signs.yaml`` maps each sign ("unresponsive", "convulsing_now", "gasping_blue", "shock",
"massive_bleeding", "anaphylaxis_severe", "needs_drug_now") to routes in the lexicon-route grammar of
``context_rules`` (phrases, requires, excludes, age, context), plus ``with_flags``: the route also needs
one of these red flags to have been emitted. A's rules force Level 1 for any sign, so each route was kept
only if it fired on Level-1 cases alone in the fit period (3-22 Aug).
"""

from __future__ import annotations

from dataclasses import dataclass

from nexus.config import Settings
from nexus.contracts import FlagHit
from nexus.text.context_rules import Evidence, Route, compile_routes, passes
from nexus.text.lexicon import Vocabulary


@dataclass(frozen=True)
class SignRoute:
    route: Route
    with_flags: frozenset[str]


def register(vocab: Vocabulary, cfg: Settings) -> list[SignRoute]:
    """Compile ``signs.yaml`` (registering its phrases in the vocabulary)."""
    out: list[SignRoute] = []
    for sign, spec in (cfg.text.get("signs", {}).get("signs") or {}).items():
        specs = [spec, *(spec.get("routes") or [])]
        routes = compile_routes(str(sign), spec, vocab, cfg)
        # compile_routes yields "main" only when the top level has phrases; keep with_flags aligned
        if not spec.get("phrases"):
            specs = specs[1:]
        for route, rs in zip(routes, specs, strict=True):
            out.append(SignRoute(route, frozenset(str(c) for c in rs.get("with_flags") or [])))
    return out


def level1_signs(routes: list[SignRoute], ev: Evidence, flags: list[FlagHit]) -> list[str]:
    """Sorted names of the level-1 signs whose route passes for this complaint."""
    codes = {f.code for f in flags}
    found: set[str] = set()
    for sr in routes:
        if sr.route.code in found or (sr.with_flags and not sr.with_flags & codes):
            continue
        if passes(sr.route, ev) is not None:
            found.add(sr.route.code)
    return sorted(found)


__all__ = ["SignRoute", "level1_signs", "register"]
