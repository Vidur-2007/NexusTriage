"""F19 analytics: the 12 examples map offline; invalid LLM output falls back; numbers come from the data."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import Settings, get_settings
from nexus.features.l3 import analytics
from nexus.features.l3.analytics import find_dates, match_keywords, validate
from nexus.features.l3.config import feature_cfg
from nexus.llm import providers

EXAMPLES = feature_cfg(get_settings(), "analytics")["examples"]


@pytest.mark.parametrize("example", EXAMPLES, ids=[e["template"] for e in EXAMPLES])
def test_examples_map_offline(example: dict[str, str], real_data: Path) -> None:
    p = match_keywords(example["q"], get_settings())
    assert p is not None
    assert p.template == example["template"]


def test_twelve_examples_cover_every_template() -> None:
    assert len(EXAMPLES) == 12
    assert {e["template"] for e in EXAMPLES} == set(analytics.TEMPLATES)


def test_dates_in_words() -> None:
    assert find_dates("compare 10 Aug and Aug 16th, then 2026-09-01 and 3/9") == [
        "2026-08-10",
        "2026-08-16",
        "2026-09-01",
        "2026-09-03",
    ]
    assert find_dates("no dates here, 32 Aug or 5 Foo") == []


def test_validation_rejects_days_outside_the_pack() -> None:
    days = ["2026-08-24", "2026-08-25"]
    assert validate({"template": "busiest_hour", "date": "2026-08-25"}, days).date == "2026-08-25"
    for bad in ({"template": "busiest_hour", "date": "2027-01-01"}, {"template": "drop_tables"},
                {"template": "compare_days", "date": "2026-08-25"}, {"template": "level_mix", "start": "2026-08-25", "end": "2026-08-24"}):  # fmt: skip
        with pytest.raises(ValueError, match=r"pack day|YYYY|start after|needs|validation error"):
            validate(bad, days)


@pytest.fixture
def app(synthetic_env: Settings, tmp_path: Path) -> Iterator[FastAPI]:
    app = create_app(db_path=tmp_path / "analytics.db")
    with TestClient(app):
        yield app


def _ask(app: FastAPI, q: str) -> Any:
    return TestClient(app).post("/api/analytics/ask", json={"question": q})


def test_invalid_llm_output_falls_back_to_keywords(app: FastAPI, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(providers, "enabled", lambda cfg: True)
    seen: list[str] = []

    def bad_llm(
        system: str,
        user: str,
        schema: dict[str, Any],
        cfg: Settings,
        *,
        check: Any = None,
        client: Any = None,
    ) -> Any:
        seen.append(user)
        value = {"template": "busiest_hour", "date": "2031-02-30"}  # not a pack day
        if check is not None:
            check(value)  # the guard rejects it, as providers.complete_json would
        return value, "groq"

    monkeypatch.setattr(providers, "complete_json", bad_llm)
    res = _ask(app, "Which departments were busiest on 25 Aug?")
    assert res.status_code == 200, res.text
    body = res.json()
    assert seen
    assert body["mapped_by"] == "keywords"
    assert body["params"]["template"] == "department_load"


def test_valid_llm_mapping_is_used_but_numbers_come_from_the_data(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(providers, "enabled", lambda cfg: True)
    monkeypatch.setattr(
        providers,
        "complete_json",
        lambda *a, **k: ({"template": "level_mix", "start": "2026-08-25", "end": "2026-08-25"}, "gemini"),
    )
    body = _ask(app, "how sick were people on the 25th, roughly 999 of them?").json()
    assert body["mapped_by"] == "llm:gemini"
    n = sum(int(r[1]) for r in body["table"]["rows"])
    assert body["sentence_vars"]["n"] == str(n)
    assert "999" not in body["sentence"]
    assert body["sentence_key"] == "f.analytics.answer.level_mix"


def test_answers_offline(app: FastAPI) -> None:
    body = _ask(app, "Top red flags on 25 Aug").json()
    assert body["mapped_by"] == "keywords"
    assert body["read_as"] == "top red flags on 25 Aug"
    assert body["sources"] == ["pipeline"]
    wait = _ask(app, "median emergency wait under fcfs on 25 Aug").json()
    assert wait["simulated"] is True
    assert wait["sources"] == ["simulation"]
    none = _ask(app, "any department overload on 25 Aug").json()
    assert none["sentence_key"] == "f.analytics.answer.overload_episodes.none"
    assert _ask(app, "tell me a joke please").status_code == 422
