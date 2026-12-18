"""Per-request helpers shared by the routers: database, audit actor, queue hub and the queue clock."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timedelta
from typing import Any

from fastapi import FastAPI, HTTPException
from starlette.requests import HTTPConnection

from nexus.config import get_settings
from nexus.db import Database
from nexus.db.queue import Actor


class QueueHub:
    """Fan-out of queue events to every connected WebSocket (all on the server's event loop)."""

    def __init__(self) -> None:
        self._clients: set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        q: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._clients.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue[dict[str, Any]]) -> None:
        self._clients.discard(q)

    def publish(self, event: dict[str, Any]) -> None:
        for q in list(self._clients):
            q.put_nowait(event)


class QueueClock:
    """The time the queue measures waits against.

    Wall-clock time normally. While a replay runs it is the replayed day's time, advancing ``speed``
    times faster than the wall clock, so waits and overdue flags in a replay look like that day's.
    When the replay ends (done, stopped or failed) the clock freezes at that moment of the replayed
    day: measuring the replayed queue against today's wall clock would show waits of months, and a
    clock left running at ``speed`` would grow them by hours every wall minute.
    """

    def __init__(self) -> None:
        self._anchor: tuple[datetime, float, float] | None = None  # (sim start, wall start, speed)

    def now(self) -> datetime:
        if self._anchor is None:
            return datetime.now()
        start, wall, speed = self._anchor
        return start + timedelta(seconds=(time.monotonic() - wall) * speed)

    def follow(self, start: datetime, speed: float) -> None:
        self._anchor = (start, time.monotonic(), speed)

    def freeze(self, at: datetime | None = None) -> None:
        """Stop the clock at ``at`` (default: its current time)."""
        self._anchor = (at or self.now(), time.monotonic(), 0.0)

    def reset(self) -> None:
        self._anchor = None

    @property
    def replaying(self) -> bool:
        """True while the queue is on a replayed day's time (running or frozen), not the wall clock."""
        return self._anchor is not None


def database(conn: HTTPConnection) -> Database:
    db: Database = conn.app.state.db
    return db


def hub(conn: HTTPConnection) -> QueueHub:
    h: QueueHub = conn.app.state.hub
    return h


def clock(conn: HTTPConnection) -> QueueClock:
    c: QueueClock = conn.app.state.clock
    return c


def now(conn: HTTPConnection) -> datetime:
    """Current queue time (wall clock, or the replayed day's clock)."""
    return clock(conn).now()


def manifest_version(conn: HTTPConnection) -> str:
    return str(getattr(conn.app.state, "manifest_version", "unknown"))


def actor_for_app(app: FastAPI, role: str) -> Actor:
    """Who did it, under which config and models (for the audit log)."""
    manifest = str(getattr(app.state, "manifest_version", "unknown"))
    return Actor(role=role, config_hash=get_settings().config_hash, manifest_version=manifest)


HUMAN_ROLES = frozenset({"nurse", "doctor", "admin"})


def actor(conn: HTTPConnection, role: str | None, default: str = "nurse") -> Actor:
    """The audit actor. Sign-in off: the role as sent (``default`` when None). Sign-in on (L2 F18): a human
    role comes from the session, and a request role that disagrees is refused with 403; server roles
    (system, kiosk, replay) pass through."""
    session = getattr(conn.state, "auth_session", None)
    if session is None:
        return actor_for_app(conn.app, role or default)
    if role is not None and role not in HUMAN_ROLES:
        return actor_for_app(conn.app, role)
    if role is not None and role != session.role:
        raise HTTPException(status_code=403, detail=f"signed in as {session.role}; the request says {role}")
    return actor_for_app(conn.app, str(session.role))
