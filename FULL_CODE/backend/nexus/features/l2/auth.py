"""Sign-in with roles and session timeout (F18).

Off by default (``config/features/auth.yaml`` ``sign_in: false``; ``AUTH_ENABLED`` in the environment or
``backend/.env`` overrides it; ``enabled`` there only marks the pack as installed). PINs per role come from ``NURSE_PIN``/``DOCTOR_PIN``/``ADMIN_PIN`` (environment, then
``backend/.env``), are compared with ``hmac.compare_digest`` and never logged or stored.

Sessions are in memory (a server restart signs everyone out). A session ends after ``idle_timeout_min``
with no action: non-GET calls and the web's activity ping refresh it, plain reads do not (pages poll all the
time). Wrong PINs are counted per role: ``lockout.failures`` within ``window_min`` lock that role for
``lock_min``. Login, logout, timeout and lockout are written to the audit log (never the PIN).
"""

from __future__ import annotations

import hmac
import logging
import os
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal

from dotenv import dotenv_values
from pydantic import BaseModel, Field

from nexus.config import Settings
from nexus.features.l2._config import feature_config

log = logging.getLogger(__name__)
Role = Literal["nurse", "doctor", "admin"]
ROLES: tuple[Role, ...] = ("nurse", "doctor", "admin")
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Lockout(BaseModel):
    failures: int = 5
    window_min: float = 5
    lock_min: float = 5


class AuthConfig(BaseModel):
    enabled: bool = True  # pack installed (scaffold convention); sign-in itself is ``sign_in``
    sign_in: bool = False
    idle_timeout_min: float = 15
    warn_before_min: float = 2
    lockout: Lockout = Field(default_factory=Lockout)
    public_posts: list[str] = Field(default_factory=lambda: ["/api/auth/login", "/api/kiosk/drafts"])
    admin_blocked: list[str] = Field(default_factory=list)


def _env(name: str) -> str | None:
    value = os.environ.get(name)
    if value is None and ENV_FILE.exists():
        value = dotenv_values(ENV_FILE).get(name)
    return value


def auth_config(cfg: Settings) -> AuthConfig:
    """``auth.yaml`` with ``AUTH_ENABLED`` (environment or backend/.env) taking precedence."""
    ac = AuthConfig.model_validate(feature_config(cfg, "auth", {}))
    flag = _env("AUTH_ENABLED")
    if flag is not None and flag.strip():
        ac.sign_in = flag.strip().lower() in ("1", "true", "yes", "on")
    return ac


def role_pin(role: Role) -> str | None:
    """The configured PIN for a role (None or empty: the role cannot sign in)."""
    pin = _env(f"{role.upper()}_PIN")
    return pin or None


class AuthError(Exception):
    """A refused sign-in; ``status`` is the HTTP status (401 wrong PIN, 409 sign-in off, 429 locked)."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(detail)
        self.status = status
        self.detail = detail


@dataclass
class Session:
    token: str
    name: str
    role: Role
    signed_in_at: datetime
    last_active: datetime
    idle: timedelta

    @property
    def expires_at(self) -> datetime:
        return self.last_active + self.idle


@dataclass
class _RoleState:
    failures: list[datetime] = field(default_factory=list)
    locked_until: datetime | None = None


AuditFn = Callable[[str, str, str], None]  # (action, actor_role, reason)


class SessionStore:
    """In-memory sessions and per-role lockout. ``audit(action, role, reason)`` records each event."""

    def __init__(
        self, config: AuthConfig, audit: AuditFn, pins: Callable[[Role], str | None] = role_pin
    ) -> None:
        self.config = config
        self._audit = audit
        self._pins = pins
        self._sessions: dict[str, Session] = {}
        self._roles: dict[Role, _RoleState] = {r: _RoleState() for r in ROLES}
        self._lock = threading.Lock()

    @property
    def enabled(self) -> bool:
        """Sign-in on: the pack is installed and ``sign_in`` (or ``AUTH_ENABLED``) is true."""
        return self.config.enabled and self.config.sign_in

    def login(self, name: str, role: Role, pin: str, now: datetime) -> Session:
        """A new session, or ``AuthError`` (409 off, 429 locked, 401 wrong PIN or no PIN set)."""
        if not self.enabled:
            raise AuthError(409, "sign-in is off (auth.yaml sign_in: false; AUTH_ENABLED not set)")
        name = name.strip()
        lock = self.config.lockout
        with self._lock:
            state = self._roles[role]
            if state.locked_until and now < state.locked_until:
                left = (state.locked_until - now).total_seconds() / 60
                raise AuthError(429, f"{role} sign-in is locked for {left:.0f} more min after wrong PINs")
            expected = self._pins(role)
            ok = expected is not None and hmac.compare_digest(pin.encode(), expected.encode())
            if not ok:
                window = now - timedelta(minutes=lock.window_min)
                state.failures = [t for t in state.failures if t > window] + [now]
                if len(state.failures) >= lock.failures:
                    state.locked_until = now + timedelta(minutes=lock.lock_min)
                    state.failures = []
                    self._audit(
                        "auth_lockout",
                        role,
                        f"{lock.failures} wrong PINs: {role} locked for {lock.lock_min:g} min",
                    )
                    raise AuthError(
                        429, f"too many wrong PINs: {role} sign-in locked for {lock.lock_min:g} min"
                    )
                raise AuthError(401, "wrong name, role or PIN" if expected else f"no PIN is set for {role}")
            state.failures = []
            session = Session(
                token=secrets.token_urlsafe(32), name=name, role=role, signed_in_at=now, last_active=now,
                idle=timedelta(minutes=self.config.idle_timeout_min),
            )  # fmt: skip
            self._sessions[session.token] = session
        self._audit("auth_login", role, f"{name} signed in")
        return session

    def get(self, token: str, now: datetime, *, touch: bool = False) -> Session | None:
        """The live session for a token (refreshed when ``touch``); expired sessions are ended first."""
        self.sweep(now)
        with self._lock:
            session = self._sessions.get(token)
            if session is not None and touch:
                session.last_active = now
            return session

    def logout(self, token: str) -> Session | None:
        with self._lock:
            session = self._sessions.pop(token, None)
        if session is not None:
            self._audit("auth_logout", session.role, f"{session.name} signed out")
        return session

    def lockouts(self, now: datetime) -> list[tuple[Role, datetime]]:
        """Roles locked right now and until when (F43: the admin banner)."""
        with self._lock:
            return [
                (r, st.locked_until)
                for r, st in self._roles.items()
                if st.locked_until and now < st.locked_until
            ]

    def has_expired(self, now: datetime) -> bool:
        """Whether any session is past its idle limit (cheap; ``sweep`` ends them)."""
        with self._lock:
            return any(now >= s.expires_at for s in self._sessions.values())

    def sweep(self, now: datetime) -> list[Session]:
        """End idle sessions (audited as ``auth_timeout``) and return them."""
        with self._lock:
            ended = [s for s in self._sessions.values() if now >= s.expires_at]
            for s in ended:
                del self._sessions[s.token]
        for s in ended:
            self._audit(
                "auth_timeout", s.role, f"{s.name} signed out after {self.config.idle_timeout_min:g} min idle"
            )
        return ended


__all__ = [
    "ROLES",
    "AuthConfig",
    "AuthError",
    "Role",
    "Session",
    "SessionStore",
    "auth_config",
    "role_pin",
]
