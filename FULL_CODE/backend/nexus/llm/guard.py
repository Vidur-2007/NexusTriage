"""JSON-schema check of LLM output (Part C spec "Optional LLM layer": JSON-schema-checked output).

``check(text, schema)`` parses the model's reply as JSON and validates it against a small subset of JSON
Schema (type, properties, required, additionalProperties, items, minItems, maxItems, maxLength, minLength,
enum), enough for the fixed schemas of this package; no extra dependency. It returns the parsed value or
raises ``GuardError``.
"""

from __future__ import annotations

import json
from typing import Any

_TYPES: dict[str, type | tuple[type, ...]] = {
    "object": dict,
    "array": list,
    "string": str,
    "boolean": bool,
    "integer": int,
    "number": (int, float),
}


class GuardError(ValueError):
    """The reply is not JSON or does not match the schema."""


def _validate(value: Any, schema: dict[str, Any], path: str) -> None:
    kind = schema.get("type")
    if kind is not None:
        expected = _TYPES[kind]
        if not isinstance(value, expected) or (kind in ("integer", "number") and isinstance(value, bool)):
            raise GuardError(f"{path}: expected {kind}")
    if "enum" in schema and value not in schema["enum"]:
        raise GuardError(f"{path}: not one of {schema['enum']}")
    if isinstance(value, str) and not schema.get("minLength", 0) <= len(value) <= schema.get(
        "maxLength", len(value)
    ):
        raise GuardError(f"{path}: length {len(value)} out of range")
    if isinstance(value, list):
        if len(value) > schema.get("maxItems", len(value)) or len(value) < schema.get("minItems", 0):
            raise GuardError(f"{path}: {len(value)} items out of range")
        for i, item in enumerate(value):
            _validate(item, schema.get("items", {}), f"{path}[{i}]")
    if isinstance(value, dict):
        props: dict[str, Any] = schema.get("properties", {})
        missing = [k for k in schema.get("required", []) if k not in value]
        if missing:
            raise GuardError(f"{path}: missing {missing}")
        extra = [k for k in value if k not in props]
        if extra and schema.get("additionalProperties", True) is False:
            raise GuardError(f"{path}: unexpected {extra}")
        for key, sub in props.items():
            if key in value:
                _validate(value[key], sub, f"{path}.{key}")


def check(text: str, schema: dict[str, Any]) -> Any:
    """Parse ``text`` as JSON (a fenced ```json block is accepted) and validate it against ``schema``."""
    body = text.strip()
    if body.startswith("```"):
        body = body.strip("`").removeprefix("json").strip()
    try:
        value = json.loads(body)
    except json.JSONDecodeError as exc:
        raise GuardError(f"not JSON: {exc.msg}") from exc
    _validate(value, schema, "$")
    return value


__all__ = ["GuardError", "check"]
