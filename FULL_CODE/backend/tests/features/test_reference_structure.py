"""F25 reference panel and F26 structured complaint (docs/specs/features/01-LAPTOP-1-SPEC.md F25, F26)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import get_settings
from nexus.features.l1.structure import split_parts, structure_complaint
from nexus.pipeline import triage
from tests.conftest import make_record

HAS_PACK = get_settings().data_path("primer").exists()


@pytest.fixture
def cfg() -> dict[str, Any]:
    ref: dict[str, Any] = get_settings().features["reference"]
    return ref


@pytest.mark.parametrize(
    ("text", "parts"),
    [
        ("fever, cough", ["fever", "cough"]),
        ("fever and cough and cold", ["fever", "cough", "cold"]),
        ("bukhar aur khansi", ["bukhar", "khansi"]),
        ("jwaram mariyu daggu + body pain", ["jwaram", "daggu", "body pain"]),
        ("pet dard. ulti; dast", ["pet dard", "ulti", "dast"]),
        ("sand in eye", ["sand in eye"]),  # "and" inside a word does not split
        ("Bukhar AUR khansi,,", ["Bukhar", "khansi"]),
        ("", []),
    ],
)
def test_split_parts(text: str, parts: list[str]) -> None:
    out = split_parts(text)
    assert [p for p, _, _ in out] == parts
    assert all(text[s:e] == p for p, s, e in out)  # spans point into the original


def _structure(cfg: dict[str, Any], complaint: str, **fields: Any) -> Any:
    return structure_complaint(triage(make_record(chief_complaint=complaint, **fields), explain=False), cfg)


def test_symptoms_duration_severity_and_negation(cfg: dict[str, Any]) -> None:
    s = _structure(cfg, "bukhar 3 din se aur bahut tez sar dard, ulti nahi")
    assert s.parts == ["bukhar 3 din se", "bahut tez sar dard", "ulti nahi"]
    assert s.duration == "3 din"
    assert s.fever_days == 3.0
    assert s.severity_words == ["bahut", "tez"]
    assert [x.negated for x in s.symptoms] == [False, False, True]
    assert s.negated == ["ulti"]


def test_a_flag_is_put_on_the_part_that_raised_it(cfg: dict[str, Any]) -> None:
    s = _structure(cfg, "chest pain since morning and sweating, no breathlessness", age_years=58)
    assert [(x.phrase, x.flag, x.negated) for x in s.symptoms] == [
        ("chest pain since morning", "RF_CHEST_PAIN_CARDIAC", False), ("sweating", None, False),
        ("no breathlessness", None, True),
    ]  # fmt: skip
    assert s.duration == "since morning"


def test_departments_and_possible_flags(cfg: dict[str, Any]) -> None:
    s = _structure(cfg, "bukhar hai 2 din se")
    assert 1 <= len(s.departments) <= 3
    probs = [d.probability for d in s.departments]
    assert probs == sorted(probs, reverse=True)
    assert {f.code for f in s.possible_flags} <= {"RF_HIGH_FEVER_INFANT", "RF_SEPSIS_SIGNS"}
    assert s.possible_flags
    confirmed = _structure(cfg, "fever 4 days, bleeding gums")
    assert "RF_DENGUE_WARNING" not in {f.code for f in confirmed.possible_flags}  # raised, so not "possible"


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "reference.db")) as c:
        yield c


def test_structure_endpoint(client: TestClient) -> None:
    form = {
        **make_record(chief_complaint="jwaram 2 rojulu mariyu daggu").model_dump(mode="json"),
        "visit_id": "OPD-F26TEST1",
    }
    client.post("/api/triage", json=form)
    out = client.get("/api/quality/OPD-F26TEST1/structure").json()
    assert out["parts"] == ["jwaram 2 rojulu", "daggu"]
    assert out["duration"] == "2 rojulu"
    assert client.get("/api/quality/OPD-NOPE/structure").status_code == 404


def test_glossary_marks_hindi_and_telugu_for_proofreading(client: TestClient) -> None:
    g = client.get("/api/reference/glossary").json()
    assert g["needs_proofreading"] == ["hi", "te"]
    assert all(e["en"] and e["hi"] and e["te"] for e in g["entries"])


@pytest.mark.skipif(not HAS_PACK, reason="needs the data pack in FULL_CODE/data/")
def test_reference_endpoints_read_the_pack(client: TestClient) -> None:
    primer = client.get("/api/reference/primer").json()
    by_number = {s["number"]: s for s in primer}
    assert [a["anchor"] for a in by_number["3"]["subsections"]] == ["3A", "3B", "3C", "3D"]
    assert "Red-flag" in by_number["4"]["title"]
    flags = client.get("/api/reference/red-flags").json()
    assert len(flags) == 30
    assert flags[0]["code"].startswith("RF_")
    depts = client.get("/api/reference/departments").json()
    assert any(d["department"] == "Emergency/Casualty" for d in depts)


def test_reference_without_the_pack_is_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(type(get_settings()), "resolved_data_dir", property(lambda self: tmp_path / "none"))
    assert client.get("/api/reference/red-flags").status_code == 503
    assert client.get("/api/reference/primer").status_code == 503
