"""``POST /api/triage/batch`` (CSV upload -> triaged CSV + summary) and its download route.

Surprise-proof by design: any CSV with the pack's columns works. Column names are matched
case-insensitively, extra columns are ignored, missing optional columns are treated as blank. Rows that
fail validation (bad age, unknown sex, duplicate visit_id...) are left out of the output and listed in
the summary; the rest go through ``pipeline.triage_frame`` (one model call for all rows). The output is the
submission format, written to ``results/batch/<batch_id>.csv``. Uploads over ``policy.batch_max_mb`` get
413. Each batch is one audit entry.
"""

from __future__ import annotations

import io
import re
import secrets
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError

from nexus.api import deps
from nexus.audit import append_entry
from nexus.config import Settings, get_settings
from nexus.contracts import IntakeRecord, TriageResult
from nexus.db import Database
from nexus.db.queue import Actor
from nexus.output import write_submission
from nexus.pipeline import records_from_frame, triage_frame

router = APIRouter(tags=["triage"])

BATCH_ID = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{6}$")
MAX_REJECTED_LISTED = 50
COLUMNS = list(IntakeRecord.model_fields)
REQUIRED = [name for name, field in IntakeRecord.model_fields.items() if field.is_required()]


class RejectedRow(BaseModel):
    row: int  # 1-based data row (header excluded)
    visit_id: str
    error: str


class BatchSummary(BaseModel):
    n_uploaded: int
    n_rejected: int
    levels: dict[str, int]
    abstain_rate: float
    n_emergency: int  # levels 1 and 2
    departments: dict[str, int]
    red_flags: dict[str, int]
    elapsed_ms: float
    rejected: list[RejectedRow]  # first 50


class BatchResponse(BaseModel):
    batch_id: str
    rows: int  # triaged rows in the output file
    download_url: str
    summary: BatchSummary


def batch_dir(cfg: Settings) -> Path:
    return cfg.resolved_results_dir / "batch"


def _read_csv(data: bytes) -> pd.DataFrame:
    try:
        df = pd.read_csv(io.BytesIO(data), keep_default_na=False, na_values=[""], encoding="utf-8-sig")
    except (UnicodeDecodeError, pd.errors.ParserError, pd.errors.EmptyDataError) as exc:
        raise HTTPException(status_code=422, detail=f"not a readable UTF-8 CSV: {exc}") from exc
    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        raise HTTPException(status_code=422, detail=f"missing required columns: {', '.join(missing)}")
    for col in COLUMNS:
        if col not in df.columns:
            df[col] = None
    return df[COLUMNS]


def _row_error(df: pd.DataFrame, i: int) -> str | None:
    try:
        records_from_frame(df.iloc[[i]])
    except ValidationError as exc:
        return "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
    except (ValueError, TypeError) as exc:
        return str(exc)
    return None


def _split_valid(df: pd.DataFrame) -> tuple[pd.DataFrame, list[RejectedRow]]:
    """Valid rows, and the rejected ones with reasons (later duplicates of a visit_id are rejected)."""
    try:
        records_from_frame(df)
        all_valid = True
    except (ValidationError, ValueError, TypeError):
        all_valid = False
    keep: list[int] = []
    rejected: list[RejectedRow] = []
    seen: set[str] = set()
    for i, raw in enumerate(df["visit_id"]):
        vid = "" if pd.isna(raw) else str(raw)
        error = None if all_valid else _row_error(df, i)
        if error is not None:
            rejected.append(RejectedRow(row=i + 1, visit_id=vid, error=error))
            continue
        if vid in seen:
            rejected.append(RejectedRow(row=i + 1, visit_id=vid, error="duplicate visit_id"))
            continue
        seen.add(vid)
        keep.append(i)
    return df.iloc[keep].reset_index(drop=True), rejected


def _summary(
    results: list[TriageResult], n_uploaded: int, rejected: list[RejectedRow], ms: float
) -> BatchSummary:
    levels = Counter(str(r.level) for r in results)
    return BatchSummary(
        n_uploaded=n_uploaded,
        n_rejected=len(rejected),
        levels=dict(sorted(levels.items())),
        abstain_rate=round(levels["ABSTAIN"] / max(len(results), 1), 6),
        n_emergency=levels["1"] + levels["2"],
        departments=dict(Counter(r.department for r in results if r.department).most_common()),
        red_flags=dict(Counter(f for r in results for f in r.red_flags).most_common()),
        elapsed_ms=round(ms, 1),
        rejected=rejected[:MAX_REJECTED_LISTED],
    )


def _process(data: bytes, cfg: Settings, db: Database, actor: Actor, filename: str) -> BatchResponse:
    start = time.perf_counter()
    df = _read_csv(data)
    valid, rejected = _split_valid(df)
    if valid.empty:
        raise HTTPException(
            status_code=422,
            detail={
                "msg": "no valid rows",
                "rejected": [r.model_dump() for r in rejected[:MAX_REJECTED_LISTED]],
            },
        )
    results = triage_frame(valid)
    batch_id = f"{datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(3)}"
    write_submission(results, batch_dir(cfg) / f"{batch_id}.csv")
    summary = _summary(results, len(df), rejected, (time.perf_counter() - start) * 1000)
    with db.write_lock, db.sessions() as s, s.begin():
        append_entry(
            s, action="batch", actor_role=actor.role, config_hash=actor.config_hash,
            manifest_version=actor.manifest_version,
            reason=f"{batch_id}: {filename[:100]}, {len(results)} triaged, {len(rejected)} rejected",
        )  # fmt: skip
    return BatchResponse(
        batch_id=batch_id,
        rows=len(results),
        download_url=f"/api/triage/batch/{batch_id}.csv",
        summary=summary,
    )


@router.post(
    "/triage/batch",
    response_model=BatchResponse,
    summary="Triage a whole CSV (pack columns) and get the predictions file",
    description="multipart/form-data with field `file`. Output columns are the submission format. "
    "Rows that fail validation are skipped and listed in `summary.rejected`.",
    responses={
        413: {"description": "file too large"},
        422: {"description": "unreadable CSV or no valid rows"},
    },
)
async def batch(file: UploadFile, request: Request) -> BatchResponse:
    cfg = get_settings()
    limit = int(cfg.policy.batch_max_mb * 1024 * 1024)
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"file is larger than {cfg.policy.batch_max_mb:g} MB")
    return await run_in_threadpool(
        _process,
        data,
        cfg,
        deps.database(request),
        deps.actor(request, "system"),
        file.filename or "upload.csv",
    )


@router.get(
    "/triage/batch/{batch_id}.csv",
    response_class=FileResponse,
    summary="Download a batch's predictions CSV",
    responses={404: {"description": "unknown batch"}},
)
def download(batch_id: str) -> FileResponse:
    path = batch_dir(get_settings()) / f"{batch_id}.csv"
    if not BATCH_ID.match(batch_id) or not path.is_file():
        raise HTTPException(status_code=404, detail="unknown batch")
    return FileResponse(path, media_type="text/csv", filename=f"nexus_batch_{batch_id}.csv")
