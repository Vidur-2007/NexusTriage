"""Gemini side of the paper form scan (nexus/llm/vision.py) and its wiring into /api/intake-form/scan.

All HTTP to Gemini goes through ``httpx.MockTransport``: no network.
"""

from __future__ import annotations

import base64
import io
import json
import logging
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from nexus import llm
from nexus.api import create_app
from nexus.api import scan as scan_api
from nexus.config import Settings
from nexus.llm import providers, vision
from tests.scan.synth import Fill, draw_form, photograph
from tests.scan.test_reader import CHEST

KEY = "test-gemini-key-do-not-log"
CROPS = {"describe": b"\x89PNG describe", "medicines": b"\x89PNG medicines"}
Handler = Callable[[httpx.Request], httpx.Response]


@pytest.fixture(autouse=True)
def _isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    for name in ("LLM_ENABLED", "GROQ_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(providers, "ENV_FILE", tmp_path / "no.env")
    vision.clear_cache()
    yield
    vision.clear_cache()


@pytest.fixture
def gemini_on(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("GEMINI_API_KEY", KEY)


def _reply(payload: Any) -> httpx.Response:
    text = payload if isinstance(payload, str) else json.dumps(payload)
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def _client(payload: Any, seen: list[httpx.Request]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return _reply(payload)

    return httpx.Client(transport=httpx.MockTransport(handler))


def _timeout_client(seen: list[httpx.Request]) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    return httpx.Client(transport=httpx.MockTransport(handler))


# ------------------------------------------------------------------------------------- unit


def test_off_by_default_sends_nothing(base_settings: Settings) -> None:
    seen: list[httpx.Request] = []
    client = _client({"describe": "x", "medicines": ""}, seen)
    assert llm.read_handwriting(CROPS, base_settings, client=client) is None
    assert (
        llm.read_any_form(photograph(draw_form(base_settings.intake_form)), base_settings, client=client)
        is None
    )
    assert seen == []


def test_no_key_sends_nothing(base_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    seen: list[httpx.Request] = []
    client = _client({"describe": "x", "medicines": ""}, seen)
    assert llm.read_handwriting(CROPS, base_settings, client=client) is None
    assert not vision.available(base_settings)
    assert seen == []


@pytest.mark.usefixtures("gemini_on")
def test_handwriting_request_and_reply(base_settings: Settings) -> None:
    seen: list[httpx.Request] = []
    client = _client({"describe": "  pain since\n morning ", "medicines": "atorva 10"}, seen)
    out = llm.read_handwriting(CROPS, base_settings, client=client)
    assert out == {"describe": "pain since morning", "medicines": "atorva 10"}
    assert llm.read_handwriting(CROPS, base_settings, client=client) == out  # cached
    assert len(seen) == 1
    req = seen[0]
    assert req.url.path.endswith("/models/gemini-3.8-flash:generateContent")
    assert req.headers["x-goog-api-key"] == KEY
    assert KEY not in str(req.url)
    body = json.loads(req.content)
    parts = body["contents"][0]["parts"]
    assert [p["text"] for p in parts if "text" in p] == ["Box: describe", "Box: medicines"]
    assert [p["inlineData"]["mimeType"] for p in parts if "inlineData" in p] == ["image/png", "image/png"]
    gen = body["generationConfig"]
    assert gen["responseMimeType"] == "application/json"
    assert set(gen["responseSchema"]["properties"]) == {"describe", "medicines"}
    assert "temperature" not in gen
    assert "transliteration" in body["systemInstruction"]["parts"][0]["text"]


@pytest.mark.usefixtures("gemini_on")
@pytest.mark.parametrize(
    "make",
    [
        lambda seen: _client("not json at all", seen),
        lambda seen: _client({"describe": "only one box"}, seen),
        lambda seen: _client({"describe": 5, "medicines": ""}, seen),
        _timeout_client,
    ],
    ids=["not-json", "missing-key", "wrong-type", "timeout"],
)
def test_handwriting_failures_give_none(
    base_settings: Settings, make: Callable[[list[httpx.Request]], httpx.Client]
) -> None:
    seen: list[httpx.Request] = []
    assert llm.read_handwriting(CROPS, base_settings, client=make(seen)) is None
    assert len(seen) == 1


@pytest.mark.usefixtures("gemini_on")
def test_any_form_validation(base_settings: Settings) -> None:
    reply = {
        "age_years": {"value": "300", "confidence": 0.9},
        "age_months": {"value": None, "confidence": 0},
        "sex": {"value": "X", "confidence": 0.8},
        "pregnant": {"value": None, "confidence": 0},
        "arrival_mode": {"value": "Walk-in", "confidence": 0.7},
        "chief_complaint": {"value": "fever  3 days,\nbody pain", "confidence": 0.85},
        "known_conditions": {"value": "", "confidence": 0},
        "current_medications": {"value": None, "confidence": 0},
        "bp_systolic": {"value": "130", "confidence": 0.9},
        "bp_diastolic": {"value": "85", "confidence": 0.9},
        "pulse_bpm": {"value": "96 bpm", "confidence": 1.4},
        "temp_c": {"value": "38.4", "confidence": 0.9},
        "spo2_pct": {"value": "140", "confidence": 0.9},
        "unreadable": ["pregnant", "not_a_field"],
    }
    seen: list[httpx.Request] = []
    photo = photograph(draw_form(base_settings.intake_form, markers=False), jpeg_quality=80)
    result = llm.read_any_form(photo, base_settings, client=_client(reply, seen))
    assert result is not None
    d = result.draft
    assert (d.age_years, d.sex, d.arrival_mode) == ("", "", "walk-in")
    assert d.chief_complaint == "fever 3 days, body pain"
    assert (d.bp_systolic, d.bp_diastolic, d.pulse_bpm, d.temp_c, d.spo2_pct) == (
        "130",
        "85",
        "96",
        "38.4",
        "",
    )
    assert result.fields["age_years"].value is None
    assert result.fields["age_years"].note == "dropped: 300 is outside 0-120"
    assert result.fields["sex"].note == "dropped: 'X' is not an allowed option"
    assert result.fields["spo2_pct"].note == "dropped: 140 is outside 50-100"
    assert result.fields["pulse_bpm"].confidence == 1.0
    assert all(g.source == "gemini" for g in result.fields.values())
    assert result.unreadable == ["pregnant", "age_years", "sex", "spo2_pct"]
    body = json.loads(seen[0].content)
    image = next(p for p in body["contents"][0]["parts"] if "inlineData" in p)["inlineData"]
    assert image["mimeType"] == "image/jpeg"
    sent = Image.open(io.BytesIO(base64.b64decode(image["data"])))
    assert max(sent.size) <= int(base_settings.intake_form["vision"]["max_upload_side_px"])


@pytest.mark.usefixtures("gemini_on")
def test_key_never_logged(base_settings: Settings, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    seen: list[httpx.Request] = []
    llm.read_handwriting(CROPS, base_settings, client=_client({"describe": "a", "medicines": ""}, seen))
    vision.clear_cache()
    llm.read_handwriting(CROPS, base_settings, client=_client("bad", seen))
    vision.clear_cache()
    llm.read_handwriting(CROPS, base_settings, client=_timeout_client(seen))
    assert len(seen) == 3
    assert "gemini vision skipped" in caplog.text
    assert KEY not in caplog.text


# ------------------------------------------------------------------------------------- API


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "scan.db")) as c:
        yield c


def _route_gemini(monkeypatch: pytest.MonkeyPatch, payload: Any | None, seen: list[httpx.Request]) -> None:
    """Point the endpoint's Gemini calls at a MockTransport (payload None = timeout)."""

    def make() -> httpx.Client:
        return _timeout_client(seen) if payload is None else _client(payload, seen)

    monkeypatch.setattr(
        scan_api, "read_handwriting", lambda crops, cfg: vision.read_handwriting(crops, cfg, client=make())
    )
    monkeypatch.setattr(
        scan_api, "read_any_form", lambda img, cfg: vision.read_any_form(img, cfg, client=make())
    )


def _post(client: TestClient, photo: bytes) -> dict[str, Any]:
    r = client.post("/api/intake-form/scan", files={"file": ("form.jpg", photo, "image/jpeg")})
    assert r.status_code == 200
    body: dict[str, Any] = r.json()
    return body


def test_status(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    assert client.get("/api/intake-form/status").json() == {
        "offline": True,
        "handwriting": False,
        "any_form": False,
    }
    monkeypatch.setenv("LLM_ENABLED", "true")
    assert client.get("/api/intake-form/status").json()["handwriting"] is False  # no key
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    assert client.get("/api/intake-form/status").json() == {
        "offline": True,
        "handwriting": True,
        "any_form": True,
    }


def test_api_off_keeps_offline_result(
    client: TestClient, base_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[httpx.Request] = []
    _route_gemini(monkeypatch, {"describe": "x", "medicines": ""}, seen)
    fill = Fill(**{**CHEST.__dict__, "writing": ["describe"]})
    body = _post(client, photograph(draw_form(base_settings.intake_form, fill)))
    assert body["draft"]["chief_complaint"] == "chest pain, struggling to breathe for 2 days"
    assert body["warnings"] == ["Handwriting in describe not read: check the boxes in the photo"]
    assert seen == []


@pytest.mark.usefixtures("gemini_on")
def test_api_handwriting_appended(
    client: TestClient, base_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[httpx.Request] = []
    _route_gemini(monkeypatch, {"describe": "pain since morning, sweating", "medicines": "atorva"}, seen)
    fill = Fill(**{**CHEST.__dict__, "writing": ["describe"]})
    body = _post(client, photograph(draw_form(base_settings.intake_form, fill)))
    d = body["draft"]
    assert (
        d["chief_complaint"] == "chest pain, struggling to breathe for 2 days; pain since morning, sweating"
    )
    assert d["current_medications"] == "sugar ki goli; atorva"
    assert body["fields"]["describe"]["source"] == "gemini"
    assert body["fields"]["age_years"]["source"] == "marks"
    assert body["warnings"] == []
    assert len(seen) == 1


@pytest.mark.usefixtures("gemini_on")
@pytest.mark.parametrize("payload", ["{broken", None], ids=["bad-json", "timeout"])
def test_api_gemini_failure_keeps_offline_draft(
    client: TestClient, base_settings: Settings, monkeypatch: pytest.MonkeyPatch, payload: Any
) -> None:
    seen: list[httpx.Request] = []
    _route_gemini(monkeypatch, payload, seen)
    body = _post(client, photograph(draw_form(base_settings.intake_form, CHEST)))
    assert body["draft"]["chief_complaint"] == "chest pain, struggling to breathe for 2 days"
    assert body["draft"]["current_medications"] == "sugar ki goli"
    assert body["warnings"] == ["Handwriting not read: check the boxes in the photo"]
    assert len(seen) == 1


@pytest.mark.usefixtures("gemini_on")
def test_api_any_form(client: TestClient, base_settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[httpx.Request] = []
    reply = {"age_years": {"value": "45", "confidence": 0.9}, "sex": {"value": "F", "confidence": 0.95},
             "chief_complaint": {"value": "headache", "confidence": 0.8}, "unreadable": ["arrival_mode"]}  # fmt: skip
    _route_gemini(monkeypatch, reply, seen)
    body = _post(client, photograph(draw_form(base_settings.intake_form, markers=False)))
    assert body["template_found"] is False
    assert body["draft"]["age_years"] == "45"
    assert body["draft"]["sex"] == "F"
    assert body["fields"]["sex"] == {"value": "F", "confidence": 0.95, "source": "gemini", "note": ""}
    assert body["warnings"] == [scan_api.ANY_FORM_WARNING, "Not read: arrival mode"]


@pytest.mark.usefixtures("gemini_on")
def test_api_any_form_failure_says_no_markers(
    client: TestClient, base_settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[httpx.Request] = []
    _route_gemini(monkeypatch, None, seen)
    body = _post(client, photograph(draw_form(base_settings.intake_form, markers=False)))
    assert body["template_found"] is False
    assert body["warnings"][0].startswith("No corner markers found")
