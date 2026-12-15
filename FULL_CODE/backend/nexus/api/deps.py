"""Per-request helpers shared by the routers: the app's database, the audit actor, the queue hub."""

from __future__ import annotations

import asyncio
from typing import Any

from fastapi import Request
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


def database(conn: HTTPConnection) -> Database:
    db: Database = conn.app.state.db
    return db


def hub(conn: HTTPConnection) -> QueueHub:
    h: QueueHub = conn.app.state.hub
    return h


def manifest_version(request: Request) -> str:
    return str(getattr(request.app.state, "manifest_version", "unknown"))


def actor(request: Request, role: str) -> Actor:
    return Actor(
        role=role, config_hash=get_settings().config_hash, manifest_version=manifest_version(request)
    )
