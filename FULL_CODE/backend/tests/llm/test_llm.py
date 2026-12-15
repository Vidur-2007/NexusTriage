"""Optional LLM layer: off by default, schema guard, provider fallback, cache, no decision changes.

All HTTP goes through ``httpx.MockTransport``: these tests never touch the network or real keys.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from nexus import llm
from nexus.config import Settings
from nexus.llm import guard, providers
from nexus.llm.qa import _pick
from nexus.pipeline import triage
from tests.conftest import make_record

PRIMER = """# Primer

## 2. The 5-level scale
Level 1 immediate, Level 2 within 15 minutes, Level 5 routine.

## 3. The decision steps
Level 1 if SpO2 below 90 or unresponsive. Level 2 if any red flag.

## 4. Red-flag codes
RF_SNAKEBITE: any snake bite, even without symptoms.

## 7. When you cannot assess
ABSTAIN when the record cannot be assessed.
"""


@pytest.fixture(autouse=True)
def _isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    for name in ("LLM_ENABLED", "GROQ_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(providers, "ENV_FILE", tmp_path / "no.env")
    providers.clear_cache()
    yield
    providers.clear_cache()


@pytest.fixture
def on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("GROQ_API_KEY", "test-groq")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini")


def _client(handler: Callable[[httpx.Request], httpx.Response], calls: list[str]) -> httpx.Client:
    def wrapped(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        return handler(request)

    return httpx.Client(transport=httpx.MockTransport(wrapped))


def _groq_reply(content: Any) -> httpx.Response:
    text = content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def _gemini_reply(content: Any) -> httpx.Response:
    text = json.dumps(content, ensure_ascii=False)
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


REASONS = ["SpO2 88% is below 90: Level 1 (primer Section 3)", "Red flag RF_SNAKEBITE from the complaint"]
HINDI = ["SpO2 88% 90 से कम है: Level 1 (primer Section 3)", "शिकायत से रेड फ़्लैग RF_SNAKEBITE"]


# ------------------------------------------------------------------------------------------ switches
def test_off_by_default_makes_no_call(base_settings: Settings) -> None:
    calls: list[str] = []
    client = _client(lambda r: _groq_reply({"lines": HINDI}), calls)
    assert base_settings.policy.llm_enabled is False
    assert llm.enabled(base_settings) is False
    assert llm.translate_reasons(REASONS, "hi", base_settings, client=client) is None
    assert calls == []


def test_env_file_switch(base_settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text("LLM_ENABLED=true\n", encoding="utf-8")
    monkeypatch.setattr(providers, "ENV_FILE", env)
    assert llm.enabled(base_settings) is True
    monkeypatch.setenv("LLM_ENABLED", "false")  # the process environment wins over .env
    assert llm.enabled(base_settings) is False


def test_llm_package_is_outside_the_decision_path() -> None:
    import nexus.pipeline as pipeline_module

    source = Path(pipeline_module.__file__).read_text(encoding="utf-8")
    assert "nexus.llm" not in source
    assert "import llm" not in source


# ------------------------------------------------------------------------------------------- guard
def test_guard_accepts_valid_and_fenced_json() -> None:
    schema = {"type": "object", "required": ["a"], "properties": {"a": {"type": "integer"}}}
    assert guard.check('{"a": 1}', schema) == {"a": 1}
    assert guard.check('```json\n{"a": 2}\n```', schema) == {"a": 2}


@pytest.mark.parametrize(
    "text",
    ["not json", '{"b": 1}', '{"a": "1"}', '{"a": true}', '{"a": 1, "x": 2}', "[1]"],
)
def test_guard_rejects(text: str) -> None:
    schema = {
        "type": "object",
        "required": ["a"],
        "additionalProperties": False,
        "properties": {"a": {"type": "integer"}},
    }
    with pytest.raises(guard.GuardError):
        guard.check(text, schema)


# --------------------------------------------------------------------------------------- translate
def test_translate_with_groq(base_settings: Settings, on: None) -> None:
    calls: list[str] = []
    seen: dict[str, Any] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return _groq_reply({"lines": HINDI})

    out = llm.translate_reasons(REASONS, "hi", base_settings, client=_client(handler, calls))
    assert out == HINDI
    assert calls == ["api.groq.com"]
    assert seen["auth"] == "Bearer test-groq"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert "Hindi" in seen["body"]["messages"][0]["content"]


def test_translation_that_changes_a_number_falls_back(base_settings: Settings, on: None) -> None:
    calls: list[str] = []
    wrong = [HINDI[0].replace("88", "98"), HINDI[1]]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.groq.com":
            return _groq_reply({"lines": wrong})
        return _gemini_reply({"lines": HINDI})

    out = llm.translate_reasons(REASONS, "hi", base_settings, client=_client(handler, calls))
    assert out == HINDI
    assert calls == ["api.groq.com", "generativelanguage.googleapis.com"]


def test_wrong_line_count_timeouts_and_no_server_give_none(base_settings: Settings, on: None) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.groq.com":
            return _groq_reply({"lines": HINDI[:1]})  # one line short
        if request.url.host == "generativelanguage.googleapis.com":
            raise httpx.ReadTimeout("slow", request=request)
        raise httpx.ConnectError("no ollama", request=request)

    assert llm.translate_reasons(REASONS, "te", base_settings, client=_client(handler, calls)) is None
    assert calls == ["api.groq.com", "generativelanguage.googleapis.com", "127.0.0.1"]


def test_missing_keys_skip_cloud_providers(base_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    calls: list[str] = []
    reply = httpx.Response(200, json={"message": {"content": json.dumps({"lines": HINDI})}})
    out = llm.translate_reasons(REASONS, "hi", base_settings, client=_client(lambda r: reply, calls))
    assert out == HINDI
    assert calls == ["127.0.0.1"]  # Ollama only


def test_answers_are_cached(base_settings: Settings, on: None) -> None:
    calls: list[str] = []
    client = _client(lambda r: _groq_reply({"lines": HINDI}), calls)
    first = llm.translate_reasons(REASONS, "hi", base_settings, client=client)
    second = llm.translate_reasons(REASONS, "hi", base_settings, client=client)
    assert first == second == HINDI
    assert len(calls) == 1


def test_unsupported_language_or_empty_input(base_settings: Settings, on: None) -> None:
    calls: list[str] = []
    client = _client(lambda r: _groq_reply({"lines": []}), calls)
    assert llm.translate_reasons(REASONS, "fr", base_settings, client=client) is None
    assert llm.translate_reasons([], "hi", base_settings, client=client) is None
    assert calls == []


def test_translation_never_touches_the_triage_result(base_settings: Settings, on: None) -> None:
    result = triage(make_record(spo2_pct=88), explain=True)
    before = result.model_dump_json()
    reasons = result.explanation.reasons if result.explanation else ["x"]
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        lines = [f"[hi] {r}" for r in reasons[:12]]
        return _groq_reply({"lines": lines})

    llm.translate_reasons(reasons, "hi", base_settings, client=_client(handler, calls))
    assert result.model_dump_json() == before


# --------------------------------------------------------------------------------------------- Q&A
@pytest.fixture
def primer_settings(base_settings: Settings, tmp_path: Path) -> Settings:
    (tmp_path / base_settings.paths.files["primer"]).write_text(PRIMER, encoding="utf-8")
    return base_settings.model_copy(update={"data_dir": tmp_path})


def test_pick_sections_by_overlap(primer_settings: Settings) -> None:
    from nexus.llm.qa import _sections

    path = primer_settings.data_path("primer")
    secs = _sections(path, path.stat().st_mtime)
    assert [s[0] for s in secs] == ["2", "3", "4", "7"]
    assert _pick("is a snake bite always a red flag?", secs, 1)[0][0] == "4"


def test_primer_answer_with_valid_citations(primer_settings: Settings, on: None) -> None:
    calls: list[str] = []
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["user"] = json.loads(request.content)["messages"][1]["content"]
        return _groq_reply(
            {"answer": "Yes, any snake bite is RF_SNAKEBITE.", "answerable": True, "citations": ["4"]}
        )

    ans = llm.ask_primer(
        "Is a snake bite always a red flag?", primer_settings, client=_client(handler, calls)
    )
    assert ans is not None
    assert ans.citations == ["4"]
    assert ans.provider == "groq"
    assert "[Section 4]" in seen["user"]


def test_primer_answer_citing_an_unsent_section_is_rejected(primer_settings: Settings, on: None) -> None:
    calls: list[str] = []
    bad = {"answer": "See section 9.", "answerable": True, "citations": ["9"]}
    uncited = {"answer": "Yes.", "answerable": True, "citations": []}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.groq.com":
            return _groq_reply(bad)
        if request.url.host == "generativelanguage.googleapis.com":
            return _gemini_reply(uncited)
        raise httpx.ConnectError("no ollama", request=request)

    assert llm.ask_primer("snake bite?", primer_settings, client=_client(handler, calls)) is None


def test_primer_missing_gives_none(base_settings: Settings, on: None, tmp_path: Path) -> None:
    cfg = base_settings.model_copy(update={"data_dir": tmp_path})
    assert llm.ask_primer("anything", cfg) is None
