# Part A: safety core, decision, API, packaging (Laptop A)

Branch `part-a/safety-core`. Read `00-MASTER-SPEC.md` first; this file adds detail and does not repeat it.

You own the pieces that make the system safe and scorable: vital cleaning, the unassessable gate, the primer rule floor, the expected-cost decision, department routing, flag merging, the pipeline, the CLI, the FastAPI backend, SQLite, the audit log, the format validator, CI and packaging. You are also the integrator: you write Phase 0 for everyone and run the final merge.

## Files you own

```
README.md  LICENSE  .gitignore  .github/workflows/ci.yml  submission/
FULL_CODE/CLAUDE.md  FULL_CODE/docker-compose.yml  FULL_CODE/docs/{specs,api,limitations.md,demo-script.md,progress/part-a.md}
FULL_CODE/results/
FULL_CODE/backend/{pyproject.toml,requirements.txt,.env.example}
FULL_CODE/backend/config/{paths,costs,vitals,rules,departments,policy}.yaml
FULL_CODE/backend/nexus/{__init__,__main__,cli,config,contracts,vitals,gate,rules,decide,departments,flags,output,pipeline,audit,stubs}.py
FULL_CODE/backend/nexus/api/  FULL_CODE/backend/nexus/db/
FULL_CODE/backend/tests/core/  FULL_CODE/backend/tests/conftest.py
FULL_CODE/backend/tools/{evaluate_official.py,baseline_official.py}
```

## Phase 0: skeleton for everyone (first 30–45 minutes, push before anything else)

1. Create the repo, the tree in master spec Section 5, `.gitignore` (`FULL_CODE/data/`, `FULL_CODE/models/*` except `manifest.yaml`, `.env`, `.venv/`, `node_modules/`, `__pycache__/`, `dist/`, `*.joblib`, `*.cbm`; and make sure `submission/*.csv` and `results/**` are NOT ignored).
2. `pyproject.toml` with every backend dependency listed in master Section 4 (so B and C rarely need a contract PR), Python ≥ 3.12, ruff + mypy config. Generate `requirements.txt` with pinned versions after install.
3. `contracts.py` verbatim from master Section 7.
4. `config.py`: `Settings` (pydantic-settings) that loads all YAML under `config/`, exposes typed sections, and computes a short SHA-256 `config_hash`. `get_settings()` cached; `reload_settings()` clears the cache.
5. Stubs: create `nexus/text/__init__.py`, `nexus/ml/__init__.py`, `nexus/explain/__init__.py`, `nexus/sim/__init__.py`, each exporting its public function with the stub behaviour in master Section 7. Put a module docstring `"""STUB owned by Part X. Replace on branch part-x/..."""`. These four packages then belong to B/C; you never touch them again.
6. Copy `evaluate.py` and `baseline/baseline.py` unchanged into `tools/`.
7. Minimal CLI (`python -m nexus run --split holdout|all-train|test --input ... --out ...`), the pipeline calling all stages, and the validator, so the stub pipeline writes a valid CSV and gets a score.
8. CI workflow: Python 3.12 job (ruff, mypy, pytest; data-dependent tests skip when `FULL_CODE/data/` is absent, using a 200-row synthetic fixture generated in `conftest.py`), Node job (`npm ci && npm run build && npm test` in `web/`, skipped if `web/package.json` doesn't exist yet).
9. Copy the 9 spec/prompt files into `FULL_CODE/docs/specs/`. Write `FULL_CODE/CLAUDE.md` (≤ 40 lines): project one-liner, "read docs/specs/00-MASTER-SPEC.md and your part spec before coding", ownership rule, commands (setup, test, run), "never edit files owned by another part".
10. Push `main`, then create the 4 branches from it, add collaborators, protect `main` (require PR + CI).

## Module specs

### `vitals.py` — `clean_vitals(rec, cfg) -> CleanVitals`

All numbers from `config/vitals.yaml`. Each reading gets a state and a human note.

| Input pattern | Action | State |
|---|---|---|
| value blank | – | missing |
| BP 0/0, or either BP value 0/blank | both BP missing | missing |
| systolic < diastolic (both present) | swap | recovered ("swapped 70/120 → 120/70") |
| BP outside 20–260 | – | implausible |
| temp 86–113 | (t−32)·5/9 | recovered ("101.3 read as °F → 38.5 °C") |
| temp 3.0–4.6 | ×10 | recovered (decimal slip) |
| temp 300–460 | ÷10 | recovered |
| temp otherwise outside 30–45 | – | implausible |
| pulse < 25 or > 250 | – | implausible (do not guess 722 → 72) |
| SpO2 > 100 or < 50 | – | implausible |
| otherwise | – | ok |

`usable_count` = number of usable vitals by primer Section 7 (BP pair counts as one; recovered counts as usable; implausible and missing don't). `escalate_on_doubt`: list implausible readings whose only sensible reading is critical (e.g. SpO2 entered as 8.8 → 88). Keep this list short and explicit in YAML; the UI turns each into a "Re-measure" prompt.

### `gate.py` — `check_assessable(rec, vitals, text, cfg) -> GateResult`

`assessable = not (text.is_junk and vitals.usable_count <= 1)`. Test: on all 21,455 training rows this reproduces `train_labels.assessable` with zero mismatches (the stub `text.analyse` already carries the full 20-string junk list, copied from master Section 3, so the test passes before C merges).

### `rules.py` — `rule_floor(rec, vitals, text, cfg) -> RuleFloor`

Rules are data in `rules.yaml`; the engine is generic. Schema per rule:

```yaml
- id: A.SPO2_LT_85
  step: A                       # A = Level 1, B = Level 2, C = amber Level 3, D = Level 4 floor
  max_level: 1
  vital: spo2_pct               # or "text_sign", "red_flag", "age_only"
  op: "<"                       # <, <=, >, >=, between, in
  value: 85
  age_min: null                 # years, inclusive; months converted
  age_max: null                 # years, exclusive
  pregnant: null                # true → only pregnant == Y
  reason: "SpO2 {value} < 85 → Level 1"
  primer_ref: "Primer 3A"
```

The rule set must cover all of primer Section 3:
- **Step A (L1):** SpO2 < 85; SpO2 < 90 AND text sign "resp distress" (RF_RESP_DISTRESS present); systolic < 80 at age ≥ 10; **PALS hypotension under 10** (< 60 under 1 month, < 70 for 1–12 months, < 70 + 2·age for 1 to < 10 years); **HR < 60 under 8 years**; any `text.level1_signs` entry (unresponsive, convulsing now, gasping/blue, shock, massive bleeding, severe anaphylaxis, needs life-saving drug now).
- **Step B (L2):** any red flag in `text.flags` (lexicon, after context rules) or vital-derived flag; SpO2 < 92; temp ≤ 35.0; HR bands by age (<3 m > 180; 3 m–<3 y > 160; 3–<8 y > 140; 8–<16 y > 120 or ≤ 40; ≥ 16 y ≥ 131 or ≤ 40); systolic ≤ 90 at ≥ 10 y; systolic ≥ 220 at ≥ 16 y; pregnant Y systolic ≥ 160 or diastolic ≥ 110; **infant < 3 months temp ≥ 38.0 (also emits RF_HIGH_FEVER_INFANT) or temp < 36.0**.
- **Step C (amber, max L3):** SpO2 92–93; temp ≥ 39.1 at age ≥ 3 months; HR 111–130 at ≥ 16 y; pregnant Y systolic 140–159 or diastolic 90–109.
- **Step D:** **infant < 3 months never Level 5** (max_level 4).

Rules use recorded, cleaned vitals (`ok` or `recovered`). Implausible values never fire a rule except via `escalate_on_doubt`, which fires `B.DOUBT_ESCALATE` (max L2) only when `policy.yaml: escalate_on_doubt: true` (default true for the UI, tuned for the batch run on the holdout; record both scores).

Each fired rule yields a `RuleHit` with the reason filled from the template with real values. `max_allowed_level` = min over hits (5 if none). `level1_fired` = any step-A hit.

`GET /api/rules` serialises this YAML plus `hits_on_holdout` (count of holdout rows each rule fires on).

### `decide.py` — `choose(floor, model, gate, cfg) -> Decision`

1. If `gate.assessable` is false → `ABSTAIN`, reason "Cannot assess: no usable complaint and ≤ 1 usable vital".
2. If `floor.level1_fired` → Level 1. Else if `floor.max_allowed_level == 2` → Level 2. (Never ABSTAIN when a rule says emergency: the nurse and the demo need the level.)
3. Otherwise compute expected cost for every allowed option from the **cost matrix built from `costs.yaml`** (do not hand-code the table; build `cost(pred, truth_class)` by porting `evaluate.case_cost`), over truth classes E (L1/2), 3, 4, 5:
   - P(E) = `model.p_emergency`; P(t) = (1 − P(E)) · `p_level_given_non_emergency[t]`.
   - Options: Level 2, every level L with 3 ≤ L ≤ `max_allowed_level`, and ABSTAIN (cost 1.5·(1 − P(E))).
   - Level 1 is only chosen by step 2.
4. Pick the cheapest; ties go to the more urgent option. `reason` names the winner and the runner-up with costs.

Property tests (Hypothesis): for any probabilities and any floor, the chosen numeric level ≤ `max_allowed_level`; raising P(E) never makes the choice less urgent; with costs.yaml changed (e.g. missed = 30) the function still satisfies both.

### `departments.py` — `route(rec, text, model, level, cfg) -> str`

- Level 1/2 → `Emergency/Casualty`. ABSTAIN → `""`.
- Level 3–5: start from `argmax(model.dept_probs)` (never Emergency/Casualty). Override with `text.dept_hint` when `text.specialty_locked` (eye/ENT/dental/skin/injury/surgical at any age). Age < 12 with a medical category → Paediatrics. Infant < 3 months → Paediatrics. Pregnant Y with pregnancy-related or urinary complaint → Obstetrics & Gynaecology (when C's category is `obg`).
- Validate against `departments.csv` names.

### `flags.py` — `merge(text, model, vitals, level, cfg) -> list[str]`

Union of: lexicon flags (`text.flags`), vital flags (RF_HIGH_FEVER_INFANT from the rule engine), and model flags where `model.flag_probs[code] ≥ threshold[code]` (thresholds from B's `models.yaml`). If `policy.drop_flags_when_level_ge_3` and the final level is 3–5, return `[]` (labels never have flags on L3–5). Flags are kept on ABSTAIN rows. Sorted, unique, all in the 30-code list.

### `pipeline.py`

`triage(rec, *, explain=True)` runs the stages in the order of master Section 4, measures `latency_ms` with `time.perf_counter`, fills `versions`. `confidence`: P(E) for Level 1/2, the chosen level's joint probability for 3–5, `None` for ABSTAIN. `triage_frame(df)` does the batch path efficiently: calls `ml.predict_frame` once for all rows, skips explanations unless asked.

### `output.py`

`write_submission(results, path)` writes the 5 columns, `ABSTAIN` literal, `;`-joined flags, confidence rounded to 4 dp. `validate_submission(path, intake_path)` repeats every check in `evaluate_official.load_submission` (columns, one row per visit_id, allowed levels, departments case-insensitive, flags in list, confidence 0–1, department blank only on ABSTAIN) and returns a list of problems. The CLI refuses to report a score if the list isn't empty.

### `cli.py` (`python -m nexus <command>`)

| Command | Does |
|---|---|
| `run --split holdout` | triage 23–29 Aug rows, write `results/<run_id>/predictions.csv`, run `evaluate_official.py` against the matching labels subset, save `score.json`, append to `results/ladder.csv` (run_id, git sha, config hash, manifest version, primary, recall, safety, dept acc, flag F1, abstain rate, notes) |
| `run --split all-train` | same on all 21,455 rows (in-sample, for reference only) |
| `run --input data/intake_test.csv --out ../../submission/H1_predictions.csv` | the submission |
| `train` | delegates to `nexus.ml.train.main` (B) |
| `serve` | uvicorn on :8000 |
| `package --team-id ID` | builds `ID_H1.zip` from a fresh `git clone` of HEAD into a temp dir; zip top level = README.md, submission/, FULL_CODE/, .gitignore, LICENSE; excludes `.github/`; refuses if the submission fails validation |
| `baseline` | runs `tools/baseline_official.py` on the holdout and logs it as ladder row 0 |

### API (`nexus/api/`)

FastAPI app factory `create_app()`, routers per area (`triage.py`, `rules.py`, `metrics.py`, `queue.py`, `config.py`, `demo.py`, `audit.py`, `sim.py`), every endpoint in master Section 8 with Pydantic request/response models, OpenAPI tags and examples. Models loaded once at startup (lifespan). CORS for `http://localhost:5173`. Export `docs/api/openapi.json` with `python -m nexus openapi`. `GET /api/metrics` reads the latest `results/*/score.json` plus B's `reports/*.json` and C's fairness-by-language; never recomputes heavy things per request.

### DB and audit (`nexus/db/`, `audit.py`)

SQLite via SQLAlchemy 2 (WAL mode), file `FULL_CODE/backend/nexus.db` (gitignored). Tables: `queue_items`, `actions`, `audit_log`. Audit entry = `{ts, visit_id, actor_role, action, before_level, after_level, reason, config_hash, manifest_version, prev_hash, hash}` with `hash = sha256(prev_hash + canonical_json(entry))`: a tamper-evident chain. `GET /api/audit` returns entries and a `chain_valid` boolean. Override rule: a nurse can only escalate (more urgent); de-escalation requires `role=doctor` and a reason (policy.yaml).

Queue: priority = (level, ABSTAIN treated as 1.5 → shown at the top in its own "nurse now" lane), then arrival time; items waiting longer than the level's target time (primer Section 2) get `overdue=true` and move up within their level. WebSocket broadcast on every change. `POST /api/queue/replay` streams a day of `arrival_log.csv` through `pipeline.triage` at N× speed (background task) so the queue page fills live during the demo.

## Tests (`tests/core/`)

- `test_vitals.py`: every row of the cleaning table, plus the real typo patterns (temp 3.63, 364, 98.2; pulse 722, 9; SpO2 999, 9; BP 0/0; BP swapped).
- `test_rules.py`: parametrised, one case per rule just inside and just outside the threshold, including the four rules the baseline misses; ages given in months for infants.
- `test_gate.py`: reproduces `assessable` on all training rows (skips without data); synthetic cases for the edges.
- `test_decide.py`: the hand-computed table cases + Hypothesis invariants.
- `test_departments.py`, `test_flags.py`, `test_output.py` (validator catches each kind of error; a written file passes `evaluate_official.load_submission`).
- `test_pipeline_invariants.py`: Hypothesis over random `IntakeRecord`s: final level ≤ floor; Level 1/2 ⇒ Emergency/Casualty; ABSTAIN ⇒ department ""; flags ⊆ 30 codes.
- `test_api.py`: TestClient smoke test for every endpoint; triage latency < 1 s.
- `test_audit.py`: chain validates; tampering one row breaks it.

## Waves

- Wave 1 (must, by end of Phase 2): vitals, gate, rules, decide, departments, flags, pipeline, CLI run/holdout, validator, API triage/rules/rules-test/metrics/demo-cases/health, tests above, README draft.
- Wave 2 (Phase 3): queue + WebSocket + replay, audit chain, config reload, batch endpoint, packaging, docker-compose, limitations.md, demo-script.md.
- Wave 3 (only if green): role switch nurse/doctor in API, printable slip endpoint (HTML), latency benchmark script (1,000 records, p50/p95 written to `results/latency.json`).

## Acceptance for merging `part-a/safety-core`

- `python -m nexus run --split holdout` with B/C stubs scores ≥ 0.48 on the holdout. With stub priors the cost step sends every non-walk-in case it can't clear to ABSTAIN and walk-ins to Level 4, which is close to the policy that scored 0.559 on all train, minus the baseline's keyword flags. If you're far below 0.48, the decision or the gate is wrong.
- All demo cases 1, 3, 5, 6, 7 give the expected levels with stubs (they rely on rules and cleaning, not on text).
- All tests green; mypy strict clean; `docs/api/openapi.json` and 4 example JSONs committed; ladder has rows 0 (baseline) and 1 (rules + cost).

## Integration phase (Phase 5, on `main` after all merges)

Delete `stubs.py` references, retrain final models on all August (`python -m nexus train --final`), run the holdout one last time with the pre-final models for the reported score, write the submission from final models, validate, package, then run the 8 demo cases and both rehearsals. Tag `v1.0-prototype`.
