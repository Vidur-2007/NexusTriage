"""Part C YAML files load without duplicate keys or bare YAML booleans in phrase lists (owner C)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

CONFIG = Path(__file__).resolve().parents[2] / "config"
FILES = sorted([*CONFIG.glob("text/*.yaml"), *CONFIG.glob("lexicon/RF_*.yaml")])


class _StrictLoader(yaml.SafeLoader):
    pass


def _mapping(loader: _StrictLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    keys = [loader.construct_object(k, deep=deep) for k, _ in node.value]
    dupes = sorted({str(k) for k in keys if keys.count(k) > 1})
    if dupes:
        raise ValueError(f"duplicate keys {dupes} at line {node.start_mark.line + 1}")
    return loader.construct_mapping(node, deep)


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def _bools_in_lists(value: Any) -> bool:
    if isinstance(value, dict):
        return any(_bools_in_lists(v) for v in value.values())
    if isinstance(value, list):
        return any(isinstance(v, bool) or _bools_in_lists(v) for v in value)
    return False


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.name)
def test_yaml_file(path: Path) -> None:
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=_StrictLoader)
    assert not _bools_in_lists(data), f"{path.name}: quote 'no'/'on'/'yes' inside phrase lists"
