"""``config/features/<name>.yaml`` for L3 features: from ``cfg.features`` once the scaffold loads that
directory into the settings, read straight from the file until then."""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import Any

import yaml

from nexus.config import BACKEND_DIR, Settings

FEATURES_DIR = BACKEND_DIR / "config" / "features"


def feature_cfg(cfg: Settings, name: str) -> dict[str, Any]:
    """The feature's YAML as a dict (``enabled`` included)."""
    features = getattr(cfg, "features", None)
    if isinstance(features, dict) and isinstance(features.get(name), dict):
        loaded: dict[str, Any] = features[name]
        return loaded
    return _read(FEATURES_DIR / f"{name}.yaml")


@cache
def _read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return data
