# Laptop A prompts: safety core, API, integration

Branch `part-a/safety-core`. Spec: `01-PART-A-SAFETY-CORE-SPEC.md`.

How to use this file:
- Before Phase 0: install Git, Python 3.12, Node 22 or 24 LTS, the GitHub CLI (`gh auth login` with GitHub account 1), and Claude Code. Copy the pack folder `H1_OPD_Triage_Assistant` somewhere local. Put the 9 spec and prompt files in a folder called `_incoming` inside the empty folder where the repo will live, and open Claude Code there.
- From Phase 1 on, open Claude Code inside `nexus-triage/FULL_CODE`.
- Run `/clear` before each phase, then paste the whole block. Each phase ends with a commit, a push and an update of `docs/progress/part-a.md`.
- If you hit a usage limit mid-phase, paste the same phase again after the reset. The prompt tells Claude to resume from the progress file.

---

## Phase 0 — repo, contracts, stubs, CI (run first, before the other laptops start coding)

```
You are setting up the shared repository for Nexus Triage, a hackathon project (Zenith '26, problem HC-01 OPD triage). Four laptops will build four parts in parallel on four branches. You are Laptop A. Your job right now is the skeleton everyone else builds on, and it must be pushed within about 45 minutes.

Read these first, fully: _incoming/00-MASTER-SPEC.md and _incoming/01-PART-A-SAFETY-CORE-SPEC.md (section "Phase 0"). Also skim 02, 03 and 04 so the stubs match what B, C and D expect.

The official data pack is at: <PASTE THE LOCAL PATH TO H1_OPD_Triage_Assistant HERE>. Read its README.md, evaluate.py, baseline/baseline.py and data/triage_primer.md. Do not commit any of the pack's data.

Do the following, in order, and stop to show me any command that fails:
1. Create a git repo "nexus-triage" here with the exact tree in master spec Section 5. Create the private GitHub repo with `gh repo create nexus-triage --private --source . --push` once the first commit exists.
2. Write .gitignore as specified (data/, models binaries, .env, .venv/, node_modules/; submission/ and results/ must stay tracked). Write LICENSE (MIT).
3. FULL_CODE/backend/pyproject.toml with every backend dependency from master Section 4, Python >= 3.12, ruff and mypy (strict for nexus/) config, pytest config. Create a venv (.venv in FULL_CODE/backend), install, then freeze pinned versions into requirements.txt.
4. nexus/contracts.py copied verbatim from master Section 7. nexus/config.py with typed Settings loading every YAML in config/, a config_hash, get_settings() and reload_settings().
5. config/*.yaml defaults for paths, costs (the 8 constants from evaluate.py), vitals, rules (at least the rules the baseline already has; the full set comes in Phase 1), departments, policy. Copy the pack's data files into FULL_CODE/data/.
6. Stub packages nexus/text, nexus/ml, nexus/explain, nexus/sim with the exact public functions and stub behaviour from master Section 7. Each has a docstring "STUB owned by Part X". The text stub must already contain the full 20-string junk list.
7. A minimal pipeline.py, decide.py, output.py (writer + validator) and cli.py so that `python -m nexus run --split holdout` writes predictions for 23–29 Aug, runs tools/evaluate_official.py (an unchanged copy of the pack's evaluate.py) and saves results/<run_id>/score.json. Copy baseline.py to tools/baseline_official.py unchanged.
8. tests/conftest.py with a 200-row synthetic fixture so tests run without the pack; one smoke test per stage.
9. .github/workflows/ci.yml: ruff, mypy, pytest (Python 3.12) and a web job that is skipped while FULL_CODE/web/package.json doesn't exist.
10. Copy the 9 files from _incoming into FULL_CODE/docs/specs/, then delete _incoming. Write FULL_CODE/CLAUDE.md (max 40 lines): what the project is, "read docs/specs/00-MASTER-SPEC.md and your part spec before coding", the file ownership rule, the setup/test/run commands, "never edit files another part owns".
11. Create FULL_CODE/docs/progress/part-a.md, part-b.md, part-c.md, part-d.md with the wave checklists from each part spec (each part owns its file from now on).
12. Commit ("A: skeleton, contracts, stubs, CI"), push main, then create and push branches part-a/safety-core, part-b/ml-xai, part-c/language-sim, part-d/frontend from main. Try to protect main (require a PR); if GitHub refuses because the repo is private on a free plan, skip it and tell me.

Finish by printing: the holdout score of the stub pipeline, the commands the other three laptops need (clone, checkout their branch, venv setup, copy the data folder), and anything you skipped.
```

After Phase 0: add the other three GitHub accounts as collaborators (`gh api -X PUT repos/<owner>/nexus-triage/collaborators/<login>`), and tell Laptops B, C and D to start.

---

## Phase 1 — vitals, gate, the full rule floor, expected-cost decision

```
You are Laptop A on branch part-a/safety-core of Nexus Triage. Read FULL_CODE/CLAUDE.md, docs/specs/00-MASTER-SPEC.md, docs/specs/01-PART-A-SAFETY-CORE-SPEC.md and docs/progress/part-a.md. If part-a.md shows Phase 1 items already done, continue from the first unchecked item.

Make sure you are on part-a/safety-core and run `git merge main` first. Edit only files Part A owns.

Build, with tests first where practical:
1. vitals.py exactly per the cleaning table in the Part A spec (4 states, notes, usable_count, escalate_on_doubt). Tests for every row of the table and the real typo patterns listed in the spec.
2. gate.py. A test that reproduces train_labels.assessable on all 21,455 training rows with zero mismatches (skip if data is absent).
3. rules.py as a generic engine over config/rules.yaml, with every rule of primer Section 3 A–D, including the four the baseline misses (PALS hypotension under 10, HR < 60 under 8, infant temp < 36, infant < 3 months never Level 5) and the text-driven ones (red flags, level-1 signs). One parametrised test per rule, just inside and just outside each threshold, infants given in months.
4. decide.py: build the cost function by porting evaluate.case_cost with constants from costs.yaml; expected cost over truth classes E/3/4/5; options limited by the rule floor; level-1 and level-2 floors return directly; ABSTAIN only when the floor allows level ≥ 3. Hypothesis tests for the invariants in the spec, including with missed-emergency cost changed to 30.
5. Wire them into pipeline.py. Run `python -m nexus run --split holdout` and `python -m nexus baseline`; both rows go into results/ladder.csv.
6. Save docs/api/examples/ JSON for the 4 example visits named in master Section 8 (run them through the pipeline; keep the shape exactly as the contract).

Run ruff, mypy and pytest until green. Commit in small steps ("A: ..."), push the branch, update docs/progress/part-a.md, and report the holdout score versus the baseline, and which demo cases (1, 3, 5, 6, 7) already give the expected level.
```

---

## Phase 2 — departments, flags, API, database, audit

```
You are Laptop A on branch part-a/safety-core. Read FULL_CODE/CLAUDE.md, the master spec, the Part A spec and docs/progress/part-a.md; resume from the first unchecked item. Run `git merge main` first. Edit only Part A files.

Build:
1. departments.py and flags.py per the Part A spec, with tests (L1/2 → Emergency/Casualty, ABSTAIN → "", paediatric under 12 for medical categories, specialty-locked categories at any age, flags dropped on final level 3–5 when the policy says so and kept on ABSTAIN rows).
2. The FastAPI app in nexus/api/ with every endpoint in master Section 8 except queue/replay and batch (those are Phase 3). Pydantic request/response models straight from contracts.py, OpenAPI tags and examples, lifespan model loading, CORS for http://localhost:5173. `python -m nexus serve` starts it. `python -m nexus openapi` writes docs/api/openapi.json.
3. SQLite via SQLAlchemy 2 (WAL) in nexus/db/, and audit.py with the SHA-256 hash chain. Override policy: a nurse can only make a case more urgent; de-escalation needs role=doctor and a reason.
4. GET /api/demo-cases with the 8 cases from master Section 12 (pull the records from intake_train.csv by visit_id at startup).
5. POST /api/config/reload and GET /api/config.
6. tests/core/test_api.py (every endpoint, triage latency < 1 s), test_audit.py (chain valid; tampering breaks it), test_pipeline_invariants.py (Hypothesis over random IntakeRecords).

Green ruff/mypy/pytest. Commit, push, update progress, and report: endpoints done, p95 latency of /api/triage over 200 holdout records, and the current holdout score.
```

---

## Phase 3 — queue, replay, batch, packaging, docs

```
You are Laptop A on branch part-a/safety-core. Read CLAUDE.md, the master spec, the Part A spec and part-a.md; resume from the first unchecked item. `git merge main` first. Edit only Part A files.

Build:
1. Queue: priority by level with ABSTAIN in its own "nurse now" lane at the top, FIFO within a level, overdue flag from primer Section 2 target times, actions endpoint, WebSocket stream. POST /api/queue/replay streams one day of arrival_log.csv through pipeline.triage at N× speed in a background task (use nexus.sim replay helper if Part C's code is on main; otherwise read the CSV directly behind the same function signature).
2. GET /api/simulation calling nexus.sim.simulate (stub or real).
3. POST /api/triage/batch: CSV upload with size limit, validates columns, runs triage_frame, stores the output under results/batch/<id>.csv, returns a summary and a download URL.
4. `python -m nexus package --team-id ID`: fresh git clone of HEAD into a temp folder, zip with only README.md, submission/, FULL_CODE/, .gitignore, LICENSE at the top, .github/ excluded, refuses if the submission fails the validator.
5. docker-compose.yml (api + web) and a no-Docker path.
6. README.md at the repo root covering everything in master Section 13 (setup for Windows and macOS/Linux, where to put the data, train, run, test, serve, results table from ladder.csv, limits, clinician-assisting disclaimer, synthetic data notice). docs/limitations.md and docs/demo-script.md (from master Section 12).
7. Wave 3 only if all green: latency benchmark script → results/latency.json; role switch; printable slip endpoint.

Green checks, commit, push, update progress, report what's left.
```

---

## Phase 4 — open the Part A pull request (first in the merge order)

```
You are Laptop A on branch part-a/safety-core. Read CLAUDE.md, the master spec (Section 6 merge plan), the Part A spec ("Acceptance for merging") and part-a.md.

1. `git merge main`, then run ruff, mypy, pytest, `python -m nexus run --split holdout` and the validator. Fix anything red.
2. Check every acceptance item in the Part A spec and tick it in part-a.md with evidence (numbers, file paths).
3. Open a PR from part-a/safety-core into main with gh. Title "Part A: safety core, rules, decision, API, packaging". Body: what's included, holdout score table (baseline vs now), test summary, known gaps, how to run.
4. When CI is green, squash-merge it. Then tell me to notify Laptops B, C and D to run `git merge main` on their branches.
```

---

## Phase 5 — integration on main (after C, B and D have merged)

```
You are Laptop A, now on main, doing the final integration of Nexus Triage. Read CLAUDE.md, the master spec (Sections 6, 12, 13) and all four progress files.

1. `git pull`. Confirm all four parts are merged. Remove nexus/stubs.py and any stub fallbacks that are no longer reachable (keep the "no models on a fresh clone" fallback in ml).
2. Run the full test suite, ruff, mypy, the web build, Vitest and Playwright (backend running). Fix integration bugs; if a fix belongs in another part's files, make the smallest change and note it in that part's progress file.
3. `python -m nexus run --split holdout` with the holdout-trained models: this is the score we report. Add the ladder row.
4. `python -m nexus train --final` (all of August), then `python -m nexus run --input data/intake_test.csv --out ../../submission/H1_predictions.csv`; validate it (8,872 rows).
5. Run all 8 demo cases through /api/triage and compare with master Section 12; fix or document any difference.
6. Update README results, docs/demo-script.md, docs/limitations.md. Commit, push, tag v1.0-prototype.
7. `python -m nexus package --team-id <ASK ME FOR THE TEAM ID>` and verify the zip's top level.

Report: final holdout score and recall, submission path, zip path, anything still failing.
```

---

## Phase 6 — on site: surprise requirements (18–19 Dec; repeat per new requirement)

```
You are Laptop A on main of Nexus Triage at the hackathon venue. The judges just announced a new requirement:

<PASTE THE REQUIREMENT TEXT EXACTLY>

Read CLAUDE.md, master spec Section 9 (config over code and the surprise playbook) and the relevant part spec.
1. Map the requirement to the playbook: which config files, contract fields, modules, endpoints and UI pages change, and which laptop owns each change. Write the plan to docs/progress/onsite.md and show it to me before editing.
2. After I confirm, create branch onsite/<short-name>, make the Part A changes (config first, code only where config can't do it), add or update tests, run the holdout and record the ladder row with a note naming the requirement.
3. Open a PR, merge when green, and regenerate submission/H1_predictions.csv if the decision logic changed. Tell me what the other laptops must do.
```
