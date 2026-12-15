"""Language fairness table and language guess (Part C spec "Language fairness")."""

from __future__ import annotations

import pandas as pd
import pytest

from nexus.config import Settings
from nexus.text.fairness import _table
from nexus.text.script import detect_language


def _rows(
    lang: str, n_em: int, caught_flag: int, caught_level: int, labelled: int
) -> list[dict[str, object]]:
    return [
        {
            "language": lang,
            "emergency": True,
            "any_flag": i < caught_flag,
            "any_candidate": False,
            "labelled_flag": i < labelled,
            "level": "2" if i < caught_level else "4",
        }
        for i in range(n_em)
    ] + [
        {"language": lang, "emergency": False, "any_flag": False, "any_candidate": False,
         "labelled_flag": False, "level": "4"}
    ]  # fmt: skip


def test_table_recalls_and_gaps() -> None:
    frame = pd.DataFrame(
        _rows("en", 10, 9, 10, 9) + _rows("te-latn", 10, 7, 9, 7) + _rows("junk", 4, 0, 2, 3)
    )
    t = _table(frame)
    en, te = t["by_language"]["en"], t["by_language"]["te-latn"]
    assert en["any_flag_recall"] == 0.9
    assert en["labelled_flag_recall"] == 1.0
    assert te["any_flag_recall_gap_to_en_points"] == 20.0
    assert te["pipeline_recall"] == 0.9
    assert te["non_emergency_flag_rate"] == 0.0
    below = {(b["language"], b["metric"]) for b in t["below_english"]}
    assert ("te-latn", "any_flag_recall") in below
    assert ("te-latn", "pipeline_recall") in below
    assert not any(lang == "junk" for lang, _ in below)  # junk is shown, never a language gap
    assert t["overall"]["n_emergency"] == 24


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("need medicine refill", "en"),
        ("marundhu vaanga vandhen. ooru la irundhu vandhom", "ta-latn"),
        ("mandulu kosam vachhanu", "te-latn"),
        ("oshudh nite eshechhi", "bn-latn"),
        ("aushadh pahije. gavahun aalo", "mr-latn"),
        ("har mahine wali goli chahiye", "hinglish"),
        ("na", "unknown"),
    ],
)
def test_fit_period_marker_words(base_settings: Settings, text: str, lang: str) -> None:
    assert detect_language(text, text, base_settings) == lang
