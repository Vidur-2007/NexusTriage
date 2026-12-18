"""Model monitoring: input drift and abstain rate vs the holdout (L3 spec F24; catalogue 160, 161).

The same statistics are computed for the reference (the holdout split, ``tools/monitor_reference.py`` →
``reports/monitor_reference.json``) and for a live window (the last ``window`` triages in
``triage_history``, or an uploaded file): level mix, abstain rate, p_emergency histogram, complaint
language, missing rate per vital, junk-complaint rate, arrival mode and age band. Each statistic gets a
population stability index (PSI) and a status from ``config/features/monitor.yaml``; a drifted one also
gets a plain line naming its biggest change ("Language mix shifted: te-latn 18% vs 6% in holdout").
"""

from __future__ import annotations

import json
import logging
import math
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Literal

import pandas as pd
from fastapi import FastAPI
from pydantic import BaseModel, Field
from sqlalchemy import select

from nexus.config import Settings
from nexus.contracts import IntakeRecord, TriageResult
from nexus.db.models import IntakeRecordRow, TriageHistoryRow
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.opsdata import VITALS, load_visits, pipeline_hash

log = logging.getLogger(__name__)
REFERENCE_PATH = Path(__file__).resolve().parents[3] / "reports" / "monitor_reference.json"
Status = Literal["ok", "watch", "drift", "too_few"]
LEVELS = ["1", "2", "3", "4", "5", "ABSTAIN"]
EPS = 1e-4
LABELS = {
    "level": "Level mix", "p_emergency": "Emergency probability", "language": "Language mix",
    "junk": "Junk complaints", "arrival_mode": "Arrival mode", "age_band": "Age bands",
    **{f"missing_{v}": f"Missing {v.replace('_', ' ')}" for v in VITALS},
}  # fmt: skip


class Stat(BaseModel):
    key: str
    label: str
    reference: dict[str, float] = Field(description="share per category in the reference")
    live: dict[str, float]
    psi: float | None
    status: Status
    line: str | None = Field(description="plain sentence for a drifted or watched input")
    top_category: str | None = None


class MonitorResponse(BaseModel):
    reference_label: str
    reference_n: int
    live_label: str
    live_n: int
    abstain: dict[str, Any] = Field(description="reference, live, band, status")
    overall: Status
    stats: list[Stat]
    thresholds: dict[str, float]


def _band(age: float, bands: list[list[Any]]) -> str:
    for lo, hi, label in bands:
        if float(lo) <= age < float(hi):
            return str(label)
    return "unknown"


def frame(results: list[TriageResult], records: dict[str, IntakeRecord]) -> pd.DataFrame:
    """The per-visit columns the statistics need, from triage results and their intake records."""
    rows = []
    for r in results:
        rec = records.get(r.visit_id)
        age = rec.age if rec is not None else None
        rows.append({
            "level": str(r.level), "language": r.text.language, "p_emergency": r.model.p_emergency,
            "is_junk": bool(r.text.is_junk), "arrival_mode": rec.arrival_mode if rec else "unknown", "age": age,
            **{f"{v}_state": r.vitals.readings[v].state for v in VITALS},
        })  # fmt: skip
    return pd.DataFrame(rows)


def _shares(values: pd.Series) -> dict[str, float]:
    n = len(values)
    if n == 0:
        return {}
    return {str(k): round(float(c) / n, 4) for k, c in values.astype(str).value_counts().sort_index().items()}


def statistics(
    df: pd.DataFrame, mcfg: dict[str, Any], age_bands: list[list[Any]]
) -> dict[str, dict[str, float]]:
    """Category shares per statistic (pure)."""
    if df.empty:
        return {}
    bins = int(mcfg.get("p_emergency_bins", 10))
    p = pd.to_numeric(df["p_emergency"], errors="coerce").fillna(0).clip(0, 1)
    edges = [round(i / bins, 2) for i in range(bins + 1)]
    labels = [f"{edges[i]:.1f}-{edges[i + 1]:.1f}" for i in range(bins)]
    out: dict[str, dict[str, float]] = {
        "level": {lv: round(float((df["level"].astype(str) == lv).mean()), 4) for lv in LEVELS},
        "p_emergency": _shares(pd.cut(p, edges, labels=labels, include_lowest=True).astype(str)),
        "language": _shares(df["language"].fillna("unknown")),
        "junk": {"junk": round(float(df["is_junk"].astype(str).str.lower().isin(["true", "1"]).mean()), 4)},
        "arrival_mode": _shares(df["arrival_mode"].fillna("unknown")),
        "age_band": _shares(pd.to_numeric(df["age"], errors="coerce").map(lambda a: "unknown" if pd.isna(a) else _band(float(a), age_bands))),
    }  # fmt: skip
    out["junk"]["ok"] = round(1 - out["junk"]["junk"], 4)
    for v in VITALS:
        miss = round(float((df[f"{v}_state"].astype(str) == "missing").mean()), 4)
        out[f"missing_{v}"] = {"missing": miss, "present": round(1 - miss, 4)}
    return out


def psi(reference: dict[str, float], live: dict[str, float]) -> float:
    """Population stability index over the union of categories (shares floored at 1e-4)."""
    total = 0.0
    for k in set(reference) | set(live):
        e, a = max(reference.get(k, 0.0), EPS), max(live.get(k, 0.0), EPS)
        total += (a - e) * math.log(a / e)
    return round(total, 4)


def _status(value: float, mcfg: dict[str, Any]) -> Status:
    if value < float(mcfg.get("psi_watch", 0.1)):
        return "ok"
    return "watch" if value < float(mcfg.get("psi_drift", 0.25)) else "drift"


def _line(key: str, reference: dict[str, float], live: dict[str, float]) -> tuple[str, str]:
    cat = max(set(reference) | set(live), key=lambda k: abs(live.get(k, 0.0) - reference.get(k, 0.0)))
    label = LABELS.get(key, key)
    return cat, f"{label} shifted: {cat} {live.get(cat, 0.0):.0%} vs {reference.get(cat, 0.0):.0%} in holdout"


def compare(
    ref: dict[str, dict[str, float]], live: dict[str, dict[str, float]], live_n: int, mcfg: dict[str, Any]
) -> tuple[list[Stat], dict[str, Any], Status]:
    """PSI and status per statistic, the abstain check and the overall status (pure)."""
    few = live_n < int(mcfg.get("min_live", 30))
    stats: list[Stat] = []
    for key, r in ref.items():
        lv = live.get(key, {})
        value = psi(r, lv) if lv else None
        status: Status = "too_few" if few or value is None else _status(value, mcfg)
        cat, line = _line(key, r, lv) if status in ("watch", "drift") else (None, None)
        stats.append(
            Stat(
                key=key,
                label=LABELS.get(key, key),
                reference=r,
                live=lv,
                psi=value,
                status=status,
                line=line,
                top_category=cat,
            )
        )
    band = float(mcfg.get("abstain_band", 0.05))
    ra, la = ref.get("level", {}).get("ABSTAIN", 0.0), live.get("level", {}).get("ABSTAIN", 0.0)
    gap = abs(la - ra)
    a_status: Status = "too_few" if few else "ok" if gap <= band else "watch" if gap <= 2 * band else "drift"
    abstain = {"reference": ra, "live": la, "band": band, "status": a_status}
    order = {"too_few": 0, "ok": 1, "watch": 2, "drift": 3}
    worst = max([s.status for s in stats] + [a_status], key=lambda s: order[s])
    overall: Status = "too_few" if few else worst
    return stats, abstain, overall


def _split_dates(cfg: Settings, split: str) -> list[str]:
    rng = cfg.paths.splits[split]
    d, out = rng.start, []
    while d <= rng.end:
        out.append(d.isoformat())
        d += timedelta(days=1)
    return out


def compute_reference(cfg: Settings) -> dict[str, Any]:
    """Reference statistics from the holdout visits (what ``tools/monitor_reference.py`` writes)."""
    mcfg = feature_cfg(cfg, "monitor")
    split = str(mcfg.get("reference_split", "holdout"))
    dates = _split_dates(cfg, split)
    v = load_visits(cfg)
    v = v[v["opd_date"].isin(dates)]
    return {
        "label": f"{split} {dates[0]} – {dates[-1]}",
        "n": len(v),
        "pipeline_hash": pipeline_hash(cfg),
        "stats": statistics(v, mcfg, feature_cfg(cfg, "ops").get("age_bands") or []),
    }


_ref_cache: dict[str, dict[str, Any]] = {}


def reference(cfg: Settings, path: Path = REFERENCE_PATH) -> dict[str, Any]:
    """The stored reference when it matches this pipeline; otherwise computed once and cached."""
    if path.is_file():
        stored: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        if stored.get("pipeline_hash") == pipeline_hash(cfg):
            return stored
        log.warning("monitor reference %s is from another pipeline config; recomputing", path)
    key = pipeline_hash(cfg) + str(cfg.resolved_data_dir)
    if key not in _ref_cache:
        _ref_cache[key] = compute_reference(cfg)
    return _ref_cache[key]


def live_frame(app: FastAPI, window: int, day: date | None = None) -> pd.DataFrame:
    """The last ``window`` triages (latest per visit) from triage_history, with their intake records."""
    with app.state.db.sessions() as s:
        hist = list(
            s.scalars(select(TriageHistoryRow).order_by(TriageHistoryRow.id.desc()).limit(window * 3))
        )
        latest: dict[str, TriageResult] = {}
        for h in hist:
            if h.visit_id not in latest and (day is None or h.created_at.date() == day):
                latest[h.visit_id] = TriageResult.model_validate_json(h.result_json)
            if len(latest) >= window:
                break
        recs = s.scalars(select(IntakeRecordRow).where(IntakeRecordRow.visit_id.in_(list(latest))))
        records = {r.visit_id: IntakeRecord.model_validate_json(r.record_json) for r in recs}
    return frame(list(latest.values()), records)


def monitor(cfg: Settings, live: pd.DataFrame, live_label: str) -> MonitorResponse:
    """Compare a live frame with the reference."""
    mcfg = feature_cfg(cfg, "monitor")
    ref = reference(cfg)
    live_stats = statistics(live, mcfg, feature_cfg(cfg, "ops").get("age_bands") or [])
    stats, abstain, overall = compare(ref["stats"], live_stats, len(live), mcfg)
    return MonitorResponse(
        reference_label=str(ref["label"]), reference_n=int(ref["n"]), live_label=live_label, live_n=len(live),
        abstain=abstain, overall=overall, stats=stats,
        thresholds={k: float(mcfg[k]) for k in ("psi_watch", "psi_drift", "abstain_band", "min_live") if k in mcfg},
    )  # fmt: skip


def briefing_rows(app: FastAPI, cfg: Settings) -> list[list[object]]:
    """Rows for the daily briefing: overall, abstain and every input not ok."""
    window = int(feature_cfg(cfg, "monitor").get("window", 200))
    m = monitor(cfg, live_frame(app, window), f"last {window} triages")
    if m.live_n == 0:
        return []
    rows: list[list[object]] = [["Overall", m.overall, f"{m.live_n} live triages vs {m.reference_label}"]]
    rows.append(
        ["Abstain rate", m.abstain["status"], f"{m.abstain['live']:.0%} vs {m.abstain['reference']:.0%}"]
    )
    rows += [[s.label, s.status, s.line or ""] for s in m.stats if s.status in ("watch", "drift")]
    return rows


__all__ = ["MonitorResponse", "Stat", "briefing_rows", "compare", "compute_reference", "frame", "live_frame",
           "monitor", "psi", "reference", "statistics"]  # fmt: skip
