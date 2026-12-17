"""Voice intake and the /api/llm endpoints: off by default, 503 when unavailable, never touch triage.

All HTTP to providers goes through ``httpx.MockTransport`` or a monkeypatched function: no network.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from nexus import llm
from nexus.api import create_app
from nexus.api import llm as llm_api
from nexus.config import Settings
from nexus.llm import providers, voice
from nexus.llm.qa import PrimerAnswer

AUDIO = b"RIFF fake webm bytes"


@pytest.fixture(autouse=True)
def _isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    for name in ("LLM_ENABLED", "GROQ_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(providers, "ENV_FILE", tmp_path / "no.env")
    voice.clear_cache()
    yield
    voice.clear_cache()


def _whisper(text: str, seen: list[httpx.Request]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"text": text})

    return httpx.Client(transport=httpx.MockTransport(handler))


# ------------------------------------------------------------------------------------------- voice
def test_voice_off_by_default(base_settings: Settings) -> None:
    seen: list[httpx.Request] = []
    assert llm.transcribe(AUDIO, "a.webm", base_settings, client=_whisper("x", seen)) is None
    assert seen == []


def test_voice_needs_a_groq_key(base_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    seen: list[httpx.Request] = []
    assert llm.transcribe(AUDIO, "a.webm", base_settings, client=_whisper("x", seen)) is None
    assert seen == []


def test_voice_transcribes_and_caches(base_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq")
    seen: list[httpx.Request] = []
    client = _whisper("  saanp ne kaata,\n pair pe   ", seen)
    assert llm.transcribe(AUDIO, "a.webm", base_settings, client=client) == "saanp ne kaata, pair pe"
    assert llm.transcribe(AUDIO, "a.webm", base_settings, client=client) == "saanp ne kaata, pair pe"
    assert len(seen) == 1
    req = seen[0]
    assert req.url.path.endswith("/audio/transcriptions")
    assert req.headers["authorization"] == "Bearer test-groq"
    assert b"whisper-large-v3-turbo" in req.content
    assert AUDIO in req.content


def test_voice_failures_give_none(base_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq")

    def timeout(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    slow = httpx.Client(transport=httpx.MockTransport(timeout))
    assert llm.transcribe(AUDIO, "a.webm", base_settings, client=slow) is None
    bad = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, text="not json")))
    assert llm.transcribe(AUDIO, "a.webm", base_settings, client=bad) is None
    seen: list[httpx.Request] = []
    big = b"x" * (int(base_settings.llm["voice"]["max_audio_bytes"]) + 1)
    assert llm.transcribe(big, "a.webm", base_settings, client=_whisper("x", seen)) is None
    assert seen == []


# --------------------------------------------------------------------------------------------- API
@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "llm.db")) as c:
        yield c


def test_status_and_503_when_off(client: TestClient) -> None:
    assert client.get("/api/llm/status").json() == {"enabled": False, "languages": [], "voice": False}
    assert client.get("/api/health").json()["llm_enabled"] is False
    assert client.post("/api/llm/translate", json={"reasons": ["x"], "lang": "hi"}).status_code == 503
    assert client.post("/api/llm/ask", json={"question": "what is level 2?"}).status_code == 503
    files = {"file": ("a.webm", AUDIO, "audio/webm")}
    assert client.post("/api/llm/transcribe", files=files).status_code == 503


def test_validation(client: TestClient) -> None:
    assert client.post("/api/llm/translate", json={"reasons": ["x"], "lang": "fr"}).status_code == 422
    assert client.post("/api/llm/translate", json={"reasons": [], "lang": "hi"}).status_code == 422
    assert client.post("/api/llm/ask", json={"question": ""}).status_code == 422


def test_endpoints_when_on(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setattr(
        llm_api.llm, "translate_reasons", lambda reasons, lang, cfg: [f"[{lang}] {r}" for r in reasons]
    )
    monkeypatch.setattr(
        llm_api.llm,
        "ask_primer",
        lambda q, cfg: PrimerAnswer(answer="Yes.", answerable=True, citations=["4"], provider="groq"),
    )
    monkeypatch.setattr(llm_api.llm, "transcribe", lambda audio, name, cfg, content_type: "pet mein dard")
    status = client.get("/api/llm/status").json()
    assert status == {"enabled": True, "languages": ["hi", "te"], "voice": True}
    tr = client.post("/api/llm/translate", json={"reasons": ["a", "b"], "lang": "te"}).json()
    assert tr == {"lang": "te", "lines": ["[te] a", "[te] b"]}
    assert client.post("/api/llm/ask", json={"question": "snake bite?"}).json()["citations"] == ["4"]
    files = {"file": ("a.webm", AUDIO, "audio/webm")}
    assert client.post("/api/llm/transcribe", files=files).json() == {"text": "pet mein dard"}


def test_transcribe_rejects_large_audio(client: TestClient, base_settings: Settings) -> None:
    big = b"x" * (int(base_settings.llm["voice"]["max_audio_bytes"]) + 1)
    assert (
        client.post("/api/llm/transcribe", files={"file": ("a.webm", big, "audio/webm")}).status_code == 413
    )
