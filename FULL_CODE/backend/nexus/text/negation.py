"""NegEx-style negation of lexicon hits (Part C spec, step 4; ``config/text/negation.yaml``).

``negate(doc, hits, cfg) -> (kept, negated)``: a hit is negated when a cue sits within ``window``
tokens on the cue's side (English ``pre`` cues before the term: "no chest pain"; Hindi / Telugu /
Tamil ``post`` cues after it: "bukhar nahi hai", "jvaram ledu"), in the same clause, with no
terminator token ("hai", "aur", "but" ...) in between. A cue inside the hit itself ("doodh nahi pee
raha", "kuch der hosh nahi") or inside a pseudo-negation ("bukhar utar nahi raha", "no relief") negates nothing.
"""

from __future__ import annotations

from dataclasses import dataclass

from nexus.config import Settings
from nexus.text._cache import compiled
from nexus.text.lexicon import Doc, RawHit, make_doc


@dataclass(frozen=True)
class _NegationConfig:
    window: int
    pre: frozenset[str]
    post: frozenset[str]
    terminators: frozenset[str]
    pseudo: tuple[tuple[str, ...], ...]


def _build(cfg: Settings) -> _NegationConfig:
    raw = cfg.text.get("negation", {})
    pseudo = tuple(tuple(make_doc(str(p), cfg).tokens) for p in raw.get("pseudo", []))
    return _NegationConfig(
        int(raw.get("window", 3)),
        frozenset(str(t) for t in raw.get("pre", [])),
        frozenset(str(t) for t in raw.get("post", [])),
        frozenset(str(t) for t in raw.get("terminators", [])),
        tuple(p for p in pseudo if p),
    )


def _pseudo_positions(tokens: list[str], pseudo: tuple[tuple[str, ...], ...]) -> set[int]:
    covered: set[int] = set()
    for phrase in pseudo:
        k = len(phrase)
        for i in range(len(tokens) - k + 1):
            if tuple(tokens[i : i + k]) == phrase:
                covered.update(range(i, i + k))
    return covered


def _blocked(doc: Doc, a: int, b: int, nc: _NegationConfig) -> bool:
    """True if a terminator token or a clause break lies strictly between tokens a and b."""
    lo, hi = sorted((a, b))
    return any(t in nc.terminators for t in doc.tokens[lo + 1 : hi]) or doc.clause_break(lo, hi)


def _is_negated(doc: Doc, hit: RawHit, cues: list[tuple[int, str]], nc: _NegationConfig) -> bool:
    for pos, side in cues:
        if hit.tok_start <= pos < hit.tok_end:
            continue
        if (
            side == "pre"
            and 0 < hit.tok_start - pos <= nc.window
            and not _blocked(doc, pos, hit.tok_start, nc)
        ):
            return True
        last = hit.tok_end - 1
        if side == "post" and 0 < pos - last <= nc.window and not _blocked(doc, last, pos, nc):
            return True
    return False


def negate(doc: Doc, hits: list[RawHit], cfg: Settings) -> tuple[list[RawHit], list[RawHit]]:
    """Split hits into (kept, negated)."""
    nc = compiled(cfg, "negation", _build)
    pseudo = _pseudo_positions(doc.tokens, nc.pseudo)
    # A cue that is part of a phrase hit ("hosh nahi", "nahi pee raha") belongs to that phrase.
    pseudo |= {i for h in hits for i in range(h.tok_start, h.tok_end) if h.tok_end - h.tok_start > 1}
    cues = [
        (i, "pre" if tok in nc.pre else "post")
        for i, tok in enumerate(doc.tokens)
        if (tok in nc.pre or tok in nc.post) and i not in pseudo
    ]
    if not cues:
        return hits, []
    kept: list[RawHit] = []
    negated: list[RawHit] = []
    for hit in hits:
        (negated if _is_negated(doc, hit, cues, nc) else kept).append(hit)
    return kept, negated


__all__ = ["negate"]
