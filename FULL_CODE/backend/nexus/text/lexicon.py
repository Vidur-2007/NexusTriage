"""Phrase matching with spans in original coordinates (Part C spec, step 6).

Every phrase the text layer knows (lexicon triggers in ``config/lexicon/RF_*.yaml``, shared concepts in
``config/text/concepts.yaml``, context words, level-1 signs, categories) goes through the same
``normalise`` as the complaint and into one ``Vocabulary``. ``Vocabulary.match(doc)`` returns every
occurrence as a ``RawHit`` (token range, normalised and original character spans):

- exact: the phrase's tokens appear in sequence, also after squeezing doubled letters on both sides
  ("dastttt" -> "dast", "bukharrr" -> "bukhar", "paani" ~ "pani");
- fuzzy: a window of as many tokens scores ``fuzz.ratio`` >= 90 (phrases of >= 6 characters only;
  catches "breahting", "dadr", "chhooot");
- metaphone: the window's ``jellyfish.metaphone`` keys equal the phrase's (same length rule; catches
  "seenay", "pasinaa").

Fuzzy and metaphone windows must also pass a token-by-token check: same first letter and a close
spelling per token, so a one-word swap ("lene" for "bolne", "jaan" for "jeena") never matches.

Phrases name a shared concept with ``@name`` (e.g. ``@fever``); ``Vocabulary.resolve`` expands it.
"""

from __future__ import annotations

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import jellyfish
from rapidfuzz import fuzz
from rapidfuzz.process import cdist

from nexus.config import Settings
from nexus.text.normalise import normalise, normalise_with_offsets

FUZZY_MIN_CHARS = 6
FUZZY_MIN_RATIO = 90.0
TOKEN_MIN_RATIO = 75.0  # per token, tokens under 5 letters ("dadr" ~ "dard")
TOKEN_MIN_RATIO_LONG = 80.0  # per token, 5+ letters ("breahting" ~ "breathing", not "jalan" ~ "jakdan")
_PUNCT_BREAK = frozenset(",.;!?|\n")
_DOUBLE = re.compile(r"([^h])\1+")  # not "h": "chhoot" must not become "chot" (injury)


@dataclass(frozen=True)
class Doc:
    """A complaint after normalisation: tokens with character spans in both coordinate systems."""

    original: str
    normalised: str
    offsets: list[int]
    tokens: list[str]
    spans: list[tuple[int, int]]  # normalised [start, end) per token

    def original_span(self, tok_start: int, tok_end: int) -> tuple[int, int]:
        """Original-string [start, end) covering tokens ``tok_start`` .. ``tok_end - 1``."""
        start = self.offsets[self.spans[tok_start][0]]
        end = self.offsets[self.spans[tok_end - 1][1] - 1] + 1
        while end < len(self.original) and self.original[end - 1].isalnum() and self.original[end].isalnum():
            end += 1  # finish the original word (Devanagari words map to their first letters)
        return start, end

    def clause_break(self, tok_a: int, tok_b: int) -> bool:
        """True if the original text between token ``tok_a`` and token ``tok_b`` has , . ; ! or ?."""
        lo, hi = sorted((tok_a, tok_b))
        start = self.offsets[self.spans[lo][1] - 1] + 1
        end = self.offsets[self.spans[hi][0]]
        return any(ch in _PUNCT_BREAK for ch in self.original[start:end])


def make_doc(text: str, cfg: Settings) -> Doc:
    """Normalise ``text`` and split it into tokens."""
    norm, offsets = normalise_with_offsets(text, cfg)
    tokens, spans, pos = [], [], 0
    for tok in norm.split(" ") if norm else []:
        tokens.append(tok)
        spans.append((pos, pos + len(tok)))
        pos += len(tok) + 1
    return Doc(text or "", norm, offsets, tokens, spans)


@dataclass(frozen=True)
class RawHit:
    pid: int
    phrase: str  # the vocabulary phrase (normalised)
    tok_start: int
    tok_end: int
    how: str  # "exact", "fuzzy" or "metaphone"
    score: float


def _tokens_close(window: list[str], phrase: list[str]) -> bool:
    """Token-by-token sanity check for a fuzzy / metaphone window: same first letter, close spelling.

    Typos rarely touch the first letter, so "bolne" never matches "lene" and "jakdan" never matches
    "jalan" even when the whole window scores >= 90.
    """
    for w, p in zip(window, phrase, strict=True):
        if w == p:
            continue
        if w[0] != p[0] or fuzz.ratio(w, p) < (
            TOKEN_MIN_RATIO_LONG if min(len(w), len(p)) >= 5 else TOKEN_MIN_RATIO
        ):
            return False
    return True


@lru_cache(maxsize=65536)
def _squeeze(token: str) -> str:
    """Doubled letters (except h) to one ("dastt" -> "dast", "khoon" -> "khon", "seene" -> "sene")."""
    return _DOUBLE.sub(r"\1", token)


@lru_cache(maxsize=65536)
def _metaphone(token: str) -> str:
    return str(jellyfish.metaphone(token)) if token.isascii() and token.isalpha() else token


@dataclass
class Vocabulary:
    """All known phrases with their ids, plus the compiled exact / fuzzy / metaphone indexes."""

    phrases: list[str] = field(default_factory=list)
    concepts: dict[str, frozenset[int]] = field(default_factory=dict)
    _ids: dict[str, int] = field(default_factory=dict)
    _by_first: dict[str, list[tuple[tuple[str, ...], int]]] = field(default_factory=dict)
    _by_first_sq: dict[str, list[tuple[tuple[str, ...], int]]] = field(default_factory=dict)
    _fuzzy: dict[int, tuple[list[str], list[int]]] = field(default_factory=dict)
    _meta: dict[tuple[str, ...], list[int]] = field(default_factory=dict)

    def add(self, phrase: str, cfg: Settings) -> int | None:
        """Register a raw phrase (normalised here); returns its id, or None if it normalises to ""."""
        norm = normalise(str(phrase), cfg)
        if not norm:
            return None
        if norm not in self._ids:
            self._ids[norm] = len(self.phrases)
            self.phrases.append(norm)
        return self._ids[norm]

    def resolve(self, items: Iterable[Any], cfg: Settings) -> frozenset[int]:
        """Phrase ids for a list of phrases and ``@concept`` names (unknown concepts raise)."""
        ids: set[int] = set()
        for item in items or []:
            text = str(item)
            if text.startswith("@"):
                if text[1:] not in self.concepts:
                    raise KeyError(f"unknown concept {text} (config/text/concepts.yaml)")
                ids |= self.concepts[text[1:]]
            else:
                pid = self.add(text, cfg)
                if pid is not None:
                    ids.add(pid)
        return frozenset(ids)

    def freeze(self) -> None:
        """Build the indexes once every phrase is registered."""
        by_first: dict[str, list[tuple[tuple[str, ...], int]]] = defaultdict(list)
        by_first_sq: dict[str, list[tuple[tuple[str, ...], int]]] = defaultdict(list)
        fuzzy: dict[int, tuple[list[str], list[int]]] = defaultdict(lambda: ([], []))
        meta: dict[tuple[str, ...], list[int]] = defaultdict(list)
        for pid, text in enumerate(self.phrases):
            toks = tuple(text.split(" "))
            by_first[toks[0]].append((toks, pid))
            sq = tuple(_squeeze(t) for t in toks)
            by_first_sq[sq[0]].append((sq, pid))
            if len(text) >= FUZZY_MIN_CHARS:
                fuzzy[len(toks)][0].append(text)
                fuzzy[len(toks)][1].append(pid)
                meta[tuple(_metaphone(t) for t in toks)].append(pid)
        self._by_first, self._by_first_sq = dict(by_first), dict(by_first_sq)
        self._fuzzy, self._meta = dict(fuzzy), dict(meta)

    def match(self, doc: Doc) -> list[RawHit]:
        """Every phrase occurrence in ``doc`` (one hit per phrase id and start token)."""
        toks = doc.tokens
        found: dict[tuple[int, int], RawHit] = {}
        for i, tok in enumerate(toks):
            for ptoks, pid in self._by_first.get(tok, ()):
                if tuple(toks[i : i + len(ptoks)]) == ptoks:
                    found[(pid, i)] = RawHit(pid, self.phrases[pid], i, i + len(ptoks), "exact", 100.0)
        squeezed = [_squeeze(t) for t in toks]
        for i, tok in enumerate(squeezed):
            for ptoks, pid in self._by_first_sq.get(tok, ()):
                if (pid, i) not in found and tuple(squeezed[i : i + len(ptoks)]) == ptoks:
                    found[(pid, i)] = RawHit(pid, self.phrases[pid], i, i + len(ptoks), "exact", 99.0)
        metas = [_metaphone(t) for t in toks]
        for k, (texts, pids) in self._fuzzy.items():
            if k > len(toks):
                continue
            windows = [" ".join(toks[i : i + k]) for i in range(len(toks) - k + 1)]
            scores = cdist(windows, texts, scorer=fuzz.ratio, score_cutoff=FUZZY_MIN_RATIO)
            for i, j in zip(*scores.nonzero(), strict=True):
                key = (pids[j], int(i))
                if key not in found and _tokens_close(toks[i : i + k], texts[j].split(" ")):
                    found[key] = RawHit(pids[j], texts[j], int(i), int(i) + k, "fuzzy", float(scores[i, j]))
            for i in range(len(toks) - k + 1):
                for pid in self._meta.get(tuple(metas[i : i + k]), ()):
                    key = (pid, i)
                    if key not in found and _tokens_close(toks[i : i + k], self.phrases[pid].split(" ")):
                        found[key] = RawHit(pid, self.phrases[pid], i, i + k, "metaphone", 90.0)
        return sorted(found.values(), key=lambda h: (h.tok_start, h.tok_end, h.pid))


def phrase_list(value: Any) -> list[str]:
    """Flatten a YAML phrase field: a list, or a dict of language -> list."""
    if isinstance(value, dict):
        return [str(p) for lst in value.values() for p in (lst or [])]
    return [str(p) for p in (value or [])]


def new_vocabulary(cfg: Settings) -> Vocabulary:
    """A vocabulary with the shared concepts of ``config/text/concepts.yaml`` registered (not frozen).

    The other modules (context rules, context, negation, signs, category) register their own phrase
    lists with ``resolve``; ``nexus.text`` then calls ``freeze`` once, so every phrase is in one index.
    A concept may use concepts defined above it.
    """
    vocab = Vocabulary()
    concepts = cfg.text.get("concepts", {}) or {}
    extra = translations(cfg, "concepts")
    unknown = set(extra) - set(concepts)
    if unknown:
        raise KeyError(f"config/text/translations.yaml: unknown concepts {sorted(unknown)}")
    for name, phrases in concepts.items():
        vocab.concepts[str(name)] = vocab.resolve(phrase_list(phrases) + phrase_list(extra.get(name)), cfg)
    return vocab


def translations(cfg: Settings, section: str) -> dict[str, Any]:
    """One section ("concepts" or "codes") of ``config/text/translations.yaml``: hand-written
    regional-language forms for words with no fit-period example (not mined; pending a speaker check)."""
    return dict((cfg.text.get("translations", {}) or {}).get(section) or {})


__all__ = ["Doc", "RawHit", "Vocabulary", "make_doc", "new_vocabulary", "phrase_list", "translations"]
