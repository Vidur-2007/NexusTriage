"""Lexicon evaluation scoring (owner C)."""

from __future__ import annotations

import pandas as pd

from nexus.config import get_settings
from nexus.text import analyse
from nexus.text.evaluate import _target_check, score_split
from tests.text.conftest import make_rec

CFG = get_settings()


def test_score_split_counts_and_any_flag_recall() -> None:
    complaints = ["saanp ne kaata", "chest pain since morning", "bukhar hai", "khansi hai"]
    rows = pd.DataFrame(
        {
            "red_flags": ["RF_SNAKEBITE", "RF_CHEST_PAIN_CARDIAC", "RF_SEPSIS_SIGNS", ""],
            "true_emergency": ["1", "1", "1", "0"],
        }
    )
    analyses = [analyse(make_rec(c), CFG) for c in complaints]
    codes = ["RF_CHEST_PAIN_CARDIAC", "RF_SEPSIS_SIGNS", "RF_SNAKEBITE"]
    s = score_split(rows, analyses, codes, codes)
    assert s["micro_all_codes"]["tp"] == 2
    assert s["micro_all_codes"]["fn"] == 1
    assert s["micro_all_codes"]["fp"] == 0
    assert s["emergency_recall_any_flag"] == round(2 / 3, 4)
    assert s["per_code"]["RF_SEPSIS_SIGNS"]["recall"] == 0.0


def test_target_check_separates_codes_without_output() -> None:
    per_code = {
        "RF_A": {"support": 12, "tp": 10, "fp": 0, "fn": 2, "precision": 1.0},
        "RF_B": {"support": 12, "tp": 6, "fp": 4, "fn": 6, "precision": 0.6},
        "RF_C": {"support": 11, "tp": 0, "fp": 0, "fn": 11, "precision": 0.0},
        "RF_D": {"support": 3, "tp": 0, "fp": 5, "fn": 3, "precision": 0.0},  # under 10 cases: not checked
    }
    t = _target_check({"per_code": per_code, "micro_all_codes": {"f1": 0.72}})
    assert t["micro_f1_met"]
    assert t["codes_below_precision_target"] == {"RF_B": 0.6}
    assert t["codes_not_emitted"] == ["RF_C"]
    assert not t["precision_met"]
