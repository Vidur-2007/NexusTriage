"""Data-quality dashboard over the pack (L3 spec F37; catalogue 300, 303).

Per vital: missing, implausible and recovered shares from the real cleaner (``nexus.vitals`` via the
ops precompute); BP recorded as 0, junk complaints and the language mix; the same by day. "What the
cleaner fixed": five real examples per kind, raw → used, re-run through ``clean_vitals`` so the note
is the cleaner's own.
"""

from __future__ import annotations

from typing import Any

import pandas as pd
from pydantic import BaseModel, Field

from nexus.config import Settings
from nexus.features.l3.config import feature_cfg
from nexus.features.l3.opsdata import load_visits, pipeline_hash
from nexus.pipeline import read_intake_csv, records_from_frame
from nexus.vitals import clean_vitals

VITALS = ["bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct"]
RAW_COLUMNS = ["visit_id", *VITALS, "chief_complaint"]


class FieldQuality(BaseModel):
    field: str
    missing: float
    implausible: float
    recovered: float
    n: int


class DayQuality(BaseModel):
    date: str
    visits: int
    any_missing: float = Field(description="share of visits with at least one vital missing")
    implausible: int = Field(description="implausible readings that day")
    recovered: int = Field(description="readings the cleaner fixed that day")
    bp_zero: int
    junk: int


class Example(BaseModel):
    visit_id: str
    field: str
    raw: str
    used: str
    note: str


class FixKind(BaseModel):
    kind: str
    count: int
    examples: list[Example]


class DataQuality(BaseModel):
    visits: int
    fields: list[FieldQuality]
    bp_zero: int
    bp_zero_share: float
    junk: int
    junk_share: float
    languages: dict[str, float]
    by_day: list[DayQuality]
    fixes: list[FixKind]
    source: str = (
        "Pack intake files (train and test), cleaned by the real nexus/vitals.py; "
        "language and junk flags from our pipeline (reports/ops_visits.csv)."
    )


def _raw(cfg: Settings) -> pd.DataFrame:
    frames = [
        read_intake_csv(cfg.data_path(k))
        for k in ("intake_train", "intake_test")
        if cfg.data_path(k).is_file()
    ]
    df = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=RAW_COLUMNS)
    return df.drop_duplicates("visit_id")


def _fmt(v: Any) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return "blank"
    f = float(v)
    return f"{f:g}"


def _examples(cfg: Settings, raw: pd.DataFrame, ids: list[str], fields: list[str], n: int) -> list[Example]:
    """Re-run the cleaner on the first ``n`` visits and report raw → used for ``fields``."""
    rows = raw[raw["visit_id"].isin(ids)].sort_values("visit_id").head(n)
    out: list[Example] = []
    for rec in records_from_frame(rows):
        cv = clean_vitals(rec, cfg)
        for f in fields:
            r = cv.readings[f]  # type: ignore[index]
            out.append(
                Example(
                    visit_id=rec.visit_id,
                    field=f,
                    raw=_fmt(r.raw),
                    used=_fmt(r.value) if r.value is not None else "not used",
                    note=r.note or r.state,
                )
            )
    return out


def _text(v: Any) -> str:
    return (
        "blank"
        if v is None or (isinstance(v, float) and pd.isna(v)) or str(v).strip() == ""
        else str(v)[:120]
    )


def compute(cfg: Settings) -> DataQuality:
    dq = feature_cfg(cfg, "dataquality")
    per = int(dq.get("examples_per_kind", 5))
    v = load_visits(cfg)
    raw = _raw(cfg)
    m = v.merge(raw[RAW_COLUMNS], on="visit_id", how="left")
    n = len(m)
    fields = []
    for f in VITALS:
        st = m[f"{f}_state"].astype(str)
        fields.append(FieldQuality(field=f, missing=round(float((st == "missing").mean()), 4),
                                   implausible=round(float((st == "implausible").mean()), 4),
                                   recovered=round(float((st == "recovered").mean()), 4), n=n))  # fmt: skip
    sys0 = pd.to_numeric(m["bp_systolic"], errors="coerce").eq(0) | pd.to_numeric(
        m["bp_diastolic"], errors="coerce"
    ).eq(0)
    junk = m["is_junk"].astype(str).str.lower().eq("true")
    states = m[[f"{f}_state" for f in VITALS]].astype(str)
    m["_missing"] = states.eq("missing").any(axis=1)
    m["_impl"] = states.eq("implausible").sum(axis=1)
    m["_rec"] = states.eq("recovered").sum(axis=1)
    m["_bp0"], m["_junk"] = sys0, junk
    by_day = [
        DayQuality(
            date=str(d),
            visits=len(g),
            any_missing=round(float(g["_missing"].mean()), 4),
            implausible=int(g["_impl"].sum()),
            recovered=int(g["_rec"].sum()),
            bp_zero=int(g["_bp0"].sum()),
            junk=int(g["_junk"].sum()),
        )
        for d, g in m.groupby("opd_date")
    ]
    temp = pd.to_numeric(m["temp_c"], errors="coerce")
    f_above = float(dq.get("temp_fahrenheit_above", 50))
    kinds: list[tuple[str, pd.Series, list[str]]] = [
        ("temp_fahrenheit", m["temp_c_state"].eq("recovered") & (temp > f_above), ["temp_c"]),
        ("temp_decimal_slip", m["temp_c_state"].eq("recovered") & ~(temp > f_above), ["temp_c"]),
        ("bp_swapped", m["bp_systolic_state"].eq("recovered"), ["bp_systolic", "bp_diastolic"]),
        ("bp_zero", sys0, ["bp_systolic", "bp_diastolic"]),
        ("pulse_implausible", m["pulse_bpm_state"].eq("implausible"), ["pulse_bpm"]),
        ("spo2_implausible", m["spo2_pct_state"].eq("implausible"), ["spo2_pct"]),
    ]
    fixes = []
    for kind, mask, flds in kinds:
        ids = m.loc[mask, "visit_id"].astype(str).tolist()
        if ids:
            fixes.append(FixKind(kind=kind, count=len(ids), examples=_examples(cfg, raw, ids, flds, per)))
    junk_rows = m.loc[junk].sort_values("visit_id").head(per)
    fixes.append(FixKind(kind="junk_complaint", count=int(junk.sum()), examples=[
        Example(visit_id=str(r.visit_id), field="chief_complaint", raw=_text(r.chief_complaint), used="no complaint words used",
                note="junk complaint: the triage relies on vitals and the nurse") for r in junk_rows.itertuples()
    ]))  # fmt: skip
    langs = v["language"].astype(str).value_counts(normalize=True)
    return DataQuality(
        visits=n, fields=fields, bp_zero=int(sys0.sum()), bp_zero_share=round(float(sys0.mean()), 4), junk=int(junk.sum()),
        junk_share=round(float(junk.mean()), 4), languages={str(k): round(float(s), 4) for k, s in langs.items()},
        by_day=by_day, fixes=fixes,
    )  # fmt: skip


_cache: dict[tuple[str, str], DataQuality] = {}


def data_quality(cfg: Settings) -> DataQuality:
    key = (pipeline_hash(cfg), str(cfg.resolved_data_dir))
    if key not in _cache:
        _cache[key] = compute(cfg)
    return _cache[key]


__all__ = ["DataQuality", "compute", "data_quality"]
