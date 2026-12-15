"""Script handling and language guess (Part C spec, step 2; ``config/text/languages.yaml``).

``transliterate_devanagari(word, cfg)`` turns one Devanagari word into simplified Hinglish spelling:
ITRANS via ``indic-transliteration``, drop the word-final inherent "a" (बुखार -> bukhAra -> bukhar),
flatten long vowels, retroflex and nasal marks, then apply the respelling map.

``detect_language(original, normalised, cfg)`` returns "hi-deva" when enough of the letters are
Devanagari, otherwise the language whose marker words occur most often in the normalised text
("te-latn", "ta-latn", "bn-latn", "mr-latn", "hinglish", "en"), or "unknown" when none occur.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from indic_transliteration import sanscript

from nexus.config import Settings
from nexus.text._cache import compiled

DEVANAGARI_START, DEVANAGARI_END = 0x0900, 0x097F
LANGUAGE_ORDER = ("te-latn", "ta-latn", "bn-latn", "mr-latn", "hinglish", "en")  # tie-break order

# ITRANS -> simplified Latin, applied in order (longest first where they overlap).
_ITRANS_FLAT: tuple[tuple[str, str], ...] = (
    ("R^i", "ri"),
    (".Dh", "rh"),
    (".D", "r"),
    (".N", "n"),
    (".h", ""),
    (".a", ""),
    ("~N", "n"),
    ("~n", "n"),
    ("GY", "gy"),
    ("Ch", "chh"),
    ("Sh", "sh"),
    ("x", "ksh"),
    ("A", "a"),
    ("I", "i"),
    ("U", "u"),
    ("T", "t"),
    ("D", "d"),
    ("N", "n"),
    ("M", "n"),
    ("H", "h"),
    ("L", "l"),
)
_VOWELS = set("aeiouAEIOU")
_NON_LETTER = re.compile(r"[^a-z]")


def is_devanagari(ch: str) -> bool:
    """True for a character in the Devanagari Unicode block."""
    return DEVANAGARI_START <= ord(ch) <= DEVANAGARI_END


@dataclass(frozen=True)
class _LanguageConfig:
    min_share: float
    respell: dict[str, str]
    markers: dict[str, frozenset[str]]


def _build(cfg: Settings) -> _LanguageConfig:
    raw = cfg.text.get("languages", {})
    markers = {lang: frozenset(str(w) for w in words) for lang, words in raw.get("markers", {}).items()}
    respell = {str(k): str(v) for k, v in raw.get("respell", {}).items()}
    return _LanguageConfig(float(raw.get("devanagari_min_share", 0.3)), respell, markers)


@lru_cache(maxsize=4096)
def _itrans(word: str) -> str:
    # The candra-o (ऑ / ॉ) of English loanwords has no ITRANS letter; treat it as o.
    word = word.replace("ॉ", "ो").replace("ऑ", "ओ")
    out: str = sanscript.transliterate(word, sanscript.DEVANAGARI, sanscript.ITRANS)
    # Word-final inherent "a" after a consonant is silent in Hindi (schwa deletion).
    if len(out) > 2 and out.endswith("a") and out[-2] not in _VOWELS:
        out = out[:-1]
    for src, dst in _ITRANS_FLAT:
        out = out.replace(src, dst)
    return _NON_LETTER.sub("", out.lower())


def transliterate_devanagari(word: str, cfg: Settings) -> str:
    """One Devanagari word -> simplified Hinglish spelling (may be "" for a lone mark)."""
    lc = compiled(cfg, "languages", _build)
    latin = _itrans(word)
    return lc.respell.get(latin, latin)


def detect_language(original: str, normalised: str, cfg: Settings) -> str:
    """Language guess for the complaint (contract ``TextAnalysis.language``)."""
    lc = compiled(cfg, "languages", _build)
    letters = [ch for ch in original if ch.isalpha() or is_devanagari(ch)]
    if letters and sum(is_devanagari(ch) for ch in letters) / len(letters) >= lc.min_share:
        return "hi-deva"
    tokens = normalised.split()
    scores = {lang: sum(t in lc.markers.get(lang, frozenset()) for t in tokens) for lang in LANGUAGE_ORDER}
    best = max(LANGUAGE_ORDER, key=lambda lang: (scores[lang], -LANGUAGE_ORDER.index(lang)))
    return best if scores[best] > 0 else "unknown"
