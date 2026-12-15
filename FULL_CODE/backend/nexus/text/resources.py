"""Expected hospital resources (Part C spec, step 10; primer Section 3, Step D).

``config/text/resources.yaml`` lists work-ups: a complaint type (routes in the lexicon-route grammar of
``context_rules``) and the resource KINDS it needs (lab, X-ray, ultrasound/CT, IV/IM/nebulised
medicine, IV fluids, supervised ORS, simple or complex procedure). Kinds are counted once however
many work-ups need them; a complex procedure counts 2 (``kind_count``). ``resource_estimate`` =
min(2, sum of the kind counts): 0, 1 or 2 (= "2 or more"). ``resource_evidence`` lists
"kind (work-up): 'trigger words'".
"""

from __future__ import annotations

from dataclasses import dataclass

from nexus.config import Settings
from nexus.text.context_rules import Evidence, Route, compile_routes, passes
from nexus.text.lexicon import Vocabulary


@dataclass(frozen=True)
class Workup:
    name: str
    kinds: tuple[str, ...]
    routes: tuple[Route, ...]


@dataclass(frozen=True)
class Resources:
    workups: tuple[Workup, ...]
    kind_count: dict[str, int]


def register(vocab: Vocabulary, cfg: Settings) -> Resources:
    """Compile ``resources.yaml`` (registering its phrases in the vocabulary)."""
    spec = cfg.text.get("resources", {})
    workups = tuple(
        Workup(
            str(name),
            tuple(str(k) for k in w.get("kinds") or []),
            tuple(compile_routes(str(name), w, vocab, cfg)),
        )
        for name, w in (spec.get("workups") or {}).items()
    )
    return Resources(workups, {str(k): int(v) for k, v in (spec.get("kind_count") or {}).items()})


def estimate(res: Resources, ev: Evidence) -> tuple[int, list[str]]:
    """(resource_estimate 0/1/2, resource_evidence) for one complaint."""
    evidence: dict[str, str] = {}
    for w in res.workups:
        hit = next((h for r in w.routes if (h := passes(r, ev)) is not None), None)
        if hit is None:
            continue
        start, end = ev.doc.original_span(hit.tok_start, hit.tok_end)
        for kind in w.kinds:
            evidence.setdefault(kind, f"{kind} ({w.name}): '{ev.doc.original[start:end]}'")
    total = sum(res.kind_count.get(k, 1) for k in evidence)
    return min(total, 2), list(evidence.values())


__all__ = ["Resources", "Workup", "estimate", "register"]
