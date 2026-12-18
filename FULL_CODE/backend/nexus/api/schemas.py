"""Request and response models of the HTTP API (master spec Section 8).

Field names are the JSON keys; the pipeline's own types come from ``nexus.contracts`` unchanged.
"""

from __future__ import annotations

import secrets
import string
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from nexus.config import CostsConfig, DemoExpected, DepartmentsConfig, PolicyConfig, VitalsConfig
from nexus.contracts import CleanVitals, IntakeRecord, Level, LevelOrAbstain, RuleFloor, SimResult

_ID_ALPHABET = string.ascii_uppercase + string.digits

INTAKE_EXAMPLE: dict[str, Any] = {
    "age_years": 66,
    "sex": "M",
    "arrival_mode": "brought by family",
    "bp_systolic": 160,
    "bp_diastolic": 104,
    "pulse_bpm": 88,
    "temp_c": 36.9,
    "spo2_pct": 97,
    "chief_complaint": "mujhe subah se pet mein gas hai, thanda pasina aa raha hai, chakkar aa rahe hain",
    "known_conditions": "sugar; BP",
    "current_medications": "glimepiride 1 mg; Amlochand 5",
}


TriageSource = Literal["console", "recheck", "followup", "batch"]


class TriageRequest(IntakeRecord):
    """An ``IntakeRecord`` whose ``visit_id`` and ``arrival_ts`` are optional (the server fills them)."""

    model_config = ConfigDict(json_schema_extra={"examples": [INTAKE_EXAMPLE]})

    visit_id: str | None = None  # type: ignore[assignment]
    arrival_ts: datetime | None = None  # type: ignore[assignment]
    source: TriageSource | None = Field(
        default=None, description="where this triage came from (triage_history); default console"
    )

    def to_record(self) -> IntakeRecord:
        data = self.model_dump(exclude={"source"})
        data["visit_id"] = self.visit_id or "OPD-" + "".join(secrets.choice(_ID_ALPHABET) for _ in range(8))
        data["arrival_ts"] = self.arrival_ts or datetime.now().replace(microsecond=0)
        return IntakeRecord.model_validate(data)


class HealthResponse(BaseModel):
    status: Literal["ok"]
    versions: dict[str, str]
    models_loaded: bool
    llm_enabled: bool


class RuleInfo(BaseModel):
    rule_id: str
    step: Literal["A", "B", "C", "D"]
    description: str
    condition: str
    max_level: Level
    primer_ref: str
    hits_on_holdout: int | None = Field(
        description="holdout rows this rule fired on (latest run); null if no run"
    )


class RulesTestRequest(BaseModel):
    """Vitals for the rules page "Test it" box."""

    model_config = ConfigDict(json_schema_extra={"examples": [{"age_years": 40, "spo2_pct": 88}]})

    age_years: int = Field(ge=0, le=120)
    age_months: int | None = Field(default=None, ge=0, le=23)
    pregnant: Literal["Y", "N", "unknown"] | None = None
    bp_systolic: float | None = None
    bp_diastolic: float | None = None
    pulse_bpm: float | None = None
    temp_c: float | None = None
    spo2_pct: float | None = None


class RulesTestResponse(BaseModel):
    vitals: CleanVitals
    floor: RuleFloor


class MetricsResponse(BaseModel):
    run_id: str | None
    score: dict[str, Any] | None
    ladder: list[dict[str, Any]]
    fairness: dict[str, Any]
    latency: dict[str, Any]
    abstain_rate: float | None
    calibration: dict[str, Any]


class DemoCase(BaseModel):
    id: int
    title: str
    shows: str
    record: IntakeRecord
    expected: DemoExpected


class WhatIfRequest(BaseModel):
    """A record plus field changes (console sliders); the result is not queued or audited."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"record": INTAKE_EXAMPLE, "changes": {"spo2_pct": 88}}]}
    )

    record: TriageRequest
    changes: dict[str, Any] = Field(default_factory=dict)


class ActionRequest(BaseModel):
    """A nurse/doctor action on a queue item. ``role`` is self-declared (demo; no authentication)."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"action": "escalate", "reason": "looks worse than the form says", "role": "nurse"},
                {"action": "override", "new_level": 4, "reason": "known chronic pain", "role": "doctor"},
            ]
        }
    )

    action: Literal["accept", "escalate", "override", "remeasure", "call", "seen"] = Field(
        description="call (to a room) and seen (consult done) change the status only, never the level"
    )
    new_level: LevelOrAbstain | None = None
    reason: str = Field(default="", max_length=1000)
    role: Literal["nurse", "doctor"] = "nurse"


class SimulationResponse(BaseModel):
    date: str
    fcfs: SimResult
    nexus: SimResult


class ConfigResponse(BaseModel):
    config_hash: str
    costs: CostsConfig
    cost_matrix: dict[str, dict[str, float]]
    policy: PolicyConfig
    vitals: VitalsConfig
    departments: DepartmentsConfig
    models: dict[str, Any]
    sim: dict[str, Any]


class ReloadResponse(BaseModel):
    previous_hash: str
    config_hash: str
    changed: bool


class AuditEntry(BaseModel):
    id: int
    ts: str
    visit_id: str
    actor_role: str
    action: str
    before_level: str
    after_level: str
    reason: str
    config_hash: str
    manifest_version: str
    prev_hash: str
    hash: str


class AuditResponse(BaseModel):
    n_entries: int
    chain_valid: bool
    entries: list[AuditEntry]
