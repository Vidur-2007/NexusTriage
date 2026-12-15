"""Typed contracts shared by every pipeline stage. Changing this file needs a contract PR."""
from __future__ import annotations
from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field

Level = Literal[1, 2, 3, 4, 5]
LevelOrAbstain = Literal[1, 2, 3, 4, 5, "ABSTAIN"]
VitalState = Literal["ok", "recovered", "implausible", "missing"]
VitalName = Literal["bp_systolic", "bp_diastolic", "pulse_bpm", "temp_c", "spo2_pct"]
Sex = Literal["M", "F", "Other"]
ArrivalMode = Literal["walk-in", "brought by family", "ambulance-referred"]

class IntakeRecord(BaseModel):
    visit_id: str
    arrival_ts: datetime
    age_years: int = Field(ge=0, le=120)
    age_months: int | None = None
    sex: Sex
    pregnant: Literal["Y", "N", "unknown"] | None = None
    arrival_mode: ArrivalMode
    bp_systolic: float | None = None
    bp_diastolic: float | None = None
    pulse_bpm: float | None = None
    temp_c: float | None = None
    spo2_pct: float | None = None
    chief_complaint: str | None = None
    known_conditions: str | None = None
    current_medications: str | None = None

    @property
    def age(self) -> float:
        """Age in years; uses months/12 when age_months is present."""
        return self.age_months / 12 if self.age_months is not None else float(self.age_years)

class VitalReading(BaseModel):
    name: VitalName
    raw: float | None
    value: float | None            # cleaned value in canonical units (°C, mmHg, bpm, %)
    state: VitalState
    note: str = ""                 # e.g. "102.7 read as °F → 39.3 °C"

class CleanVitals(BaseModel):
    readings: dict[VitalName, VitalReading]
    usable_count: int              # primer Sec 7 definition (BP pair counts once)
    escalate_on_doubt: list[str] = []   # implausible values whose only reading is critical

class GateResult(BaseModel):
    assessable: bool
    reason: str

class FlagHit(BaseModel):
    code: str                      # one of the 30 RF_ codes
    source: Literal["lexicon", "model", "vital"]
    phrase: str = ""               # matched text in the ORIGINAL complaint
    span: tuple[int, int] | None = None
    context_rule: str = ""         # e.g. "fever 4 days + gum bleeding, no other source"
    score: float = 1.0             # 1.0 for lexicon/vital; model probability otherwise

class ContextFlags(BaseModel):
    diabetic: bool = False
    on_insulin_or_sulfonylurea: bool = False
    hypertensive: bool = False
    asthma_copd: bool = False
    on_chemotherapy: bool = False
    pregnant: bool = False
    postpartum: bool = False
    heat_exposure: bool = False
    age_band: Literal["<3m", "<1y", "<5y", "<8y", "<12y", "<15y", "<16y", ">=16y"]

class TextAnalysis(BaseModel):
    original: str
    normalised: str
    language: str                  # "en", "hinglish", "hi-deva", "te-latn", "ta-latn", "bn-latn", "mr-latn", "unknown"
    is_junk: bool                  # complaint is one of the 20 uninformative strings
    context: ContextFlags
    flags: list[FlagHit]           # lexicon hits after context rules (high precision)
    candidate_flags: list[FlagHit] # weaker hits kept as model features, never emitted alone
    level1_signs: list[str]        # "unresponsive","convulsing_now","gasping_blue","shock","massive_bleeding","anaphylaxis_severe","needs_drug_now"
    negated: list[str]
    fever_days: float | None
    complaint_category: str        # "medical","eye","ent","dental","skin","injury","surgical","obg","psych","chest_tb","cardiac_stable","admin"
    specialty_locked: bool         # eye/ENT/dental/skin/injury/surgical → specialty at any age
    dept_hint: str | None
    resource_estimate: int | None  # 0, 1 or 2 (=2+), from the primer's resource table
    resource_evidence: list[str] = []

class RuleHit(BaseModel):
    rule_id: str                   # e.g. "B.SPO2_LT_92"
    max_level: Level               # the least urgent level this rule allows
    reason: str                    # "SpO2 88 < 92 → at least Level 2"
    primer_ref: str                # "Primer 3B"
    inputs: dict[str, float | str | None]

class RuleFloor(BaseModel):
    max_allowed_level: Level       # 5 when no rule fires
    hits: list[RuleHit]
    level1_fired: bool

class ModelVote(BaseModel):
    model: str                     # "lightgbm", "catboost", "xgboost", "logreg", "e5_logreg", "ebm"
    p_emergency: float
    weight: float                  # blend weight (0 = shown, not voting)

class ModelOutput(BaseModel):
    p_emergency: float             # calibrated, blended
    p_level_given_non_emergency: dict[Literal["3", "4", "5"], float]
    dept_probs: dict[str, float]   # 12 non-emergency departments
    flag_probs: dict[str, float]   # RF_ code → probability
    votes: list[ModelVote]
    blend_method: Literal["weighted_average", "stacking", "safety_max", "stub"]
    manifest_version: str

class Decision(BaseModel):
    level: LevelOrAbstain
    expected_costs: dict[str, float]   # keys "1".."5","ABSTAIN"; options blocked by the floor are absent
    allowed_options: list[str]
    reason: str                        # "ABSTAIN cheapest: 1.31 vs Level 3 at 2.40"

class ShapItem(BaseModel):
    feature: str                   # human label: "brought by ambulance", "word: 'pasina'"
    value: float                   # signed contribution to P(emergency) (log-odds, blended)
    span: tuple[int, int] | None = None

class Counterfactual(BaseModel):
    change: str                    # "SpO2 88 → 95"
    new_level: LevelOrAbstain
    note: str = ""

class SimilarCase(BaseModel):
    visit_id: str
    complaint: str
    level: Level
    red_flags: list[str]
    similarity: float

class Explanation(BaseModel):
    reasons: list[str]             # ordered: rule hits, lexicon hits, top SHAP, cost line
    shap_top: list[ShapItem]
    counterfactuals: list[Counterfactual]
    similar_cases: list[SimilarCase]
    conformal_set: list[str]       # e.g. ["2","3"] at 90% coverage
    agreement: str                 # "4 of 5 models: emergency"
    confidence_band: Literal["High", "Medium", "Low"]

class TriageResult(BaseModel):
    visit_id: str
    level: LevelOrAbstain
    department: str                # "" only when ABSTAIN
    red_flags: list[str]
    confidence: float | None
    vitals: CleanVitals
    gate: GateResult
    text: TextAnalysis
    rule_floor: RuleFloor
    model: ModelOutput
    decision: Decision
    explanation: Explanation | None
    latency_ms: float
    versions: dict[str, str]       # {"pipeline": "...", "config": "<hash>", "models": "<manifest_version>"}

class SimResult(BaseModel):
    policy: Literal["fcfs", "nexus"]
    n_patients: int
    emergency_wait_median_min: float
    emergency_wait_p90_min: float
    all_wait_p90_min: float
    wait_by_level_median_min: dict[str, float]
    timeline_sample: list[dict]    # for the replay animation: {visit_id, arrival_min, start_min, level}
