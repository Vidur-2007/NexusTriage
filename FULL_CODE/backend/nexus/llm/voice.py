"""Voice intake: a recorded complaint transcribed by Whisper on Groq (Part C spec "Optional LLM layer").

``transcribe(audio, filename, cfg)`` returns the spoken complaint as text, or ``None`` when the layer is
off, there is no Groq key, the audio is too large, the call fails or times out, or the reply is not the
expected JSON. The text only fills the complaint box for the nurse to read and edit before triage: it
never sets a level, flag or department. Audio is sent only to Groq and is never stored.
"""

from __future__ import annotations

import hashlib
import logging
from collections import OrderedDict
from typing import Any

import httpx

from nexus.config import Settings
from nexus.llm import guard
from nexus.llm.providers import _env, enabled

log = logging.getLogger(__name__)
_SCHEMA: dict[str, Any] = {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}}
_cache: OrderedDict[str, str] = OrderedDict()


def transcribe(
    audio: bytes,
    filename: str,
    cfg: Settings,
    *,
    content_type: str = "audio/webm",
    client: httpx.Client | None = None,
) -> str | None:
    """Text of the recorded complaint, or ``None`` if voice intake is unavailable."""
    spec: dict[str, Any] = cfg.llm.get("voice", {})
    key = _env(str(spec.get("key_env", "GROQ_API_KEY")))
    if not enabled(cfg) or not key or not audio or len(audio) > int(spec.get("max_audio_bytes", 2_000_000)):
        return None
    digest = hashlib.sha256(audio).hexdigest()
    if digest in _cache:
        return _cache[digest]
    own = client is None
    http = client or httpx.Client(timeout=float(spec.get("timeout_s", 4.0)))
    try:
        resp = http.post(
            str(spec.get("url", "https://api.groq.com/openai/v1/audio/transcriptions")),
            headers={"Authorization": f"Bearer {key}"},
            data={"model": str(spec.get("model", "whisper-large-v3-turbo")), "response_format": "json",
                  "temperature": "0"},
            files={"file": (filename or "complaint.webm", audio, content_type)},
        )  # fmt: skip
        resp.raise_for_status()
        value = guard.check(resp.text, _SCHEMA)
    except (httpx.HTTPError, ValueError) as exc:
        log.info("voice transcription skipped: %s", type(exc).__name__)
        return None
    finally:
        if own:
            http.close()
    text = " ".join(str(value["text"]).split())[: int(spec.get("max_text_chars", 500))]
    if not text:
        return None
    _cache[digest] = text
    while len(_cache) > int(cfg.llm.get("cache_max_entries", 512)):
        _cache.popitem(last=False)
    return text


def clear_cache() -> None:
    """Forget cached transcriptions (tests)."""
    _cache.clear()


__all__ = ["clear_cache", "transcribe"]
