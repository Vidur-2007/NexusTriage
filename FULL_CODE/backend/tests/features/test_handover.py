"""F2 doctor handover summary (docs/specs/features/01-LAPTOP-1-SPEC.md F2).

The records mirror demo cases 2 (chest pain as "gas"), 7 (complaint "OPD", no vitals -> ABSTAIN) and
6 (102.7 in the °C box). The explanation is pinned so the snapshot does not depend on whether trained
model binaries are installed (they only change the confidence words of line 6).
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from nexus.api import create_app
from nexus.config import get_settings
from nexus.contracts import Explanation, IntakeRecord, LevelOrAbstain, TriageResult
from nexus.db.queue import QueueItem
from nexus.features.l1.handover import StaffAction, handover_summary
from nexus.pipeline import triage
from tests.conftest import make_record

T0 = datetime(2026, 8, 25, 10, 42)
PINNED = Explanation(
    reasons=[], shap_top=[], counterfactuals=[], similar_cases=[], conformal_set=[],
    agreement="5 of 5 models: emergency", confidence_band="High",
)  # fmt: skip
CHEST_PAIN = {
    "visit_id": "OPD-HO0002", "arrival_ts": "2026-08-25T10:30:00", "age_years": 66, "sex": "F",
    "arrival_mode": "brought by family", "bp_systolic": 160, "bp_diastolic": 104, "pulse_bpm": 88,
    "temp_c": 36.9, "spo2_pct": 97,
    "chief_complaint": "mujhe subah se pet mein gas hai, thanda pasina aa raha hai, chakkar aa rahe hain",
    "known_conditions": "BP;sugar", "current_medications": "glimepiride 1mg; losartan 50",
}  # fmt: skip
NO_INFO = {
    "visit_id": "OPD-HO0007", "age_years": 45, "sex": "F", "chief_complaint": "OPD", "bp_systolic": None,
    "bp_diastolic": None, "pulse_bpm": None, "temp_c": None, "spo2_pct": None, "known_conditions": "-",
    "current_medications": "",
}  # fmt: skip
FAHRENHEIT = {
    "visit_id": "OPD-HO0006", "age_years": 44, "sex": "F", "bp_systolic": 110, "bp_diastolic": 64,
    "pulse_bpm": 87, "temp_c": 102.7, "spo2_pct": 99,
    "chief_complaint": "4 din se kalaai aur takhne mein dard, chal nahi pa rahi",
}  # fmt: skip


@pytest.fixture
def cfg() -> dict[str, Any]:
    handover: dict[str, Any] = get_settings().features["handover"]
    return handover


def _case(fields: dict[str, object]) -> tuple[IntakeRecord, TriageResult]:
    record = make_record(**fields)
    result = triage(record)
    return record, result.model_copy(update={"explanation": PINNED})


def _item(result: TriageResult, level: LevelOrAbstain | None = None, waited: float = 12.0) -> QueueItem:
    return QueueItem(
        visit_id=result.visit_id, level=result.level if level is None else level, triaged_level=result.level,
        department=result.department, red_flags=result.red_flags, arrival_ts=T0, waited_min=waited,
        status="waiting", overdue=False, lane="main",
    )  # fmt: skip


def test_chest_pain_snapshot(cfg: dict[str, Any]) -> None:
    record, result = _case(CHEST_PAIN)
    out = handover_summary(record, result, _item(result), [], cfg=cfg, token=47, now=T0)
    assert out.lines == [
        "66 F, brought by family, waiting 12 min (token 47)",
        'C/O: "mujhe subah se pet mein gas hai, thanda pasina aa raha hai, chakkar aa rahe hain" (Hinglish)',
        'Red flags: RF_CHEST_PAIN_CARDIAC (phrase "thanda pasina")',
        "Vitals: BP 160/104, HR 88, T 36.9 °C, SpO2 97%",
        "Rules fired: B.RED_FLAG (Primer 3B / 4)",
        "Suggested: Level 2, Emergency/Casualty (High confidence, 5 of 5 models)",
        "Known: BP, sugar · Meds: glimepiride 1mg, losartan 50",
    ]
    assert out.text == "\n".join(out.lines)
    assert out.generated_at == T0


def test_abstain_snapshot(cfg: dict[str, Any]) -> None:
    record, result = _case(NO_INFO)
    assert result.level == "ABSTAIN"
    out = handover_summary(record, result, None, [], cfg=cfg)
    assert out.lines == [
        "45 F, walked in",
        'C/O: "OPD"',
        "Red flags: none",
        "Vitals: BP missing, HR missing, T missing, SpO2 missing",
        "No escalation rule fired",
        "Suggested: ABSTAIN, nurse to assess now (Cannot assess: no usable complaint and 0 usable vital(s))",
        "Known: none recorded · Meds: none recorded",
    ]


def test_fahrenheit_note_and_long_complaint(cfg: dict[str, Any]) -> None:
    record, result = _case(FAHRENHEIT)
    out = handover_summary(record, result, None, [], cfg=cfg)
    assert out.lines[3] == "Vitals: BP 110/64, HR 87, T 39.3 °C (102.7 read as °F → 39.3 °C), SpO2 99%"
    assert out.lines[4] == "Rules fired: C.TEMP_GE_39_1 (Primer 3C)"
    long = handover_summary(record, result, None, [], cfg={**cfg, "max_complaint_chars": 20})
    assert long.lines[1].startswith('C/O: "4 din se kalaai aur…"')


def test_staff_change_shows_now_line(cfg: dict[str, Any]) -> None:
    record, result = _case(CHEST_PAIN)
    escalation = StaffAction(
        action="escalate", actor_role="nurse", before_level="2", after_level="1", reason="looks worse", ts=T0
    )
    out = handover_summary(record, result, _item(result, level=1), [escalation], cfg=cfg)
    assert out.lines[5].endswith('. Now: Level 1 after nurse escalation ("looks worse")')
    seen = _item(result).model_copy(update={"status": "seen"})
    assert (
        handover_summary(record, result, seen, [], cfg=cfg).lines[0]
        == "66 F, brought by family, seen by the doctor"
    )
    kept = handover_summary(record, result, _item(result, level=1), [], cfg=cfg)
    assert kept.lines[5].endswith(". Now: Level 1 (kept from an earlier, more urgent triage)")


# --- API and slip ----------------------------------------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(db_path=tmp_path / "handover.db")) as c:
        yield c


def test_endpoint_and_escaped_slip(client: TestClient) -> None:
    hostile = {**CHEST_PAIN, "visit_id": "OPD-HO0099",
               "chief_complaint": 'thanda pasina <script>alert("x")</script> & chest pain',
               "known_conditions": "<b>BP</b>"}  # fmt: skip
    assert client.post("/api/triage", json=make_record(**hostile).model_dump(mode="json")).status_code == 200
    out = client.get("/api/queue/OPD-HO0099/handover").json()
    assert len(out["lines"]) == 7
    assert '<script>alert("x")</script>' in out["lines"][1]  # JSON keeps the text as typed
    slip = client.get("/api/queue/OPD-HO0099/slip").text
    box = slip[slip.index("<h2>Handover</h2>") :]
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; chest pain" in box
    assert "&lt;b&gt;BP&lt;/b&gt;" in box
    assert "<script>" not in slip
    assert slip.index("<h2>Decision</h2>") < slip.index("<h2>Handover</h2>")
    assert client.get("/api/queue/OPD-NOPE/handover").status_code == 404
