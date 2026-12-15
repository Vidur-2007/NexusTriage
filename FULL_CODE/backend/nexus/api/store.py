"""Read-only access to the files the API serves (no heavy computation per request).

Latest holdout run (``results/<run_id>/score.json`` and ``rule_hits.json``, written by
``python -m nexus run --split holdout``), the score ladder, Part B/C reports under
``backend/reports/``, and the demo-case records read once from the pack and cached.
"""

from __future__ import annotations

import csv
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from nexus.config import BACKEND_DIR, Settings
from nexus.contracts import IntakeRecord
from nexus.pipeline import read_intake_csv, records_from_frame

REPORTS_DIR = BACKEND_DIR / "reports"
HOLDOUT_SUFFIX = "-holdout"


def _holdout_runs(cfg: Settings, required_file: str) -> list[Path]:
    root = cfg.resolved_results_dir
    if not root.is_dir():
        return []
    return sorted(
        p
        for p in root.iterdir()
        if p.is_dir() and p.name.endswith(HOLDOUT_SUFFIX) and (p / required_file).exists()
    )


def read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def latest_score(cfg: Settings) -> tuple[str | None, dict[str, Any] | None]:
    """Run id and score.json of the newest pipeline holdout run (baseline runs excluded)."""
    runs = _holdout_runs(cfg, "score.json")
    if not runs:
        return None, None
    return runs[-1].name, read_json(runs[-1] / "score.json")


def rule_hits(cfg: Settings) -> dict[str, int] | None:
    """Rows per rule from the newest scored holdout run that recorded them (not --check-format runs)."""
    runs = [r for r in _holdout_runs(cfg, "rule_hits.json") if (r / "score.json").exists()]
    data = read_json(runs[-1] / "rule_hits.json") if runs else None
    return {str(k): int(v) for k, v in data["hits"].items()} if data else None


def _number(value: str) -> float | str:
    try:
        return float(value)
    except ValueError:
        return value


def read_ladder(cfg: Settings) -> list[dict[str, Any]]:
    path = cfg.resolved_results_dir / "ladder.csv"
    if not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        return [{k: _number(v) for k, v in row.items()} for row in csv.DictReader(fh)]


def read_report(name: str) -> dict[str, Any]:
    """A JSON report from backend/reports/ (B's and C's), or {} until it exists."""
    return read_json(REPORTS_DIR / name) or {}


@lru_cache(maxsize=4)
def _records(path: str, mtime: float, ids: tuple[str, ...]) -> dict[str, IntakeRecord]:
    df = read_intake_csv(Path(path))
    df = df[df["visit_id"].isin(ids)]
    return {rec.visit_id: rec for rec in records_from_frame(df)}


def records_by_id(cfg: Settings, ids: tuple[str, ...]) -> dict[str, IntakeRecord]:
    """Intake records from intake_train.csv for the given visit ids ({} when the pack is absent)."""
    path = cfg.data_path("intake_train")
    if not path.is_file():
        return {}
    return _records(str(path), path.stat().st_mtime, ids)
