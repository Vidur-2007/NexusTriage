"""File-driven test: every examples_positive / examples_negative line of config/lexicon/RF_*.yaml (owner C)."""

from __future__ import annotations

from typing import Any

import pytest

from nexus.config import get_settings
from nexus.text import analyse
from tests.text.conftest import make_rec

CFG = get_settings()
CASES: list[Any] = []
for stem, spec in sorted(CFG.lexicon.items()):
    record = spec.get("example_record") or {}
    for i, text in enumerate(spec.get("examples_positive") or []):
        CASES.append(pytest.param(spec["code"], text, record, True, id=f"{stem}-pos{i}"))
    for i, text in enumerate(spec.get("examples_constructed_positive") or []):
        CASES.append(pytest.param(spec["code"], text, record, True, id=f"{stem}-built{i}"))
    for i, text in enumerate(spec.get("examples_negative") or []):
        CASES.append(pytest.param(spec["code"], text, record, False, id=f"{stem}-neg{i}"))


def test_every_lexicon_file_has_examples() -> None:
    for stem, spec in CFG.lexicon.items():
        assert spec.get("code") == stem
        assert spec.get("definition")
        real = spec.get("examples_positive") or []
        built = spec.get("examples_constructed_positive") or []
        assert real, stem  # at least one positive taken from the fit-period data
        assert len(real) + len(built) >= 2, stem
        assert spec.get("examples_negative"), stem


@pytest.mark.parametrize(("code", "text", "record", "positive"), CASES)
def test_example(code: str, text: str, record: dict[str, Any], positive: bool) -> None:
    a = analyse(make_rec(text, **record), CFG)
    codes = {f.code for f in a.flags}
    assert (code in codes) is positive, (text, [f.context_rule for f in a.flags + a.candidate_flags])
