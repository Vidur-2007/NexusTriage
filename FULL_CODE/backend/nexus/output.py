"""Submission writer and format validator (README "What to submit"; ``evaluate.load_submission``).

``write_submission(results, path)`` writes the 5 columns (``ABSTAIN`` literal, ``;``-joined flags,
confidence rounded to 4 dp). ``validate_submission(path, intake_path, cfg)`` repeats every check of
the official ``load_submission`` without exiting, plus the "one row per test visit" check, and
returns the list of problems (empty = valid). The CLI refuses to report a score otherwise.
"""

from __future__ import annotations

import csv
from collections.abc import Sequence
from pathlib import Path

import pandas as pd

from nexus.config import Settings
from nexus.contracts import TriageResult

SUB_COLS = ["visit_id", "triage_level", "department", "red_flags", "confidence"]
_LEVELS = {"1", "2", "3", "4", "5", "ABSTAIN"}
_MAX_EXAMPLES = 5


def write_submission(results: Sequence[TriageResult], path: Path) -> Path:
    """Write predictions in the official submission format."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(SUB_COLS)
        for r in results:
            conf = "" if r.confidence is None else f"{r.confidence:.4f}"
            writer.writerow([r.visit_id, str(r.level), r.department, ";".join(r.red_flags), conf])
    return path


def _problem(label: str, bad: list[object]) -> str:
    return f"{len(bad)} {label}, e.g. {bad[:_MAX_EXAMPLES]}"


def _row_problems(sub: pd.DataFrame, cfg: Settings) -> list[str]:
    problems: list[str] = []
    level = sub["triage_level"].str.strip().str.upper()
    level = level.where(level == "ABSTAIN", level.str.replace(r"\.0$", "", regex=True))
    bad = sub.loc[~level.isin(_LEVELS), "visit_id"].tolist()
    if bad:
        problems.append(_problem("invalid triage_level value(s)", bad))
    depts = {d.lower() for d in cfg.departments.departments}
    dept = sub["department"].str.strip()
    blank_ok = (dept == "") & (level == "ABSTAIN")
    bad = sub.loc[~dept.str.lower().isin(depts) & ~blank_ok, "visit_id"].tolist()
    if bad:
        problems.append(_problem("unknown or blank department(s) (blank only allowed on ABSTAIN)", bad))
    codes = set(cfg.rules.red_flag_codes)
    bad = [
        vid
        for vid, raw in zip(sub["visit_id"], sub["red_flags"], strict=True)
        if any(t.strip().upper() not in codes for t in raw.replace(",", ";").split(";") if t.strip())
    ]
    if bad:
        problems.append(_problem("row(s) with unknown red-flag codes", bad))
    conf = pd.to_numeric(sub["confidence"].replace("", None), errors="coerce")
    bad_mask = (conf.isna() & (sub["confidence"].str.strip() != "")) | (conf < 0) | (conf > 1)
    if bad_mask.any():
        problems.append(_problem("invalid confidence value(s)", sub.loc[bad_mask, "visit_id"].tolist()))
    return problems


def validate_submission(path: Path, intake_path: Path | None, cfg: Settings) -> list[str]:
    """Return every format problem in a submission file (empty list = valid)."""
    try:
        sub = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8")
    except (OSError, UnicodeDecodeError, pd.errors.ParserError) as exc:
        return [f"cannot read {path} as UTF-8 CSV: {exc}"]
    sub.columns = [c.strip().lower() for c in sub.columns]
    missing = [c for c in SUB_COLS if c not in sub.columns]
    if missing or len(set(sub.columns)) != len(sub.columns):
        return [f"columns must be exactly {SUB_COLS} (missing {missing}, found {list(sub.columns)})"]
    sub["visit_id"] = sub["visit_id"].str.strip()
    problems: list[str] = []
    if (sub["visit_id"] == "").any():
        problems.append(f"{int((sub['visit_id'] == '').sum())} row(s) with an empty visit_id")
    dups = sub.loc[sub["visit_id"].duplicated(), "visit_id"].tolist()
    if dups:
        problems.append(_problem("duplicate visit_id(s)", dups))
    problems += _row_problems(sub, cfg)
    if intake_path is not None:
        expected = set(pd.read_csv(intake_path, usecols=["visit_id"], dtype=str)["visit_id"].str.strip())
        absent = sorted(expected - set(sub["visit_id"]))
        if absent:
            problems.append(_problem("intake visit(s) with no prediction", list(absent)))
    return problems
