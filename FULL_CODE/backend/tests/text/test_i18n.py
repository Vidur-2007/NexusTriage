"""UI label translations for Part D (``FULL_CODE/docs/i18n/{en,hi,te}.json``): same keys, right script."""

from __future__ import annotations

import json
import re

import pytest

from nexus.config import FULL_CODE_DIR

I18N = FULL_CODE_DIR / "docs" / "i18n"
SCRIPTS = {"hi": re.compile(r"[ऀ-ॿ]"), "te": re.compile(r"[ఀ-౿]")}


def _load(lang: str) -> dict[str, str]:
    data = json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return {str(k): str(v) for k, v in data.items()}


@pytest.mark.parametrize("lang", ["hi", "te"])
def test_same_keys_as_english_and_native_script(lang: str) -> None:
    en, other = _load("en"), _load(lang)
    assert set(other) == set(en)
    assert all(v.strip() for v in other.values())
    native = [k for k, v in other.items() if SCRIPTS[lang].search(v)]
    assert len(native) == len(other)  # every label is at least partly in the target script


@pytest.mark.parametrize("lang", ["hi", "te"])
def test_numbers_and_codes_survive(lang: str) -> None:
    en, other = _load("en"), _load(lang)
    for key, text in en.items():
        for token in re.findall(r"Alt\+\d|Enter|SpO2|\bBP\b|\bENT\b|\d+", text):
            assert token in other[key], (lang, key, token)
