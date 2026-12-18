"""One row per pack visit with our pipeline's reading of it, shared by the L3 ops features (F8, F20, F24,
F36, F37; L3 spec "Shared precompute").

``tools/ops_precompute.py`` runs ``triage_frame`` over ``intake_train.csv`` and ``intake_test.csv`` once and
writes ``reports/ops_visits.csv`` plus ``ops_visits.meta.json`` (the data dir and config hash it was built
from). ``load_visits`` reads that file (cached by its modification time) only when the stamp matches the
running settings; otherwise (missing, other data, changed config) it triages only the requested day, on
demand, and keeps that day in memory, so endpoints still work without the precompute (slower). Dates and hours come from the pack's ``arrival_log``; levels,
departments, flags, language and vital states come from our pipeline, not from the labels.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from pathlib import Path

import pandas as pd

from nexus.config import BACKEND_DIR, Settings
from nexus.contracts import VitalName
from nexus.pipeline import read_intake_csv, triage_frame

log = logging.getLogger(__name__)

VISITS_PATH = BACKEND_DIR / "reports" / "ops_visits.csv"
VITALS: tuple[VitalName, ...] = ("bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct")
COLUMNS = [
    "visit_id", "opd_date", "hour", "weekday", "level", "department", "red_flags", "language", "age", "sex",
    "arrival_mode", "pregnant", "fever_days", "is_junk", "usable_vitals",
    *(f"{v}_state" for v in VITALS), "p_emergency", "abstained",
]  # fmt: skip
_DTYPES = {
    "visit_id": str,
    "opd_date": str,
    "level": str,
    "department": str,
    "red_flags": str,
    "pregnant": str,
}
_file_cache: dict[Path, tuple[float, pd.DataFrame]] = {}
_day_cache: dict[tuple[str, str, str], pd.DataFrame] = {}


def compute_visits(cfg: Settings, dates: set[str] | None = None) -> pd.DataFrame:
    """Triage every pack visit (or only those on ``dates``) and return the ``COLUMNS`` frame."""
    arrivals = pd.read_csv(cfg.data_path("arrival_log"), dtype={"visit_id": str, "opd_date": str})
    opd_date = dict(zip(arrivals["visit_id"], arrivals["opd_date"], strict=True))
    frames = []
    for key in ("intake_train", "intake_test"):
        path = cfg.data_path(key)
        if not path.is_file():
            continue
        df = read_intake_csv(path)
        df["opd_date"] = df["visit_id"].map(opd_date).fillna(df["arrival_ts"].str[:10])
        if dates is not None:
            df = df[df["opd_date"].isin(dates)]
        if not df.empty:
            frames.append(_rows(df.reset_index(drop=True)))
    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=COLUMNS)
    out = out.drop_duplicates("visit_id", keep="first")  # a visit appears once even if both files list it
    return out.sort_values(["opd_date", "visit_id"], kind="stable").reset_index(drop=True)


def _rows(df: pd.DataFrame) -> pd.DataFrame:
    results = triage_frame(df, explain=False)
    arrival = pd.to_datetime(df["arrival_ts"])
    months = pd.to_numeric(df["age_months"], errors="coerce")
    age = (months / 12).where(months.notna(), pd.to_numeric(df["age_years"], errors="coerce"))
    rows = []
    for i, r in enumerate(results):
        rows.append({
            "visit_id": r.visit_id, "opd_date": df.at[i, "opd_date"], "hour": int(arrival[i].hour),
            "weekday": arrival[i].strftime("%a"), "level": str(r.level), "department": r.department,
            "red_flags": "|".join(r.red_flags), "language": r.text.language, "age": round(float(age[i]), 2),
            "sex": df.at[i, "sex"], "arrival_mode": df.at[i, "arrival_mode"],
            "pregnant": "" if pd.isna(df.at[i, "pregnant"]) else str(df.at[i, "pregnant"]),
            "fever_days": r.text.fever_days, "is_junk": r.text.is_junk, "usable_vitals": r.vitals.usable_count,
            **{f"{v}_state": r.vitals.readings[v].state for v in VITALS},
            "p_emergency": round(r.model.p_emergency, 4), "abstained": r.level == "ABSTAIN",
        })  # fmt: skip
    return pd.DataFrame(rows, columns=COLUMNS)


def pipeline_hash(cfg: Settings) -> str:
    """Hash of every setting except the feature packs' ``config/features/*.yaml`` (which do not change
    how a visit is triaged), plus the model files present (names and sizes: stub vs real bundle), so
    tuning a feature does not invalidate the precompute but other models do."""
    dumped = cfg.model_dump(mode="json", exclude={"features", "config_hash", "config_dir"})
    mdir = cfg.resolved_models_dir
    models = (
        sorted((str(f.relative_to(mdir)), f.stat().st_size) for f in mdir.rglob("*") if f.is_file())
        if mdir.is_dir()
        else []
    )
    blob = json.dumps({"config": dumped, "models": models}, sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def _stamp(cfg: Settings) -> dict[str, str]:
    return {"data_dir": str(cfg.resolved_data_dir), "pipeline_hash": pipeline_hash(cfg)}


def write_visits(cfg: Settings, visits: pd.DataFrame, path: Path = VISITS_PATH) -> None:
    """Write the precomputed visits and the stamp ``load_visits`` checks before trusting them."""
    path.parent.mkdir(parents=True, exist_ok=True)
    visits.to_csv(path, index=False)
    path.with_suffix(".meta.json").write_text(json.dumps(_stamp(cfg), indent=2) + "\n", encoding="utf-8")


def _fresh(cfg: Settings, path: Path) -> bool:
    meta = path.with_suffix(".meta.json")
    if not (path.is_file() and meta.is_file()):
        return False
    stamp: dict[str, str] = json.loads(meta.read_text(encoding="utf-8"))
    return stamp == _stamp(cfg)


def load_visits(cfg: Settings, date: str | None = None, path: Path = VISITS_PATH) -> pd.DataFrame:
    """Visits from ``reports/ops_visits.csv`` (all, or one ``date``) when it was built from these settings;
    otherwise computed on demand."""
    if _fresh(cfg, path):
        mtime = path.stat().st_mtime
        cached = _file_cache.get(path)
        if cached is None or cached[0] != mtime:
            df = pd.read_csv(path, dtype=_DTYPES, keep_default_na=False, na_values={"fever_days": [""]})
            _file_cache[path] = (mtime, df)
            cached = _file_cache[path]
        visits = cached[1]
        return visits if date is None else visits[visits["opd_date"] == date].reset_index(drop=True)
    key = (str(cfg.resolved_data_dir), pipeline_hash(cfg), date or "*")
    if key not in _day_cache:
        start = time.perf_counter()
        _day_cache[key] = compute_visits(cfg, None if date is None else {date})
        log.info(
            "ops visits for %s computed on demand in %.1f s", date or "all days", time.perf_counter() - start
        )
    return _day_cache[key]


__all__ = ["COLUMNS", "VISITS_PATH", "compute_visits", "load_visits", "write_visits"]
