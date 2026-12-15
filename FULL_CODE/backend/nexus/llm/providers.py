"""Groq, Gemini and Ollama behind one call (Part C spec "Optional LLM layer").

``complete_json(system, user, schema, cfg, check=...)`` tries ``llm.yaml: providers`` in order. Each call
has a ``timeout_s`` (1.5 s) limit and must return JSON that passes ``guard.check`` and the caller's own
``check``; the first valid answer wins and is cached. It returns ``None`` (the UI hides the feature)
when the layer is off, no provider is reachable or none answers validly. Keys come only from the
environment or ``backend/.env``, are sent only in request headers, and are never logged.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
from collections import OrderedDict
from collections.abc import Callable
from typing import Any

import httpx
from dotenv import dotenv_values

from nexus.config import BACKEND_DIR, Settings
from nexus.llm import guard

log = logging.getLogger(__name__)
ENV_FILE = BACKEND_DIR / ".env"
_cache: OrderedDict[str, tuple[Any, str]] = OrderedDict()
Check = Callable[[Any], None]


def _env(name: str) -> str | None:
    """Process environment first, then ``backend/.env`` (read, never copied into os.environ)."""
    value = os.environ.get(name)
    if value is None and ENV_FILE.is_file():
        value = dotenv_values(ENV_FILE).get(name)
    return value or None


def enabled(cfg: Settings) -> bool:
    """``LLM_ENABLED`` (environment or .env) if set, else ``policy.yaml: llm_enabled``. Off by default."""
    flag = _env("LLM_ENABLED")
    if flag is None:
        return bool(cfg.policy.llm_enabled)
    return flag.strip().lower() in {"1", "true", "yes", "on"}


def _messages(system: str, user: str) -> list[dict[str, str]]:
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


def _groq(spec: dict[str, Any], system: str, user: str, llm: dict[str, Any], client: httpx.Client) -> str:
    key = _env(str(spec.get("key_env", "GROQ_API_KEY")))
    if not key:
        raise LookupError("no key")
    body = {
        "model": spec["model"],
        "messages": _messages(system, user),
        "temperature": llm.get("temperature", 0),
        "max_tokens": llm.get("max_output_tokens", 700),
        "response_format": {"type": "json_object"},
    }
    resp = client.post(spec["url"], json=body, headers={"Authorization": f"Bearer {key}"})
    resp.raise_for_status()
    return str(resp.json()["choices"][0]["message"]["content"])


def _gemini(spec: dict[str, Any], system: str, user: str, llm: dict[str, Any], client: httpx.Client) -> str:
    key = _env(str(spec.get("key_env", "GEMINI_API_KEY")))
    if not key:
        raise LookupError("no key")
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": user}]}],
        "generationConfig": {
            "temperature": llm.get("temperature", 0),
            "maxOutputTokens": llm.get("max_output_tokens", 700),
            "responseMimeType": "application/json",
        },
    }
    url = str(spec["url"]).format(model=spec["model"])
    resp = client.post(url, json=body, headers={"x-goog-api-key": key})
    resp.raise_for_status()
    return str(resp.json()["candidates"][0]["content"]["parts"][0]["text"])


def _ollama(spec: dict[str, Any], system: str, user: str, llm: dict[str, Any], client: httpx.Client) -> str:
    host = _env(str(spec.get("host_env", "OLLAMA_HOST"))) or str(spec.get("host", "http://127.0.0.1:11434"))
    body = {
        "model": spec["model"],
        "messages": _messages(system, user),
        "stream": False,
        "format": "json",
        "options": {
            "temperature": llm.get("temperature", 0),
            "num_predict": llm.get("max_output_tokens", 700),
        },
    }
    resp = client.post(f"{host.rstrip('/')}/api/chat", json=body)
    resp.raise_for_status()
    return str(resp.json()["message"]["content"])


_PROVIDERS = {"groq": _groq, "gemini": _gemini, "ollama": _ollama}


def _key(llm: dict[str, Any], system: str, user: str, schema: dict[str, Any]) -> str:
    raw = json.dumps([llm.get("prompt_version", 1), system, user, schema], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def complete_json(
    system: str,
    user: str,
    schema: dict[str, Any],
    cfg: Settings,
    *,
    check: Check | None = None,
    client: httpx.Client | None = None,
) -> tuple[Any, str] | None:
    """``(validated JSON, provider name)`` or ``None``; ``check`` raises ``GuardError`` to reject an answer."""
    if not enabled(cfg):
        return None
    llm = cfg.llm
    key = _key(llm, system, user, schema)
    if key in _cache:
        _cache.move_to_end(key)
        value, provider = _cache[key]
        return value, f"{provider} (cached)"
    own = client is None
    http = client or httpx.Client(timeout=float(llm.get("timeout_s", 1.5)))
    try:
        for name in llm.get("providers", list(_PROVIDERS)):
            call = _PROVIDERS.get(str(name))
            if call is None:
                continue
            try:
                value = guard.check(call(llm.get(str(name), {}), system, user, llm, http), schema)
                if check is not None:
                    check(value)
            except LookupError:
                continue  # provider not configured (no key)
            except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
                log.info("llm provider %s skipped: %s", name, type(exc).__name__)
                continue
            _cache[key] = (value, str(name))
            while len(_cache) > int(llm.get("cache_max_entries", 512)):
                _cache.popitem(last=False)
            return value, str(name)
    finally:
        if own:
            http.close()
    return None


def clear_cache() -> None:
    """Forget cached answers (tests, or after a prompt change)."""
    _cache.clear()


__all__ = ["clear_cache", "complete_json", "enabled"]
