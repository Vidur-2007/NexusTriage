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
- [ ] vitals (full table + real typo tests)
- [ ] gate
- [ ] rules (all of primer Section 3, incl. the 4 the baseline misses)
- [ ] decide (+ Hypothesis invariants)
- [ ] departments
- [ ] flags
- [ ] pipeline
- [ ] CLI run/holdout
- [ ] validator
- [ ] API: triage, rules, rules-test, metrics, demo-cases, health
- [ ] tests (tests/core per spec)
- [ ] README draft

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
- [ ] `nexus run --split holdout` with B/C stubs ≥ 0.48
- [ ] Demo cases 1, 3, 5, 6, 7 give the expected levels with stubs
- [ ] All tests green; mypy strict clean; openapi.json + 4 example JSONs; ladder rows 0 and 1
