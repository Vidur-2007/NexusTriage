"""Language understanding (Part C): ``analyse(rec, cfg) -> TextAnalysis`` (master spec Sections 4 and 7).

Pipeline (Part C spec, "Pipeline inside analyse"):
1. ``normalise`` (offsets back to the original), ``script`` (Devanagari -> Latin, language guess);
2. ``lexicon``: one vocabulary of every phrase (red-flag triggers, shared concepts, context words),
   matched exactly, fuzzily or by metaphone, with spans in the original complaint;
3. ``negation`` drops negated hits ("bukhar nahi hai", "no chest pain");
4. ``context`` (conditions, medicines, complaint words) and ``duration`` (fever_days);
5. ``context_rules`` turn hits into red flags (high precision; A's rules make each one Level 2 at
   least) or candidate flags (features for B's models, never emitted alone).

``is_junk`` keeps the exact 20 uninformative strings of Phase 0: with ``vitals.usable_count <= 1`` they
reproduce ``train_labels.assessable`` on all 21,455 training rows (primer Section 7).
Compiled resources are cached per config hash (``POST /api/config/reload`` recompiles them).
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from nexus.config import Settings
from nexus.contracts import IntakeRecord, TextAnalysis
from nexus.text import category, context, context_rules, resources, signs
from nexus.text._cache import compiled
from nexus.text.category import Categories, categorise
from nexus.text.context import age_band, context_flags
from nexus.text.context_rules import Evidence, Route, apply_rules
from nexus.text.duration import fever_days
from nexus.text.lexicon import RawHit, Vocabulary, make_doc, new_vocabulary
from nexus.text.negation import negate
from nexus.text.resources import Resources, estimate
from nexus.text.script import detect_language
from nexus.text.signs import SignRoute, level1_signs

# The 20 uninformative complaints (lowercased, stripped). "" covers blank cells; "nan" covers a
# blank cell that was stringified upstream.
JUNK_STRINGS: frozenset[str] = frozenset(
    {
        "",
        "-",
        "--",
        ".",
        "....",
        "?",
        "??",
        "na",
        "nan",
        "xx",
        "asdf",
        "opd",
        "opd ticket",
        "same",
        "check",
        "dikhana hai",
        "dr ko dikhana hai",
        "doctor se milna hai",
        "pt lang not understood",
        "patient not able to explain",
    }
)


@dataclass(frozen=True)
class _Engine:
    vocab: Vocabulary
    routes: list[Route]
    sign_routes: list[SignRoute]
    categories: Categories
    resource_kinds: Resources
    context_pids: dict[str, frozenset[int]]
    fever_pids: frozenset[int]


def _build(cfg: Settings) -> _Engine:
    vocab = new_vocabulary(cfg)
    routes = context_rules.register(vocab, cfg)
    sign_routes = signs.register(vocab, cfg)
    categories = category.register(vocab, cfg)
    resource_kinds = resources.register(vocab, cfg)
    context_pids = context.register(vocab, cfg)
    vocab.freeze()
    return _Engine(
        vocab,
        routes,
        sign_routes,
        categories,
        resource_kinds,
        context_pids,
        vocab.concepts.get("fever", frozenset()),
    )


def analyse(rec: IntakeRecord, cfg: Settings) -> TextAnalysis:
    """Structured evidence from the complaint, conditions and medicines of one intake record."""
    eng = compiled(cfg, "engine", _build)
    original = rec.chief_complaint or ""
    doc = make_doc(original, cfg)
    kept, negated = negate(doc, eng.vocab.match(doc), cfg)
    hits: dict[int, list[RawHit]] = defaultdict(list)
    for hit in kept:
        hits[hit.pid].append(hit)
    ctx = context_flags(rec, set(hits), eng.context_pids, cfg)
    fever_tokens = [h.tok_start for pid in eng.fever_pids for h in hits.get(pid, [])]
    days = fever_days(doc, fever_tokens, cfg)
    ev = Evidence(doc=doc, hits=dict(hits), age=rec.age, sex=rec.sex, context=ctx, fever_days=days)
    flags, candidates = apply_rules(eng.routes, ev)
    cat, locked, hint = categorise(eng.categories, ev)
    n_resources, resource_evidence = estimate(eng.resource_kinds, ev)
    return TextAnalysis(
        original=original,
        normalised=doc.normalised,
        language=detect_language(original, doc.normalised, cfg),
        is_junk=original.lower().strip() in JUNK_STRINGS,
        context=ctx,
        flags=flags,
        candidate_flags=candidates,
        level1_signs=level1_signs(eng.sign_routes, ev, flags),
        negated=sorted({h.phrase for h in negated}),
        fever_days=days,
        complaint_category=cat,
        specialty_locked=locked,
        dept_hint=hint,
        resource_estimate=n_resources,
        resource_evidence=resource_evidence,
    )


__all__ = ["JUNK_STRINGS", "age_band", "analyse"]
