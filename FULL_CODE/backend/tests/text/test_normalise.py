"""Normaliser, offsets, Devanagari and language guess (Part C spec, tests; owner C)."""

from __future__ import annotations

import unicodedata

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from nexus.config import get_settings
from nexus.text.normalise import emoji_seen, normalise, normalise_with_offsets
from nexus.text.script import detect_language, transliterate_devanagari

CFG = get_settings()
EMOJI_WORDS = set(CFG.text["shorthand"]["emoji"])


def _word_class(ch: str) -> bool:
    return unicodedata.category(ch)[0] in "LMN"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("c/o fever x3d", "complains of fever for 3 days"),
        ("C/O running nose x 2d, body pain", "complains of running nose for 2 days body pain"),
        ("k/c/o DM, SOB b4 lunch", "known case of dm breathless before lunch"),
        ("h/o LOC", "history of loss of consciousness"),
        ("pt c/o slipped 1d back", "patient complains of slipped 1 days back"),
        ("cough 3wk, pain 11hrs back, pimples 8mo", "cough 3 weeks pain 11 hours back pimples 8 months"),
        ("problemmmm!! sooo bad??", "problemm soo bad"),
        ("ULTI 🤮 aur 🙏🙏", "ulti vomit aur"),
        ("", ""),
        ("  --  ", ""),
    ],
)
def test_normalise(raw: str, expected: str) -> None:
    assert normalise(raw, CFG) == expected


def test_shorthand_only_whole_tokens() -> None:
    # "sob" inside "sobbing" and "pt" inside "optic" are not shorthand.
    assert normalise("sobbing, optic", CFG) == "sobbing optic"


@pytest.mark.parametrize(
    ("deva", "latin"),
    [
        ("बुखार", "bukhar"),
        ("दर्द", "dard"),
        ("पसीना", "pasina"),
        ("नहीं", "nahi"),
        ("में", "mein"),
        ("साँप", "saanp"),
        ("डॉक्टर", "doctor"),
        ("उल्टी", "ulti"),
    ],
)
def test_transliterate(deva: str, latin: str) -> None:
    assert transliterate_devanagari(deva, CFG) == latin


def test_devanagari_sentence_and_offsets() -> None:
    raw = "मुझे बुखार है"
    norm, offsets = normalise_with_offsets(raw, CFG)
    assert norm == "mujhe bukhar hai"
    start = norm.index("bukhar")
    assert raw[offsets[start] : offsets[start + len("bukhar") - 1] + 1] == "बुखार"
    assert offsets[start] == raw.index("बुखार")


def test_offsets_map_shorthand_and_case_back() -> None:
    raw = "Pt c/o CHEST pain"
    norm, offsets = normalise_with_offsets(raw, CFG)
    i = norm.index("chest")
    assert raw[offsets[i] : offsets[i + 4] + 1] == "CHEST"
    j = norm.index("complains")
    assert raw[offsets[j]] == "c"


@pytest.mark.parametrize(
    ("raw", "lang"),
    [
        ("मुझे 3 दिन से बुखार है", "hi-deva"),
        ("mujhe 3 din se bukhar hai", "hinglish"),
        ("chest pain since morning", "en"),
        ("5 gantala mundu paamu karichindi", "te-latn"),
        ("amar 5 din dhore phora hoyechhe", "bn-latn"),
        ("majhya bhavala 2 divsapasun thandi wajun taap yetoy", "mr-latn"),
        ("enakku 3 naal kaichal irukku", "ta-latn"),
        ("xyz qq", "unknown"),
    ],
)
def test_language(raw: str, lang: str) -> None:
    assert detect_language(raw, normalise(raw, CFG), CFG) == lang


def test_emoji_seen() -> None:
    assert emoji_seen("dard 🙏🙏 😢") == ["🙏", "😢"]


TEXT = st.text(
    alphabet=st.one_of(
        st.characters(codec="utf-8", exclude_categories=("Cs",)),
        st.sampled_from(list("c/o x3d pt sob बुखार साँप ॉ ि 🤮🙏!?.,")),
    ),
    max_size=80,
)


@settings(max_examples=300, deadline=None)
@given(TEXT)
def test_offsets_valid_and_same_class(raw: str) -> None:
    norm, offsets = normalise_with_offsets(raw, CFG)
    assert len(norm) == len(offsets)
    assert all(0 <= o < len(raw) for o in offsets)
    assert offsets == sorted(offsets)
    assert norm == norm.strip()
    assert "  " not in norm
    for ch, off in zip(norm, offsets, strict=True):
        if ch != " ":
            assert _word_class(ch)
            assert _word_class(raw[off]) or raw[off] in EMOJI_WORDS, (ch, raw[off], raw)
