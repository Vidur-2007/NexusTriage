"""Complaint normaliser with offsets (Part C spec, step 1; ``config/text/shorthand.yaml``).

``normalise_with_offsets(text, cfg) -> (normalised, offsets)``: ``offsets[i]`` is the index in the
original string of normalised character ``i``, so lexicon spans (and B's SHAP n-grams) can be shown
on the text the clerk typed. Steps, each carrying the offsets along:

1. Devanagari words -> Hinglish Latin spelling (``script.transliterate_devanagari``); every Latin
   letter points into its source word (at a letter, not a vowel sign).
2. NFKC per character; mapped emoji -> words ("🤮" -> "vomit"), other emoji/symbols -> space.
3. Lowercase; letters repeated 3+ times collapse to 2 ("problemmmm" -> "problemm").
4. Shorthand: whole tokens ("c/o" -> "complains of", "sob" -> "breathless") and patterns
   ("x3d" -> "for 3 days"); the expansion points at the first letter/digit it replaced.
5. Punctuation -> space, whitespace collapsed, ends stripped.

``emoji_seen(text)`` lists the emoji in the original complaint.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from nexus.config import Settings, get_settings
from nexus.text._cache import compiled
from nexus.text.script import is_devanagari, transliterate_devanagari

Chars = list[tuple[str, int]]  # (normalised character, index in the original string)

_REPEAT = re.compile(r"([a-z])\1{2,}")
_SPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class _ShorthandConfig:
    tokens: re.Pattern[str] | None
    token_map: dict[str, str]
    patterns: tuple[tuple[re.Pattern[str], str], ...]
    emoji: dict[str, str]


def _build(cfg: Settings) -> _ShorthandConfig:
    raw = cfg.text.get("shorthand", {})
    token_map = {str(k).lower(): str(v) for k, v in raw.get("tokens", {}).items()}
    tokens = None
    if token_map:
        alts = "|".join(re.escape(t) for t in sorted(token_map, key=len, reverse=True))
        tokens = re.compile(rf"(?<![a-z0-9/])(?:{alts})(?![a-z0-9/])")
    patterns = tuple((re.compile(str(p)), str(r)) for p, r in raw.get("patterns", []))
    emoji = {str(k): str(v) for k, v in raw.get("emoji", {}).items()}
    return _ShorthandConfig(tokens, token_map, patterns, emoji)


def _is_word_char(ch: str) -> bool:
    """Letter, mark or number in any script (the "character class" the offsets preserve)."""
    return unicodedata.category(ch)[0] in "LMN"


def _is_symbol(ch: str) -> bool:
    cat = unicodedata.category(ch)
    return cat in ("So", "Sk", "Cs", "Co", "Cn") or ch in "‍️︎"


def _devanagari_run(text: str, start: int, cfg: Settings) -> tuple[Chars, int]:
    end = start
    while end < len(text) and is_devanagari(text[end]):
        end += 1
    word = text[start:end]
    latin = transliterate_devanagari(word, cfg)
    letters = [i for i in range(start, end) if unicodedata.category(text[i]).startswith("L")] or [start]
    out: Chars = []
    for j, ch in enumerate(latin):
        approx = start + (j * (end - start)) // max(len(latin), 1)
        anchor = max((i for i in letters if i <= approx), default=letters[0])
        out.append((ch, anchor))
    return out, end


def _first_pass(text: str, sc: _ShorthandConfig, cfg: Settings) -> Chars:
    chars: Chars = []
    i = 0
    while i < len(text):
        ch = text[i]
        if is_devanagari(ch):
            run, i = _devanagari_run(text, i, cfg)
            chars.extend(run)
            chars.append((" ", i - 1))
            continue
        if ch in sc.emoji:
            chars.extend((c, i) for c in f" {sc.emoji[ch]} ")
        elif _is_symbol(ch):
            chars.append((" ", i))
        else:
            for c in unicodedata.normalize("NFKC", ch).lower():
                chars.append((c, i))
        i += 1
    return chars


def _substitute(chars: Chars, pattern: re.Pattern[str], replace: str | dict[str, str]) -> Chars:
    """Regex substitution over (char, offset) pairs; the replacement points at the match's first word char."""
    text = "".join(c for c, _ in chars)
    out: Chars = []
    last = 0
    for m in pattern.finditer(text):
        out.extend(chars[last : m.start()])
        anchor = next((chars[k][1] for k in range(m.start(), m.end()) if _is_word_char(text[k])), None)
        if anchor is None:
            anchor = chars[m.start()][1]
        new = replace[m.group(0)] if isinstance(replace, dict) else m.expand(replace)
        out.extend((c, anchor) for c in new)
        last = m.end()
    out.extend(chars[last:])
    return out


def _collapse_repeats(chars: Chars) -> Chars:
    text = "".join(c for c, _ in chars)
    keep = [True] * len(chars)
    for m in _REPEAT.finditer(text):
        for k in range(m.start() + 2, m.end()):
            keep[k] = False
    return [pair for pair, k in zip(chars, keep, strict=True) if k]


def _punctuation_and_space(chars: Chars) -> Chars:
    out: Chars = []
    for c, off in chars:
        c = c if _is_word_char(c) else " "
        if c == " " and (not out or out[-1][0] == " "):
            continue
        out.append((c, off))
    if out and out[-1][0] == " ":
        out.pop()
    return out


def normalise_with_offsets(text: str, cfg: Settings | None = None) -> tuple[str, list[int]]:
    """Normalised complaint and, per character, its index in ``text``."""
    cfg = cfg or get_settings()
    sc = compiled(cfg, "shorthand", _build)
    chars = _collapse_repeats(_first_pass(text or "", sc, cfg))
    if sc.tokens is not None:
        chars = _substitute(chars, sc.tokens, sc.token_map)
    for pattern, replacement in sc.patterns:
        chars = _substitute(chars, pattern, replacement)
    chars = _punctuation_and_space(chars)
    return "".join(c for c, _ in chars), [off for _, off in chars]


def normalise(text: str, cfg: Settings | None = None) -> str:
    """Normalised complaint without offsets (phrases in the lexicon go through the same steps)."""
    return normalise_with_offsets(text, cfg)[0]


def emoji_seen(text: str) -> list[str]:
    """Emoji/symbols present in the original complaint, in order of first appearance."""
    seen: list[str] = []
    for ch in text or "":
        if unicodedata.category(ch) == "So" and ch not in seen:
            seen.append(ch)
    return seen


__all__ = ["emoji_seen", "normalise", "normalise_with_offsets"]
