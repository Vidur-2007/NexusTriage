"""Per-config cache for compiled text resources (Part C spec: "precompile at import; cache per config hash").

``compiled(cfg, name, build)`` returns ``build(cfg)`` once per (name, ``cfg.config_hash``), so a config
reload (``POST /api/config/reload``) recompiles matchers and nothing else does.
"""

from __future__ import annotations

from collections.abc import Callable
from threading import Lock
from typing import Any, cast

from nexus.config import Settings

_CACHE: dict[tuple[str, str], Any] = {}
_LOCK = Lock()
_MAX_HASHES = 4  # keep a few configs (tests switch between them)


def compiled[T](cfg: Settings, name: str, build: Callable[[Settings], T]) -> T:
    """The cached result of ``build(cfg)`` for this config hash."""
    key = (name, cfg.config_hash)
    hit = _CACHE.get(key)
    if hit is not None:
        return cast(T, hit)
    value = build(cfg)
    with _LOCK:
        hashes = {h for _, h in _CACHE}
        if len(hashes) >= _MAX_HASHES and cfg.config_hash not in hashes:
            _CACHE.clear()
        _CACHE[key] = value
    return value
