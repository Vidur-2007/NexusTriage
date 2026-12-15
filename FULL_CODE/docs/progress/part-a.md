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
- [ ] departments
- [ ] flags
- [x] pipeline (+ Hypothesis pipeline invariants)
- [x] CLI run/holdout, baseline
- [x] validator
- [ ] API: triage, rules, rules-test, metrics, demo-cases, health
- [ ] tests (tests/core per spec)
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

## Wave 2 (Phase 3)
- [ ] queue + WebSocket + replay
- [ ] audit chain
- [ ] config reload
- [ ] batch endpoint
- [ ] packaging
- [ ] docker-compose
- [ ] limitations.md
- [ ] demo-script.md

## Wave 3 (only if green)
- [ ] role switch nurse/doctor in API
- [ ] printable slip endpoint (HTML)
- [ ] latency benchmark script (1,000 records, p50/p95 → `results/latency.json`)

## Acceptance for merging
- [ ] `nexus run --split holdout` with B/C stubs ≥ 0.48 (0.4275 now; 0.4922 once keyword-level flags exist)
- [ ] Demo cases 1, 3, 5, 6, 7 give the expected levels with stubs (4/5; case 5 waits on C)
- [ ] All tests green; mypy strict clean; openapi.json + 4 example JSONs; ladder rows 0 and 1
