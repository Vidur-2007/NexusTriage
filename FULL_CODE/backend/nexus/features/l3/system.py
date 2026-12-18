"""System status, online backup and system events (L3 spec F39; catalogue 395, 396, 398).

- ``Latency``: a bounded window of request durations (filled by ``TimingMiddleware``) → p50 / p95.
- ``integrity``: ``PRAGMA integrity_check`` (or ``quick_check``) on the live database.
- ``backup``: SQLite's online backup API (``sqlite3.Connection.backup``) into ``backups/nexus-<ts>.db``;
  safe while the server writes (WAL); keeps the newest ``keep_backups`` files.
- System events (start, stop, integrity, backup, backup_failed) are ``feature_records(kind="system_event")``;
  ``downtime`` pairs each start with the stop before it (or marks an unclean restart).
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import statistics
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from nexus.db import Database
from nexus.db.records import FeatureRecord, add_record, list_records

KIND = "system_event"
BACKEND_DIR = Path(__file__).resolve().parents[3]


class Latency:
    """The last ``size`` request durations in milliseconds."""

    def __init__(self, size: int = 2000) -> None:
        self.samples: deque[float] = deque(maxlen=size)
        self.total = 0

    def add(self, ms: float) -> None:
        self.samples.append(ms)
        self.total += 1

    def quantiles(self) -> tuple[float | None, float | None]:
        s = sorted(self.samples)
        if not s:
            return None, None
        p95 = s[min(len(s) - 1, round(0.95 * (len(s) - 1)))]
        return round(statistics.median(s), 2), round(p95, 2)


class TimingMiddleware:
    """Pure ASGI middleware: times every HTTP request into ``app.state.latency`` (WebSockets skipped)."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()

        async def done(message: Message) -> None:
            await send(message)

        try:
            await self.app(scope, receive, done)
        finally:
            owner = scope.get("app")
            lat = getattr(getattr(owner, "state", None), "latency", None)
            if isinstance(lat, Latency):
                lat.add((time.perf_counter() - start) * 1000)


class IntegrityResult(BaseModel):
    ok: bool
    mode: str
    detail: str
    at: datetime


class BackupInfo(BaseModel):
    path: str
    file: str
    size_bytes: int
    at: datetime
    seconds: float


class SystemEvent(BaseModel):
    id: int
    at: datetime
    event: str
    detail: str


class Downtime(BaseModel):
    down_at: datetime
    up_at: datetime
    minutes: float
    clean: bool


def record_event(db: Database, event: str, detail: str = "") -> FeatureRecord:
    return add_record(db, KIND, {"event": event, "detail": detail}, status=event)


def events(db: Database) -> list[SystemEvent]:
    return [
        SystemEvent(
            id=r.id,
            at=r.created_at,
            event=str(r.payload.get("event", r.status)),
            detail=str(r.payload.get("detail", "")),
        )
        for r in list_records(db, KIND)
    ]


def integrity(db: Database, mode: str = "full") -> IntegrityResult:
    pragma = "quick_check" if mode == "quick" else "integrity_check"
    with db.engine.connect() as conn:
        rows = [str(r[0]) for r in conn.exec_driver_sql(f"PRAGMA {pragma}").fetchall()]
    ok = rows == ["ok"]
    return IntegrityResult(ok=ok, mode=pragma, detail="ok" if ok else "; ".join(rows[:5]), at=datetime.now())


def backup(db: Database, folder: Path, keep: int) -> BackupInfo:
    """Online backup of the live database into ``folder``; prunes to the newest ``keep`` backups."""
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    dest = folder / f"nexus-{now.strftime('%Y%m%d-%H%M%S-%f')}.db"
    t0 = time.perf_counter()
    src = sqlite3.connect(str(db.path))
    try:
        out = sqlite3.connect(str(dest))
        try:
            src.backup(out)
        finally:
            out.close()
    finally:
        src.close()
    for old in sorted(folder.glob("nexus-*.db"))[: -max(1, keep)]:
        old.unlink(missing_ok=True)
    return BackupInfo(
        path=str(dest),
        file=dest.name,
        size_bytes=dest.stat().st_size,
        at=now,
        seconds=round(time.perf_counter() - t0, 3),
    )


def last_backup(folder: Path) -> BackupInfo | None:
    files = sorted(folder.glob("nexus-*.db")) if folder.is_dir() else []
    if not files:
        return None
    f = files[-1]
    st = f.stat()
    return BackupInfo(
        path=str(f), file=f.name, size_bytes=st.st_size, at=datetime.fromtimestamp(st.st_mtime), seconds=0.0
    )


def downtime(evs: list[SystemEvent]) -> list[Downtime]:
    """Each restart: from the stop before it (clean) or the last event seen before it (unclean) to the start."""
    out: list[Downtime] = []
    last: SystemEvent | None = None
    life: SystemEvent | None = None  # last start or stop
    for e in evs:
        if e.event == "start" and life is not None:
            clean = life.event == "stop"
            down = life.at if clean else (last.at if last else life.at)
            out.append(
                Downtime(
                    down_at=down,
                    up_at=e.at,
                    minutes=round((e.at - down).total_seconds() / 60, 1),
                    clean=clean,
                )
            )
        if e.event in ("start", "stop"):
            life = e
        last = e
    return list(reversed(out))


def file_size(p: Path) -> int:
    return p.stat().st_size if p.is_file() else 0


def disk_free(p: Path) -> int:
    return shutil.disk_usage(p if p.exists() else p.parent).free


def resolve(folder: str | os.PathLike[str]) -> Path:
    path = Path(folder)
    return path if path.is_absolute() else BACKEND_DIR / path


def versions() -> dict[str, Any]:
    from importlib import metadata

    out: dict[str, Any] = {}
    for pkg in ("fastapi", "pydantic", "sqlalchemy", "pandas", "numpy", "scikit-learn", "lightgbm"):
        try:
            out[pkg] = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            continue
    return out


__all__ = ["BackupInfo", "Downtime", "IntegrityResult", "Latency", "SystemEvent", "TimingMiddleware", "backup", "downtime",
           "events", "integrity", "last_backup", "record_event", "resolve", "versions"]  # fmt: skip
