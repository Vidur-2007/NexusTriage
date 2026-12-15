# Nexus Triage: master build spec

Team Maximus Decimus Meridius, Zenith '26, problem HC-01 (OPD Triage Assistant).
Version 1.0, 15 Dec 2026. Every laptop reads this file first, then its own part spec.

| File | Who reads it |
|---|---|
| `00-MASTER-SPEC.md` (this file) | All four laptops, every session |
| `01-PART-A-SAFETY-CORE-SPEC.md` | Laptop A |
| `02-PART-B-ML-XAI-SPEC.md` | Laptop B |
| `03-PART-C-LANGUAGE-SIM-SPEC.md` | Laptop C |
| `04-PART-D-FRONTEND-SPEC.md` | Laptop D |
| `PROMPTS-LAPTOP-A.md` … `PROMPTS-LAPTOP-D.md` | One per laptop, pasted phase by phase |

---

## 1. What we are building, in one paragraph

Nexus Triage reads one OPD intake form (age, sex, pregnancy, arrival mode, five recorded vitals, a free-text complaint in English/Hinglish/Devanagari/Latin-script Telugu-Tamil-Bengali-Marathi, known conditions, medicines) and returns, in under one second, a triage level 1–5 or ABSTAIN ("send to nurse now"), one of 13 departments, the RF_ red-flag codes it found, and an explanation a nurse can check in five seconds. The pack's labels were made by applying `triage_primer.md`'s rules to a hidden true patient state. So the system rebuilds that state (clean the vitals, read the complaint, apply the primer's rules in code), uses an ensemble of ML models only for what the rules can't see, and lets an expected-cost calculator built from `evaluate.py`'s own constants pick the final answer. A hard rule floor sits above the models: no model can ever make a case less urgent than a rule says it is. The nurse can always escalate.

The claim we defend in front of judges: **a triage assistant should be built around the scorer's cost of a missed emergency, with rules the nurse can read on top and models underneath, and it should say "send to nurse now" when sending to the nurse is the cheapest safe choice.**

## 2. How we win: rubric → features

Source: pack `README.md` ("How judges use the score") and the prototype building guidelines.

| Criterion | Weight | What earns it in Nexus Triage |
|---|---|---|
| Problem framing & assumptions | 20% | Labels are rule-generated, so we rebuild the hidden state; cost table from `evaluate.py`; arrival mode as a signal; ABSTAIN as a policy with a nurse-load number; limits written down |
| Technical soundness | 25% | Typed modular pipeline, config over code, rule floor invariant tested with Hypothesis, LightGBM+CatBoost ensemble with learned weights on a time holdout, isotonic calibration, conformal sets, one-command reproducibility, CI |
| Hidden-split score | 20% | Unassessable gate (exact), four missing primer rules, 30-code multilingual lexicon with context rules, ensemble P(emergency), expected-cost decision with ABSTAIN. Target ≥ 0.60 on the 23–29 Aug holdout (baseline 0.4645 on train) |
| Real-world usability | 15% | One-screen nurse console, keyboard-first, result < 1 s, Accept / Escalate / Override / Re-measure, live queue, wait-time simulation, mobile layout |
| Responsibility | 15% | Clinician-assisting framing, human-in-the-loop on every result, ABSTAIN path, "no invented reasons", fairness breakdown, model card, tamper-evident audit log, synthetic-data notice |
| Demo & communication | 5% | Award-style landing page that tells the story in 60 s, then the console; **the two mandatory demo items** below |

**Mandatory demo items (README, "Your demo must show"):**
1. The hard-coded escalation rules for critical vitals (primer Section 8). → `/rules` page + rule banner on every console result.
2. Emergency recall. → First number on `/safety`, also on the landing page and the console footer.

**Guideline criteria (prototype building guidelines PDF):** preliminary AI-agent review of code quality and functionality; adherence to the problem statement; use of every provided file; how smoothly on-site surprise requirements are integrated; prototype quality and Q&A. Sections 9 and 10 below are written for these.

## 3. The data pack (do not commit it)

The pack lives on the team laptop at:
`C:\Users\Administrator\OneDrive\Desktop\VIDUR\MLRIT_Hackathon_Zenith26\H1_OPD_Triage_Assistant\`
Copy it to every laptop. In the repo it goes in `FULL_CODE/data/` (gitignored). Code reads paths from `config/paths.yaml`, never hard-coded.

| Pack file | Rows | Used by | How |
|---|---|---|---|
| `data/intake_train.csv` | 21,455 | B, C, A | Training (3–22 Aug), holdout (23–29 Aug), lexicon mining, gate tests |
| `data/train_labels.csv` | 21,455 | B, A, C | Targets; gate reproduces `assessable` exactly |
| `data/intake_test.csv` | 8,872 | A | Final `submission/H1_predictions.csv` |
| `data/arrival_log.csv` | 30,327 | C, D | Queue simulation (FCFS vs Nexus), live queue replay |
| `data/triage_primer.md` | – | A, C | Rule thresholds (Sec 3), red-flag definitions (Sec 4), departments (Sec 5), unassessable (Sec 7), escalation layer (Sec 8) |
| `data/red_flag_codes.csv` | 30 | C, A | Allowed codes; lexicon has one entry list per code; validator |
| `data/departments.csv` | 13 | A, C | Allowed departments; routing; validator |
| `evaluate.py` | – | A, B | Copied unchanged to `FULL_CODE/backend/tools/evaluate_official.py`; every score we quote comes from it |
| `baseline/baseline.py` | – | A, B | Reference row in the score ladder; A ports its `clean_vitals`/`vitals_level` ideas and adds the 4 missing rules |
| `sample_submission.csv` | 8,872 | A | Format check only |
| `README.md` | – | all | Rename to `PACK_README.md` if kept; our own README replaces it |

Facts every part must respect (from the deep read of the pack, 14 Dec):
- Columns: `visit_id, arrival_ts, age_years, age_months, sex, pregnant, arrival_mode, bp_systolic, bp_diastolic, pulse_bpm, temp_c, spo2_pct, chief_complaint, known_conditions, current_medications`. `age_months` only under 2 years; age in years = months/12 when present.
- Labels: `visit_id, triage_level, department, true_emergency, red_flags, assessable`. L1 89, L2 766, L3 3,959, L4 9,677, L5 6,964. 413 unassessable.
- `assessable == 0` exactly when the lowercased stripped complaint is one of 20 junk strings AND ≤ 1 vital is usable (BP pair 20–260, pulse 25–250, temp 30–45 °C or 86–113 °F, SpO2 50–100).
- No walk-in is ever L1. Emergency rate: ambulance-referred 30%, brought by family 16%, walk-in 1.9%.
- Every L1/L2 is `Emergency/Casualty` (855/855). No L3–5 row has a red flag.
- Only 7.7% of test complaints appear word for word in train. A lookup table fails; models must generalise.
- Submission columns: `visit_id, triage_level, department, red_flags, confidence`. Department blank only on ABSTAIN. Flags `;`-separated. Confidence 0–1 or blank, not scored.
- Scoring: missed emergency 20; under-triage 2/level; over-triage 1/level capped at 4; ABSTAIN 0 on unassessable or true emergency, 1.5 otherwise. Primary = 0.6·safety + 0.2·recall + 0.1·dept acc (non-abstained, assessable) + 0.1·flag micro-F1 (all rows, including ABSTAIN rows).

Validation split (fixed for everyone): **train = arrival 2026-08-03 … 2026-08-22, holdout = 2026-08-23 … 2026-08-29.** Final models retrain on all of August. Every number we quote is from `evaluate_official.py` on the holdout unless it says otherwise.

## 4. Architecture

```
IntakeRecord
   │
   ├─(A) vitals.clean_vitals ──► CleanVitals (ok / recovered / implausible / missing, with notes)
   ├─(A) gate.check_assessable ─► GateResult  ── unassessable? ──► ABSTAIN (flags still emitted)
   ├─(C) text.analyse ─────────► TextAnalysis (normalised text, language, context flags,
   │                              lexicon flag hits with spans, level-1 signs, fever days,
   │                              resource estimate, complaint category, dept hint)
   ├─(A) rules.rule_floor ─────► RuleFloor (max allowed level, every RuleHit with reason)
   ├─(B) ml.predict ───────────► ModelOutput (calibrated P(emergency), P(3/4/5 | not E),
   │                              department probs, flag probs, per-model votes)
   ├─(A) decide.choose ────────► Decision (expected cost of L1..L5 and ABSTAIN, choice)
   ├─(A) departments.route ────► department
   ├─(A) flags.merge ──────────► final red_flags
   └─(B) explain.explain ──────► Explanation (rule trace, lexicon evidence, merged SHAP,
                                   model votes, cost chart, counterfactuals, similar cases,
                                   conformal set)
           │
     (A) pipeline.triage ──► TriageResult ──► (A) FastAPI ──► (D) React app
                                          └─► (A) output.write_submission ──► CSV + validator
(C) sim.simulate(arrival_log, predictions) ──► SimResult ──► (A) API ──► (D) queue page
```

Stack (all free and open source; the scored pipeline runs offline on a laptop CPU):
- Backend: Python 3.12, FastAPI, Pydantic v2 + pydantic-settings, PyYAML, SQLAlchemy 2 + SQLite (WAL), uvicorn.
- ML: pandas, numpy, scikit-learn, LightGBM, CatBoost, XGBoost, SHAP, MAPIE, interpret (EBM), sentence-transformers (`intfloat/multilingual-e5-small`, optional, off by default), joblib, scipy.
- Text: indic-transliteration, rapidfuzz, jellyfish. Simulation: SimPy.
- Quality: pytest, Hypothesis, ruff, mypy, pre-commit, GitHub Actions.
- Frontend: React 19 + TypeScript + Vite, Tailwind CSS v4, Motion for React (`motion`), Three.js + React Three Fiber + drei + postprocessing, Lenis, React Router, TanStack Query, Zustand, Recharts, React Flow (`@xyflow/react`), shadcn/ui (Radix), lucide-react, cmdk, MSW (mocks), Vitest, Playwright. Fonts via Fontsource (OFL). No GSAP (its licence is free but not open source).
- Optional LLM layer (Wave 3, off by default, outside the decision path): Groq / Gemini free tiers, Ollama local fallback. Only translates reason lines and answers nurse Q&A over the primer.

## 5. Repository layout and ownership

One GitHub repo, e.g. `nexus-triage` (private), owned by Vidur's account, the other three GitHub accounts added as collaborators.

```
nexus-triage/
├── README.md                         A   (our README; rule 12 contents)
├── LICENSE                           A   (MIT)
├── .gitignore                        A
├── .github/workflows/ci.yml          A   (excluded from the zip by the packager)
├── submission/H1_predictions.csv     A   (committed)
└── FULL_CODE/
    ├── CLAUDE.md                     A   (points Claude Code at docs/specs; short)
    ├── docs/
    │   ├── specs/                    A   (these 9 files, copied in Phase 0)
    │   ├── progress/part-{a,b,c,d}.md  each part owns its own file
    │   ├── api/openapi.json          A   (exported)
    │   ├── api/examples/*.json       A   (example payloads; D's mocks are built from them)
    │   ├── model-card.md             B
    │   ├── limitations.md            A
    │   └── demo-script.md            A
    ├── data/                         gitignored, pack copied here
    ├── models/                       gitignored, B writes here (manifest.yaml is committed: see Part B)
    ├── results/                      committed: score.json per run + ladder.csv
    ├── docker-compose.yml            A
    ├── backend/
    │   ├── pyproject.toml            A   (deps; B and C request additions via contract PR)
    │   ├── requirements.txt          A   (pinned, generated)
    │   ├── config/
    │   │   ├── paths.yaml costs.yaml vitals.yaml rules.yaml departments.yaml policy.yaml   A
    │   │   ├── models.yaml                                                              B
    │   │   ├── lexicon/RF_*.yaml (30 files) text/*.yaml sim.yaml llm.yaml               C
    │   ├── nexus/
    │   │   ├── __init__.py __main__.py cli.py                  A
    │   │   ├── contracts.py                                    SHARED (contract PRs only)
    │   │   ├── config.py                                       A
    │   │   ├── vitals.py gate.py rules.py decide.py departments.py flags.py output.py pipeline.py   A
    │   │   ├── api/  db/  audit.py                             A
    │   │   ├── text/   sim/   llm/                             C
    │   │   ├── ml/     explain/                                B
    │   │   └── stubs.py                                        A (Phase 0 only; deleted at integration)
    │   ├── reports/                                            B and C (JSON reports the dashboard reads)
    │   ├── tests/
    │   │   ├── core/                                           A
    │   │   ├── ml/                                             B
    │   │   ├── text/  sim/                                     C
    │   │   └── conftest.py                                     A
    │   └── tools/evaluate_official.py  baseline_official.py    A (unchanged copies)
    └── web/                                                    D (everything)
```

**Ownership rule.** A branch edits only the files its part owns. Shared files (`contracts.py`, `pyproject.toml` dependencies, `config/paths.yaml`) change only through a small "contract PR" to `main` that the owner (A) merges within the hour; the other branches then run `git merge main`. Because no two branches touch the same file, the final merges are conflict-free.

## 6. Branches and the merge plan

| Laptop | Part | Branch | GitHub account |
|---|---|---|---|
| A | Safety core, rules, decision, API, packaging, integration | `part-a/safety-core` | account 1 (repo owner) |
| B | ML ensemble, calibration, XAI | `part-b/ml-xai` | account 2 |
| C | Language understanding, lexicon, queue simulation, optional LLM | `part-c/language-sim` | account 3 |
| D | React frontend, motion UI, 3D | `part-d/frontend` | account 4 |

How isolation works without waiting:
1. **Phase 0 (Laptop A, ~30 min):** A creates the repo, the folder tree, `contracts.py` (Section 7, verbatim), `config/*.yaml` defaults, and **working stubs** for every public function of B and C in their own module files. `python -m nexus run --split holdout` already produces a valid CSV from day zero. A pushes `main`, protects it (PR + green CI required), and creates the four branches.
2. Meanwhile, B, C and D install toolchains and read the specs. D can scaffold `web/` immediately because it codes against the example JSON in Section 8, served by MSW mocks, not against a running backend.
3. Each laptop works only on its branch, replacing its own stubs with real code. Each branch runs end-to-end on its own at all times (the other parts are stubs or whatever is already on `main`).
4. **Pull from main often:** when any part merges, the others run `git merge main` the same hour. Nothing else is shared.
5. **Merge order when each part is complete:** A → C → B → D. A first (pipeline, API, packaging). C second (lexicon features change what B trains on). B third: after C's merge, B retrains on real text features, then opens its PR. D last: switches `VITE_USE_MOCKS=false` and runs Playwright against the real API.
6. Each merge is a PR into `main`. CI must be green: ruff, mypy, pytest, `nexus run --split holdout --check-format`, web build + Vitest. Squash-merge is fine. The PR description lists holdout score before/after.
7. After all four merge, Laptop A runs the integration phase on `main` (stubs deleted, final retrain on all of August, `submission/H1_predictions.csv`, packaging, dry run). On site, short-lived branches `onsite/<feature>` merged the same hour.

## 7. Shared contracts (`FULL_CODE/backend/nexus/contracts.py`)

A writes this file in Phase 0 exactly as below. Field names are the API's JSON keys too, so the frontend types mirror them 1:1.

```python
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
```

Public functions, one per module, with these exact signatures:

| Owner | Function | Returns |
|---|---|---|
| A | `nexus.vitals.clean_vitals(rec: IntakeRecord, cfg: Settings) -> CleanVitals` | |
| A | `nexus.gate.check_assessable(rec, vitals, text, cfg) -> GateResult` | |
| C | `nexus.text.analyse(rec: IntakeRecord, cfg: Settings) -> TextAnalysis` | |
| A | `nexus.rules.rule_floor(rec, vitals, text, cfg) -> RuleFloor` | |
| B | `nexus.ml.predict(rec, vitals, text, floor) -> ModelOutput` and `nexus.ml.predict_frame(df) -> list[ModelOutput]` (batch) | |
| A | `nexus.decide.choose(floor, model, gate, cfg) -> Decision` | |
| A | `nexus.departments.route(rec, text, model, level, cfg) -> str` | |
| A | `nexus.flags.merge(text, model, vitals, level, cfg) -> list[str]` | |
| B | `nexus.explain.explain(result: TriageResult, rerun: Callable[[IntakeRecord], TriageResult]) -> Explanation` | |
| A | `nexus.pipeline.triage(rec, *, explain: bool = True) -> TriageResult` and `triage_frame(df) -> list[TriageResult]` | |
| C | `nexus.sim.simulate(arrival_log: pd.DataFrame, levels: dict[str, str], cfg) -> SimResult` | |

**Stub behaviour (Phase 0, so every branch runs end-to-end):**
- `text.analyse`: lowercase/strip, `is_junk` from the 20 strings, empty flags, `context.age_band` from age, everything else empty/None.
- `ml.predict`: `p_emergency` = 0.019 walk-in / 0.16 family / 0.30 ambulance; P(3/4/5 | not E) = 0.192 / 0.470 / 0.338 (train priors); dept = General Medicine 1.0; `blend_method="stub"`.
- `explain.explain`: reasons from rule hits only; other lists empty.
- `sim.simulate`: FCFS only, read from `fcfs_consult_start_ts`.

## 8. API contract (FastAPI, prefix `/api`, port 8000)

| Method | Path | Body → Response | Notes |
|---|---|---|---|
| GET | `/api/health` | → `{status, versions, models_loaded, llm_enabled}` | |
| POST | `/api/triage` | `IntakeRecord` (visit_id/arrival_ts optional; server fills) → `TriageResult` | p95 < 300 ms with explanation |
| POST | `/api/triage/batch` | CSV upload (`multipart/form-data`, pack columns) → `{rows, download_url, summary}` | Surprise-proof: any new CSV |
| POST | `/api/whatif` | `{record, changes: {field: value}}` → `TriageResult` | Console sliders |
| GET | `/api/rules` | → `[{rule_id, step, description, condition, max_level, primer_ref, hits_on_holdout}]` | Mandatory demo |
| POST | `/api/rules/test` | `{age_years, age_months?, pregnant?, bp_systolic?, bp_diastolic?, pulse_bpm?, temp_c?, spo2_pct?}` → `{vitals: CleanVitals, floor: RuleFloor}` | "Test it" box |
| GET | `/api/metrics` | → `{score: <score.json>, ladder: [...], fairness: {...}, latency: {...}, abstain_rate, calibration: {...}}` | Safety dashboard |
| GET | `/api/models` | → manifest (models, weights, blend method, holdout metrics) | Lab page |
| GET | `/api/model-card` | → markdown string | |
| GET | `/api/queue` | → `[{visit_id, level, department, red_flags, arrival_ts, waited_min, status}]` | Live queue |
| POST | `/api/queue/{visit_id}/action` | `{action: "accept"|"escalate"|"override"|"remeasure", new_level?, reason}` → queue item | Writes audit log; override can only go up unless `reason` given and role = doctor |
| WS | `/api/queue/stream` | server → client events `{type: "upsert"|"remove", item}` | |
| POST | `/api/queue/replay` | `{date: "2026-08-25", speed: 60}` → starts replaying arrival_log into the queue | Demo |
| GET | `/api/simulation?date=…` | → `{fcfs: SimResult, nexus: SimResult}` | |
| GET | `/api/demo-cases` | → `[{id, title, record: IntakeRecord, expected}]` | 8 cases, Section 12 |
| GET | `/api/config` | → effective config (costs, policy, thresholds) + hash | Shows "config-driven" live |
| POST | `/api/config/reload` | → new hash | Hot-reload after a YAML edit (surprise rounds) |
| GET | `/api/audit?limit=` | → audit entries with hash chain | |

Example `TriageResult` (D builds MSW mocks from this; A saves it to `docs/api/examples/triage_chest_pain.json`):

```json
{
  "visit_id": "OPD-4SS70U83",
  "level": 2,
  "department": "Emergency/Casualty",
  "red_flags": ["RF_CHEST_PAIN_CARDIAC"],
  "confidence": 0.91,
  "vitals": {"readings": {
    "bp_systolic": {"name": "bp_systolic", "raw": 160, "value": 160, "state": "ok", "note": ""},
    "bp_diastolic": {"name": "bp_diastolic", "raw": 104, "value": 104, "state": "ok", "note": ""},
    "pulse_bpm": {"name": "pulse_bpm", "raw": 88, "value": 88, "state": "ok", "note": ""},
    "temp_c": {"name": "temp_c", "raw": 36.9, "value": 36.9, "state": "ok", "note": ""},
    "spo2_pct": {"name": "spo2_pct", "raw": 97, "value": 97, "state": "ok", "note": ""}},
    "usable_count": 4, "escalate_on_doubt": []},
  "gate": {"assessable": true, "reason": "complaint has clinical content"},
  "text": {"original": "mujhe subah se pet mein gas hai, thanda pasina aa raha hai, chakkar aa rahe hain",
    "normalised": "mujhe subah se pet mein gas hai thanda pasina aa raha hai chakkar aa rahe hain",
    "language": "hinglish", "is_junk": false,
    "context": {"diabetic": true, "on_insulin_or_sulfonylurea": true, "hypertensive": true, "asthma_copd": false,
      "on_chemotherapy": false, "pregnant": false, "postpartum": false, "heat_exposure": false, "age_band": ">=16y"},
    "flags": [{"code": "RF_CHEST_PAIN_CARDIAC", "source": "lexicon", "phrase": "pet mein gas hai, thanda pasina",
      "span": [15, 46], "context_rule": "cardiac equivalent: gas + sweating in a diabetic aged 66", "score": 1.0}],
    "candidate_flags": [], "level1_signs": [], "negated": [], "fever_days": null,
    "complaint_category": "medical", "specialty_locked": false, "dept_hint": "General Medicine",
    "resource_estimate": 2, "resource_evidence": ["ECG", "lab"]},
  "rule_floor": {"max_allowed_level": 2, "level1_fired": false, "hits": [
    {"rule_id": "B.RED_FLAG", "max_level": 2, "reason": "Red flag RF_CHEST_PAIN_CARDIAC → at least Level 2",
     "primer_ref": "Primer 3B / 4", "inputs": {"code": "RF_CHEST_PAIN_CARDIAC"}}]},
  "model": {"p_emergency": 0.88, "p_level_given_non_emergency": {"3": 0.55, "4": 0.35, "5": 0.10},
    "dept_probs": {"General Medicine": 0.71, "Cardiology": 0.12},
    "flag_probs": {"RF_CHEST_PAIN_CARDIAC": 0.84},
    "votes": [{"model": "lightgbm", "p_emergency": 0.86, "weight": 0.55},
              {"model": "catboost", "p_emergency": 0.90, "weight": 0.45},
              {"model": "logreg", "p_emergency": 0.71, "weight": 0.0}],
    "blend_method": "weighted_average", "manifest_version": "2026-12-16T10:00Z-a1b2c3"},
  "decision": {"level": 2, "expected_costs": {"1": 0.19, "2": 0.19}, "allowed_options": ["1", "2"],
    "reason": "Rule floor allows Level 2 at most; Level 2 chosen"},
  "explanation": {
    "reasons": ["Red flag RF_CHEST_PAIN_CARDIAC → at least Level 2 (primer 3B)",
                "Words 'pet mein gas' + 'thanda pasina' in a 66-year-old diabetic = cardiac equivalent",
                "Model: 'pasina' +0.9, diabetic on glimepiride +0.6, age 66 +0.4"],
    "shap_top": [{"feature": "word: 'pasina'", "value": 0.92, "span": [40, 46]},
                 {"feature": "on sugar tablets", "value": 0.61, "span": null},
                 {"feature": "age 66", "value": 0.41, "span": null}],
    "counterfactuals": [{"change": "remove 'thanda pasina'", "new_level": 4, "note": "flag no longer fires"}],
    "similar_cases": [{"visit_id": "OPD-ZYRWV2QT", "complaint": "8 ghante se ghabrahat … seene mein jalan",
                       "level": 2, "red_flags": ["RF_CHEST_PAIN_CARDIAC"], "similarity": 0.81}],
    "conformal_set": ["2"], "agreement": "3 of 3 models: emergency", "confidence_band": "High"},
  "latency_ms": 41.7,
  "versions": {"pipeline": "1.0.0", "config": "9f1c2e", "models": "2026-12-16T10:00Z-a1b2c3"}
}
```

A also saves examples for an ABSTAIN case (`OPD-K0VZAJJD`, complaint "OPD", no vitals), a rule-L1 case (`OPD-NQZ6G5N3`), and a °F conversion case (`OPD-JTJBNK4A`) by end of Phase 1.

## 9. Config over code (built for the surprise rounds)

Everything a judge might change lives in YAML under `backend/config/`, loaded into typed Pydantic settings, hashed, and hot-reloadable via `POST /api/config/reload`.

| File | Owner | Holds |
|---|---|---|
| `paths.yaml` | A | data dir, models dir, results dir |
| `costs.yaml` | A | the 8 constants from `evaluate.py` (missed 20, under 2, over 1, cap 4, abstain 1.5, abstain_ok 0, reference 4, weights) |
| `vitals.yaml` | A | plausible ranges, °F window, decimal-slip rules, swap rule |
| `rules.yaml` | A | every primer rule as data: id, step, vital, op, threshold, age range, pregnancy condition, max_level, reason template, primer_ref |
| `departments.yaml` | A | 13 departments, paediatric age cut-off (12), specialty-locked categories, L1/2 → Emergency/Casualty |
| `policy.yaml` | A | abstain allowed only when floor ≥ 3, drop flags when final level ≥ 3 (toggle), LLM_ENABLED=false, demo role names |
| `models.yaml` | B | model zoo on/off, blend method, calibration, thresholds per flag, conformal alpha |
| `lexicon/RF_*.yaml` | C | phrases per code per language + context rule parameters |
| `text/*.yaml` | C | junk strings, shorthand, condition/medicine map, negation cues, complaint categories, resource table |
| `sim.yaml` | C | doctors = 2, start 08:00, priority order, ABSTAIN handling |

**Surprise playbook** (first hour on site: map each new requirement to a row, change, re-run `nexus run --split holdout`, commit with the score):

| Likely surprise | Change |
|---|---|
| New cost weights / missed-emergency penalty changes | `costs.yaml` → reload → decision changes automatically (expected cost is computed from the cost matrix, not a hand-written table) |
| A new vital (e.g. respiratory rate) or a changed threshold | add field to `IntakeRecord` (contract PR) + rows in `vitals.yaml`/`rules.yaml`; rules page renders it with no frontend change |
| A new red-flag code or a new language | new `lexicon/RF_NEW.yaml`; add to code list; retrain flag model |
| New department | `departments.yaml` + retrain dept model |
| "Show it on mobile" / "add Telugu UI" | D's responsive layout and i18n JSON files already exist |
| "Process this new CSV live" | `/batch` page + `POST /api/triage/batch` |
| "Doctors are 3 now" / "different OPD hours" | `sim.yaml` |
| "Explain why not Level 3" | cost chart and counterfactuals already answer it |
| "Work offline / no internet" | already the default; LLM layer off |
| "Nurse override must need a reason" | `policy.yaml` flag; audit log already stores reasons |

## 10. Quality bar (the AI code-review agent reads this code)

- Every module: one public function, full type hints, a docstring with inputs/outputs and the primer section it implements. No function over ~60 lines. No print in library code (use `logging`).
- `ruff check` and `ruff format` clean; `mypy --strict` clean on `nexus/` (tests may relax).
- `pytest` from `FULL_CODE/backend` runs everything in < 3 minutes with no network. Tests for B's models use a tiny fixture model if `models/` is missing.
- Required tests (owners in part specs): one per primer rule including the four the baseline misses; vital cleaning cases; gate reproduces `assessable` on all 21,455 rows; Hypothesis invariant "final level is never less urgent than the rule floor"; output passes `evaluate_official.py` format checks; API smoke tests; lexicon precision on train per code; ensemble manifest add/remove needs no code change; SHAP additivity; counterfactual never below floor; simulation FCFS reproduces `fcfs_consult_start_ts`; web unit tests and one Playwright flow.
- Reproducibility: `python -m nexus train` → `python -m nexus run --input data/intake_test.csv --out ../../submission/H1_predictions.csv`. Fixed seeds (42). Pinned `requirements.txt` and `package-lock.json`. Works on Windows (no `make` dependency; a `tasks.py` or the CLI covers everything).
- Commits: small, imperative messages, prefixed with the part (`A: add PALS hypotension rule`). Never commit `data/`, `models/*.joblib`, `.env`.
- Security: no secrets in code; `.env.example` only; CORS restricted to the web origin; input validation via Pydantic; file upload size limit.

## 11. Timeline (IST)

| When | Laptop A | Laptop B | Laptop C | Laptop D |
|---|---|---|---|---|
| 15 Dec 17:00–17:45 | Phase 0: repo, contracts, stubs, CI | install, read specs | install, read specs | Phase 0: web scaffold on mocks |
| 15 Dec 18:00–23:30 | Phase 1: vitals, gate, rules, decide, CLI, first valid holdout score | Phase 1: data loader, time split, feature matrix, LGBM+CatBoost emergency | Phase 1: normaliser, junk list, context map, 30-code lexicon v1 | Phase 1: design system, layout, page transitions, console |
| 16 Dec 08:00–13:00 | Phase 2: API, DB, audit, departments, flags merge | Phase 2: severity/dept/flag models, calibration, blend search | Phase 2: context rules, negation, fever days, level-1 signs, resources | Phase 2: landing 3D + scroll story, rules page, safety dashboard |
| 16 Dec 13:00–18:00 | Phase 3: score ladder, packaging, docs | Phase 3: XAI (SHAP merge, counterfactual, kNN, conformal, surrogate, EBM, model card) | Phase 3: queue simulation, replay, fairness by language, optional LLM | Phase 3: queue page, lab page, batch, model card, mobile |
| 16 Dec 18:00–21:00 | Phase 4: PR A merged | Phase 4: retrain after C, PR B merged | Phase 4: PR C merged | Phase 4: real API, Playwright, PR D merged |
| 16 Dec 21:00–24:00 | Phase 5: integration on main, final retrain, submission, zip, dry run (all four watch) | Phase 5 support | Phase 5 support | Phase 5 support |
| 18–19 Dec on site | Phase 6: surprise mapping, re-runs, rehearsal | Phase 6 | Phase 6 | Phase 6 |

If a laptop falls behind, cut from its Wave 3 list first (part specs mark waves). Never cut tests for the rule floor or the format validator.

## 12. Demo script (judges see this; ~5 minutes)

All cases are real rows from `intake_train.csv` (synthetic data, safe to show). A seeds them in `/api/demo-cases`.

| # | Visit | What it shows | Expected |
|---|---|---|---|
| 1 | OPD-NQZ6G5N3 (bee sting, BP 66/40, SpO2 87) | Rule-L1 banner, hard-coded escalation | L1, Emergency/Casualty, RF_ANAPHYLAXIS |
| 2 | OPD-4SS70U83 ("pet mein gas, thanda pasina", diabetic, 66) | Atypical chest pain caught by lexicon + model, SHAP highlights | L2, RF_CHEST_PAIN_CARDIAC |
| 3 | OPD-V8J0EPC7 (2-month-old, fever, not drinking, pulse 181) | Infant rules the baseline misses | L2, RF_CHILD_DANGER_SIGNS, RF_HIGH_FEVER_INFANT |
| 4 | OPD-Q8K71VHX ("paamu karichindi", Telugu in Latin script) | Multilingual lexicon | L2, RF_SNAKEBITE |
| 5 | OPD-209AAQYY (snakebite, SpO2 999) | Vital cleaning: 999 → implausible, nurse asked to re-measure | L2 |
| 6 | OPD-JTJBNK4A (temp 102.7) | °F → 39.3 °C, amber → L3, counterfactual | L3 |
| 7 | OPD-K0VZAJJD ("OPD", no vitals) | Unassessable → ABSTAIN red card | ABSTAIN |
| 8 | OPD-SBTCTQO1 ("aankh aayii hai") | Mild case → L5 Ophthalmology, cost chart shows why | L5 |

Then: `/rules` (test SpO2 88 live), `/safety` (recall first, missed list, fairness), `/queue` (replay 25 Aug, FCFS vs Nexus emergency wait), live config change (set missed-emergency cost to 30 → reload → ABSTAIN rate changes on the dashboard).

## 13. Definition of done (whole product)

- `submission/H1_predictions.csv` passes `evaluate_official.py` format checks, 8,872 rows.
- Holdout primary score, recall, cost breakdown and ladder are in `results/` and on `/safety`.
- All eight demo cases give the expected output.
- `pytest`, ruff, mypy, web build, Vitest and Playwright all green in CI.
- `teamID_H1.zip` built by `python -m nexus package --team-id <ID>` from a fresh clone: top level has only `README.md`, `submission/`, `FULL_CODE/`, `.gitignore`, `LICENSE`.
- README covers setup (Windows and Linux/macOS), data location, how to train, run, test, start the app, results, limits, and the clinician-assisting disclaimer.
- Two full demo rehearsals done, one on a laptop with Wi-Fi off.
