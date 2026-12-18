"""Reads one L2 feature's ``config/features/<name>.yaml`` (overall spec Section 4.1)."""

from __future__ import annotations

from typing import Any

from nexus.config import Settings


def feature_config(cfg: Settings, name: str, defaults: dict[str, Any]) -> dict[str, Any]:
    """``defaults`` overlaid with ``cfg.features[name]`` (scaffold) or ``extra["features/<name>.yaml"]``."""
    features: dict[str, Any] = getattr(cfg, "features", None) or {}
    raw = features.get(name) or cfg.extra.get(f"features/{name}.yaml") or {}
    return {**defaults, **raw}
