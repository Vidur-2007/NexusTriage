"""F44 FHIR export, F46 allergy and medicine checks, F48 prescription photo (01-LAPTOP-1-SPEC.md)."""

from __future__ import annotations

import io
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from nexus.api import create_app
from nexus.api import quality as quality_api
from nexus.config import get_settings
from nexus.features.l1 import prescription
from nexus.features.l1.meds import check_meds
from nexus.llm import providers, vision
from tests.conftest import make_record

VID = "OPD-F44TEST1"


@pytest.fixture(autouse=True)
def _llm_off(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    for name in ("LLM_ENABLED", "GROQ_API_KEY", "GEMINI_API_KEY", "OLLAMA_HOST"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(providers, "ENV_FILE", tmp_path / "no.env")
    vision.clear_cache()
    yield
    vision.clear_cache()


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "f44.db")) as c:
        yield c


def _triage(client: TestClient, **over: Any) -> Any:
    rec = make_record(visit_id=VID, **over)
    res = client.post("/api/triage", json=rec.model_dump(mode="json"))
    assert res.status_code == 200
    return res.json()


def _references(node: Any) -> list[str]:
    if isinstance(node, dict):
        own = [node["reference"]] if isinstance(node.get("reference"), str) else []
        return own + [r for v in node.values() for r in _references(v)]
    if isinstance(node, list):
        return [r for v in node for r in _references(v)]
    return []


def test_fhir_bundle_shape_codes_and_references(client: TestClient) -> None:
    result = _triage(
        client, bp_systolic=150, bp_diastolic=95, pulse_bpm=124, temp_c=101.3, spo2_pct=91,
        chief_complaint="chest pain going to left arm with sweating since 1 hour",
    )  # fmt: skip
    res = client.get(f"/api/visits/{VID}/fhir")
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("application/fhir+json")
    assert "attachment" in res.headers["content-disposition"]
    bundle = res.json()
    assert bundle["resourceType"] == "Bundle"
    assert bundle["type"] == "collection"
    assert bundle["timestamp"].endswith("+05:30")
    resources = [e["resource"] for e in bundle["entry"]]
    assert all("resourceType" in r and r["id"] for r in resources)
    full = {e["fullUrl"] for e in bundle["entry"]}
    assert all(e["fullUrl"] == f"urn:uuid:{e['resource']['id']}" for e in bundle["entry"])
    refs = _references(bundle)
    assert refs, "Observations and Flags must point at the Patient and Encounter"
    assert set(refs) <= full  # every reference resolves inside the bundle

    patient = next(r for r in resources if r["resourceType"] == "Patient")
    assert patient["gender"] == "male"
    assert "name" not in patient
    assert "identifier" not in patient
    assert patient["extension"][0]["valueAge"] == {
        "value": 40, "unit": "years", "system": "http://unitsofmeasure.org", "code": "a",
    }  # fmt: skip
    enc = next(r for r in resources if r["resourceType"] == "Encounter")
    assert enc["class"]["code"] == "AMB"
    assert enc["period"]["start"] == "2026-08-25T09:30:00+05:30"

    vit = {
        r["code"]["coding"][0]["code"]: r["valueQuantity"]
        for r in resources
        if r["resourceType"] == "Observation" and "valueQuantity" in r
    }
    assert {k: (v["value"], v["code"], v["system"]) for k, v in vit.items()} == {
        "8480-6": (150, "mm[Hg]", "http://unitsofmeasure.org"),
        "8462-4": (95, "mm[Hg]", "http://unitsofmeasure.org"),
        "8867-4": (124, "/min", "http://unitsofmeasure.org"),
        "8310-5": (38.5, "Cel", "http://unitsofmeasure.org"),  # 101.3 read as °F
        "59408-5": (91, "%", "http://unitsofmeasure.org"),
    }
    level = next(r for r in resources if r["resourceType"] == "Observation" and "valueCodeableConcept" in r)
    assert level["valueCodeableConcept"]["text"] == f"Level {result['level']}"
    flags = sorted(r["code"]["text"] for r in resources if r["resourceType"] == "Flag")
    assert flags == sorted(result["red_flags"])

    audit = [e for e in client.get("/api/audit").json()["entries"] if e["action"] == "fhir_export"]
    assert audit[0]["visit_id"] == VID


def test_fhir_skips_missing_vitals_and_404(client: TestClient) -> None:
    _triage(
        client, bp_systolic=0, bp_diastolic=0, pulse_bpm=None, temp_c=None, sex="F", age_years=1, age_months=8
    )
    bundle = client.get(f"/api/visits/{VID}/fhir").json()
    kinds = [e["resource"]["resourceType"] for e in bundle["entry"]]
    assert kinds.count("Observation") == 2  # SpO2 and the triage level only
    patient = bundle["entry"][0]["resource"]
    assert patient["gender"] == "female"
    assert patient["extension"][0]["valueAge"]["code"] == "mo"
    assert client.get("/api/visits/OPD-NOPE/fhir").status_code == 404


MEDS = get_settings().features.get("meds", {})


@pytest.mark.parametrize(
    ("meds", "allergy", "want"),
    [
        ("amoxicillin 500 mg TDS, paracetamol", "penicillin", [("allergy_class", "penicillins")]),
        ("Septran DS twice daily", "sulpha drugs", [("allergy_class", "sulfonamides")]),
        ("ibuprofen 400 and diclofenac gel", "", [("duplicate_class", "nsaids")]),
        ("Glucochand-G1; metformin 500", "", [("duplicate_class", "biguanides")]),
        ("telmichand 40, amlochand 5", "", []),
        ("paracetamol 650 SOS", "penicillin", []),
        ("insulin injection", "insulinoma?", []),  # whole words only
        ("aspirin 75 + clopidogrel 75", "", [("duplicate_class", "antiplatelets")]),
    ],
)
def test_meds_highlights(meds: str, allergy: str, want: list[tuple[str, str]]) -> None:
    out = check_meds(meds, allergy, MEDS)
    assert [(h.kind, h.class_id) for h in out.highlights] == want
    assert all(h.message.endswith("Check with the doctor.") for h in out.highlights)


def test_allergies_are_stored_apart_and_never_reach_the_models(client: TestClient) -> None:
    _triage(client, current_medications="amoxicillin 500 mg, ibuprofen, diclofenac")
    assert client.get(f"/api/quality/{VID}/meds").json()["highlights"][0]["kind"] == "duplicate_class"
    res = client.put(
        f"/api/visits/{VID}/allergies", json={"allergies": "  Penicillin  (rash) ", "role": "nurse"}
    )
    assert res.status_code == 200
    got = client.get(f"/api/quality/{VID}/meds").json()
    assert got["allergies"] == "Penicillin (rash)"
    assert [(h["kind"], h["class_id"]) for h in got["highlights"]] == [
        ("allergy_class", "penicillins"),
        ("duplicate_class", "nsaids"),
    ]
    stored = client.get(f"/api/queue/{VID}/record").json()
    assert "allergies" not in json.dumps(stored).lower()
    assert "penicillin" not in json.dumps(stored).lower()
    client.put(f"/api/visits/{VID}/allergies", json={"allergies": ""})
    assert client.get(f"/api/quality/{VID}/meds").json()["highlights"][0]["kind"] == "duplicate_class"
    actions = [e for e in client.get("/api/audit").json()["entries"] if e["action"] == "meds_allergies_save"]
    assert len(actions) == 2
    assert client.put("/api/visits/OPD-NOPE/allergies", json={"allergies": "x"}).status_code == 404
    assert client.get("/api/quality/OPD-NOPE/meds").status_code == 404


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), "white").save(buf, format="JPEG")
    return buf.getvalue()


def _gemini(monkeypatch: pytest.MonkeyPatch, payload: Any, seen: list[httpx.Request]) -> None:
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-not-real")

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        text = payload if isinstance(payload, str) else json.dumps(payload)
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    monkeypatch.setattr(
        quality_api,
        "read_prescription",
        lambda img, cfg: prescription.read_prescription(
            img, cfg, client=httpx.Client(transport=httpx.MockTransport(handler))
        ),
    )


def test_prescription_off_is_503(client: TestClient) -> None:
    res = client.post("/api/quality/prescription", files={"file": ("rx.jpg", _jpeg(), "image/jpeg")})
    assert res.status_code == 503


def test_prescription_draft_from_gemini(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[httpx.Request] = []
    payload = {
        "medicines": [
            {"line": "Amoxicillin 500 mg  TDS x 5 days", "confidence": 0.92},
            {"line": "Glucochand-G1 1 tab OD", "confidence": 1.7},
            {"line": "   ", "confidence": 0.4},
        ],
        "unreadable": False,
    }
    _gemini(monkeypatch, payload, seen)
    res = client.post("/api/quality/prescription", files={"file": ("rx.jpg", _jpeg(), "image/jpeg")})
    assert res.status_code == 200
    body = res.json()
    assert body["current_medications"] == "Amoxicillin 500 mg TDS x 5 days; Glucochand-G1 1 tab OD"
    assert [ln["confidence"] for ln in body["lines"]] == [0.92, 1.0]
    assert body["unreadable"] is False
    assert seen[0].headers["x-goog-api-key"] == "test-key-not-real"
    assert "prescription" in json.loads(seen[0].content)["systemInstruction"]["parts"][0]["text"]


def test_prescription_guard_failure_is_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _gemini(monkeypatch, {"medicines": "not a list"}, [])
    res = client.post("/api/quality/prescription", files={"file": ("rx.jpg", _jpeg(), "image/jpeg")})
    assert res.status_code == 503
