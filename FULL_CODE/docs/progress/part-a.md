# Part A progress: safety core, decision, API, packaging (branch `part-a/safety-core`)

Owned by Part A. Source: `docs/specs/01-PART-A-SAFETY-CORE-SPEC.md` ("Waves", "Acceptance").

## Phase 0: skeleton (on `main`)
- [x] Repo, tree, .gitignore, LICENSE, CI
- [x] pyproject.toml + pinned requirements.txt (Python 3.12)
- [x] contracts.py (verbatim), config.py (typed, hashed, reloadable)
- [x] Stubs for text / ml / explain / sim (20-string junk list: gate reproduces `assessable` on all 21,455 rows)
- [x] Minimal pipeline, decide, output validator, CLI; tools/ copies unchanged
- [x] Synthetic 200-row fixture + smoke tests
- [x] Holdout ladder: baseline 0.4569, stub pipeline 0.4038

## Wave 1 (must, by end of Phase 2)
- [x] vitals (full table + real typo tests: `tests/core/test_vitals.py`)
- [x] gate (0 mismatches on all 21,455 training rows + edge cases)
- [x] rules (31 rules, primer 3A–D incl. the 4 the baseline misses; inside/outside test per rule)
- [x] decide (+ Hypothesis invariants, also with missed cost 30; `policy.condition_on_floor`)
- [x] departments (C's categories drive Paediatrics/OBG; specialty lock; 17 routing cases)
- [x] flags (lexicon ∪ vital ∪ model ≥ threshold; dropped on L3–5, kept on ABSTAIN)
- [x] pipeline (+ Hypothesis pipeline invariants)
- [x] CLI run/holdout, baseline
- [x] validator
- [x] API: every master Section 8 endpoint except `queue/replay` and `triage/batch` (Phase 3); `python -m nexus serve`, `docs/api/openapi.json` (15 paths + WS)
- [x] tests (tests/core per spec incl. `test_api.py` every endpoint, `test_audit.py`, `test_queue.py`, `test_pipeline_invariants.py`): 212 passed + 1 xfail (demo case 5)
- [ ] README draft

### Phase 1 results (holdout 23–29 Aug, official evaluator, B/C stubs)
| Run | Primary | Recall | Note |
|---|---|---|---|
| Official baseline (row 0) | 0.4569 | 0.540 | keyword flags + vital rules |
| Rules + cost, unconditioned priors | 0.4034 | 0.712 | escalate_on_doubt on; off = 0.4041 |
| Rules + cost, `condition_on_floor` | **0.4275** | 0.679 | current default |

Gap to 0.48 is text: the unconditioned pipeline + the baseline's keyword flags scores 0.4922 (stand-in for C's lexicon).
Demo cases with stubs: 1 ✓, 3 ✓, 6 ✓, 7 ✓; 5 gives ABSTAIN (caught, but L2 needs C's RF_SNAKEBITE).
API examples: `docs/api/examples/triage_{abstain,rule_l1,fahrenheit,chest_pain_pipeline}.json` from the
pipeline; `triage_chest_pain.json` stays the master-spec example D's mocks use.

### Phase 2 notes
- API (stubs): `POST /api/triage` with explanation p50 2.8 ms, p95 3.8 ms over 200 calls (budget 300 ms).
- `/api/rules` reads `hits_on_holdout` from `results/<run>/rule_hits.json` (written by every split run).
- `/api/demo-cases` reads the 8 records from the pack at runtime (ids in `config/demo.yaml`); 503 without the pack.
- Holdout unchanged at 0.4275 (routing changes only bite once C's categories exist).
- Queue + audit + config reload pulled forward from Wave 2 (Phase 2 prompt):
  - SQLite via SQLAlchemy 2 in WAL mode (`nexus/db/`; `NEXUS_DB_PATH`, default `backend/nexus.db`, gitignored).
  - `POST /api/triage` enqueues and audits by default (`?enqueue=false` to skip); `POST /api/whatif` never does.
  - Override policy (`nexus/db/queue.py`): anyone may make a case more urgent; less urgent needs
    role=doctor + reason (403); overrides need a reason (422). `role` is self-declared in the body (demo).
  - Queue order: L1, ABSTAIN ("nurse now" lane), 2, 3, 4, 5; overdue first within a level
    (`policy.queue_target_minutes`), then arrival. `WS /api/queue/stream`: snapshot upserts, then live upserts.
  - `nexus/audit.py`: SHA-256 chain over triage / actions / config reloads; `GET /api/audit` reports
    `chain_valid`; editing, re-hashing or deleting any row breaks it (tests).
  - `POST /api/config/reload` validates before swapping (bad YAML → 422, old config kept); audited.
- `GET /api/simulation?date=` (default 2026-08-25) calls C's `sim.simulate` twice and passes the policy as
  `cfg.sim["policy"]` ("fcfs"/"nexus"): **C, please read it there** (the contract has no policy argument).
  With the stub both results are FCFS. ~0.4 s for a 907-visit day, then cached.
- `GET /api/models` serves `models/manifest.yaml` (B) or a stub dict; `GET /api/model-card` serves
  `docs/model-card.md` or a placeholder.
- Latency, real uvicorn server, 200 holdout records, enqueue + audit + explanation: p50 4.2 ms,
  **p95 6.0 ms**, max 14.7 ms (`results/latency.json`, shown on `/api/metrics`).

## Wave 2 (Phase 3)
- [x] queue + WebSocket (done in Phase 2)
- [ ] queue replay (`POST /api/queue/replay`)
- [x] audit chain (done in Phase 2)
- [x] config reload (done in Phase 2)
- [ ] batch endpoint
- [ ] packaging
- [ ] docker-compose
- [ ] limitations.md
- [ ] demo-script.md

## Wave 3 (only if green)
- [x] role switch nurse/doctor in API (`role` on queue actions)
- [ ] printable slip endpoint (HTML)
- [ ] latency benchmark script (1,000 records, p50/p95 → `results/latency.json`)

## Acceptance for merging
- [ ] `nexus run --split holdout` with B/C stubs ≥ 0.48 (0.4275 now; 0.4922 once keyword-level flags exist)
- [ ] Demo cases 1, 3, 5, 6, 7 give the expected levels with stubs (4/5; case 5 waits on C)
- [ ] All tests green; mypy strict clean; openapi.json + 4 example JSONs; ladder rows 0 and 1
