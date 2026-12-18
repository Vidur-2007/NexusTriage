"""Sign-in with roles and session timeout (F18). Owner: L2 (docs/specs/features/00-OVERALL-SPEC.md Section 5).

Off by default (``config/features/auth.yaml`` ``sign_in: false``, ``AUTH_ENABLED``); with it off everything works as before
(the role in the request body is trusted, as ``ActionRequest`` says). With it on:
- ``POST /api/auth/login {name, role, pin}`` -> ``{token, name, role, expires_at}``; ``POST /api/auth/logout``;
  ``POST /api/auth/ping`` (the web's activity ping keeps a session alive); ``GET /api/auth/me``.
- ``AuthMiddleware`` (registered with ``events.add_middleware``): every non-GET ``/api/*`` call except
  ``public_posts`` (login, patient kiosk drafts) needs ``Authorization: Bearer <token>`` (401 otherwise);
  admin gets 403 on ``admin_blocked`` paths (acting on patients). ``deps.actor`` takes the role from the
  session and refuses (403) a body role that disagrees.
Sessions are in memory: a server restart signs everyone out.
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from nexus.api import deps, events
from nexus.audit import append_entry
from nexus.config import get_settings
from nexus.features.l2.auth import AuthError, Role, Session, SessionStore, auth_config

log = logging.getLogger(__name__)
router = APIRouter(tags=["auth"])
SESSION_KEY = "auth_session"
_READS = ("GET", "HEAD", "OPTIONS")


def store_for(app: FastAPI) -> SessionStore:
    """The app's session store, created on first use from ``auth.yaml`` and ``AUTH_ENABLED``."""
    existing: SessionStore | None = getattr(app.state, "auth_store", None)
    if existing is not None:
        return existing

    def audit(action: str, role: str, reason: str) -> None:
        actor = deps.actor_for_app(app, role)
        db = app.state.db
        with db.write_lock, db.sessions() as s, s.begin():
            append_entry(
                s, action=action, actor_role=role, reason=reason,
                config_hash=actor.config_hash, manifest_version=actor.manifest_version,
            )  # fmt: skip

    store = SessionStore(auth_config(get_settings()), audit)
    app.state.auth_store = store
    log.info("sign-in %s", "on" if store.enabled else "off (role toggle; body role trusted)")
    return store


@events.on_startup
def _create_store(app: FastAPI) -> None:
    store_for(app)


def _bearer(scope: Scope) -> str:
    for key, value in scope.get("headers", []):
        if key == b"authorization":
            text = bytes(value).decode("latin-1")
            if text[:7].lower() == "bearer ":
                return text[7:].strip()
    return ""


class AuthMiddleware:
    """Pure ASGI: attaches the session to ``request.state`` and guards non-GET ``/api/*`` calls."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not str(scope["path"]).startswith("/api/"):
            await self.app(scope, receive, send)
            return
        store = store_for(scope["app"])
        if not store.enabled:
            await self.app(scope, receive, send)
            return
        path, method, token, now = str(scope["path"]), str(scope["method"]), _bearer(scope), datetime.now()
        acting = method not in _READS
        if store.has_expired(now):  # audits each idle session's timeout once, on the next request
            await run_in_threadpool(store.sweep, now)
        session = await run_in_threadpool(store.get, token, now, touch=acting) if token else None
        if session is not None:
            scope.setdefault("state", {})[SESSION_KEY] = session
        if acting and not _public(path, store.config.public_posts):
            refusal = _refuse(session, path, store)
            if refusal is not None:
                await refusal(scope, receive, send)
                return
        await self.app(scope, receive, send)


def _public(path: str, public: list[str]) -> bool:
    """Exact paths, or prefixes written with a trailing ``*`` (``/api/status/*``)."""
    return any(path.startswith(p[:-1]) if p.endswith("*") else path == p for p in public)


def _refuse(session: Session | None, path: str, store: SessionStore) -> JSONResponse | None:
    if session is None:
        return JSONResponse(
            {"detail": "sign in first (or the session ended)"}, status_code=401,
            headers={"WWW-Authenticate": "Bearer"},
        )  # fmt: skip
    if session.role == "admin" and any(path.startswith(p) for p in store.config.admin_blocked):
        return JSONResponse({"detail": "admin can read but cannot act on patients"}, status_code=403)
    return None


events.add_middleware(AuthMiddleware)


class LoginRequest(BaseModel):
    name: str = Field(min_length=1, max_length=60, description="staff name shown in the header and audit log")
    role: Role
    pin: str = Field(min_length=1, max_length=32, description="never logged or stored")


class LoginResponse(BaseModel):
    token: str
    name: str
    role: Role
    expires_at: datetime


class MeResponse(BaseModel):
    enabled: bool = Field(description="sign-in on (otherwise the role toggle is used)")
    signed_in: bool
    name: str = ""
    role: Role | None = None
    expires_at: datetime | None = Field(default=None, description="ends unless there is activity before then")
    idle_timeout_min: float
    warn_before_min: float


class LogoutResponse(BaseModel):
    signed_out: bool


def _me(store: SessionStore, session: Session | None) -> MeResponse:
    c = store.config
    base: dict[str, Any] = {
        "enabled": store.enabled,
        "idle_timeout_min": c.idle_timeout_min,
        "warn_before_min": c.warn_before_min,
    }
    if session is None:
        return MeResponse(signed_in=False, **base)
    return MeResponse(
        signed_in=True, name=session.name, role=session.role, expires_at=session.expires_at, **base
    )


def _session(request: Request) -> Session | None:
    found: Session | None = getattr(request.state, SESSION_KEY, None)
    return found


@router.post(
    "/auth/login",
    response_model=LoginResponse,
    summary="Sign in with name, role and PIN (F18)",
    description="PINs come from backend/.env and are compared in constant time; never logged. Five wrong PINs "
    "for a role within 5 min lock that role for 5 min. Audited (auth_login, auth_lockout).",
    responses={
        401: {"description": "wrong PIN"},
        409: {"description": "sign-in is off"},
        429: {"description": "locked"},
    },
)
async def login(req: LoginRequest, request: Request) -> LoginResponse:
    store = store_for(request.app)
    try:
        session = await run_in_threadpool(store.login, req.name, req.role, req.pin, datetime.now())
    except AuthError as exc:
        raise HTTPException(status_code=exc.status, detail=exc.detail) from exc
    return LoginResponse(
        token=session.token, name=session.name, role=session.role, expires_at=session.expires_at
    )


@router.post("/auth/logout", response_model=LogoutResponse, summary="Sign out (F18, audited)")
async def logout(request: Request) -> LogoutResponse:
    session = _session(request)
    if session is None:
        return LogoutResponse(signed_out=False)
    await run_in_threadpool(store_for(request.app).logout, session.token)
    return LogoutResponse(signed_out=True)


@router.post("/auth/ping", response_model=MeResponse, summary="Activity ping: keeps the session alive (F18)")
async def ping(request: Request) -> MeResponse:
    return _me(store_for(request.app), _session(request))  # the middleware already refreshed it


@router.get(
    "/auth/me", response_model=MeResponse, summary="Whether sign-in is on, and who is signed in (F18)"
)
async def me(request: Request) -> MeResponse:
    return _me(store_for(request.app), _session(request))
