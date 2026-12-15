# Laptop C prompts: language, red-flag lexicon, queue simulation

Branch `part-c/language-sim`. Spec: `03-PART-C-LANGUAGE-SIM-SPEC.md`.

How to use this file:
- Before Phase 0: install Git, Python 3.12, the GitHub CLI (`gh auth login` with GitHub account 3) and Claude Code. Accept the collaborator invite for `nexus-triage`. Copy the pack folder `H1_OPD_Triage_Assistant` to this laptop.
- Open Claude Code inside `nexus-triage/FULL_CODE`. Run `/clear` before each phase and paste the whole block.
- Each phase ends with a commit, a push and an update of `docs/progress/part-c.md`. If a usage limit cuts a phase short, paste the same phase again later; it resumes from the progress file.
- If anyone on the team speaks Telugu, Tamil, Bengali or Marathi, have them review the lexicon files at the end of Phase 2. Unverified phrases in those languages are guesses.

---

## Phase 0 — set up (as soon as Laptop A has pushed the skeleton)

```
You are Laptop C of Nexus Triage (Zenith '26, HC-01 OPD triage). Four laptops build four parts on four branches; you own Part C: language understanding, the 30-code red-flag lexicon, the queue simulation and the optional LLM layer.

1. Clone the repo if needed (`gh repo clone <owner>/nexus-triage`), check out part-c/language-sim, run `git merge main`.
2. Read FULL_CODE/CLAUDE.md, docs/specs/00-MASTER-SPEC.md and docs/specs/03-PART-C-LANGUAGE-SIM-SPEC.md fully. Skim 01 (how rules.py consumes your flags and level1_signs) and 02 (how features.py consumes TextAnalysis).
3. Create the venv in FULL_CODE/backend, install requirements.txt, copy the pack's data files from <PASTE THE LOCAL PATH TO H1_OPD_Triage_Assistant HERE>/data into FULL_CODE/data/.
4. Read data/triage_primer.md Sections 4–6 and data/red_flag_codes.csv closely; they define every flag.
5. Run pytest and `python -m nexus run --split holdout` to confirm the stub pipeline works. Report the stub score. Fill docs/progress/part-c.md with the Part C wave checklist if empty. Commit and push.

Edit only files Part C owns.
```

---

## Phase 1 — normaliser, context, and lexicon v1 for the highest-cost codes

```
You are Laptop C on branch part-c/language-sim. Read CLAUDE.md, the master spec, the Part C spec and docs/progress/part-c.md; resume from the first unchecked item. `git merge main` first. Edit only Part C files.

Build:
1. normalise.py with normalise_with_offsets (offsets back to the original string; Hypothesis test that every offset is valid and maps the same character class), shorthand.yaml, emoji map, script.py (Devanagari → Latin via indic-transliteration plus a respelling map; language guess from marker words).
2. context.py with conditions.yaml and medicines.yaml mined from the actual distinct values in known_conditions and current_medications (list them all with pandas first; there are few). Tests with real strings from the data.
3. negation.py and duration.py with tests (20 duration phrasings).
4. A mining script (nexus/text/mine.py) that, for each RF_ code, lists complaints in the FIT period only (3–22 Aug) that carry it and their distinctive n-grams. Never look at 23–29 Aug for mining.
5. lexicon.py (rapidfuzz + metaphone matching with spans in original coordinates) and context_rules.py, then lexicon YAML files for the ten codes the baseline misses most, in this order: CHEST_PAIN_CARDIAC (including the diabetic/elderly "ghabrahat + pasina + gas" equivalent), DENGUE_WARNING, CHILD_DANGER_SIGNS, ACUTE_ABDOMEN, PREGNANCY_BLEEDING (pregnant OR postpartum), ALTERED_SENSORIUM, STROKE_SIGNS, SEPSIS_SIGNS, SEVERE_DEHYDRATION, SUICIDAL. Each file has examples_positive/negative from the data.
6. analyse() wiring everything into TextAnalysis, replacing the stub. Keep is_junk with the exact 20 strings.
7. nexus/text/evaluate.py writing reports/lexicon_eval.json (per-code precision/recall/F1 on fit and holdout, plus recall of "any flag" on emergencies).

Green ruff/mypy/pytest. Commit in small steps ("C: ..."), push, update progress. Report the holdout per-code table and the full-pipeline holdout score with your analyse() and B's stub.
```

---

## Phase 2 — all 30 codes, level-1 signs, categories, resources

```
You are Laptop C on branch part-c/language-sim. Read CLAUDE.md, the master spec, the Part C spec and part-c.md; resume from the first unchecked item. `git merge main` first. Edit only Part C files.

Build:
1. Lexicon files and context rules for the remaining 20 codes, each implementing its primer definition exactly (MENINGITIS vs febrile SEIZURE by age, SEPSIS incl. any fever on chemo, HYPOGLYCAEMIA needs insulin or a sulfonylurea, DKA, ECLAMPSIA incl. postpartum, REDUCED_FETAL_MOVEMENT, HEAT_STROKE, SCORPION_STING (any sting under 15), SNAKEBITE in every language present, TRAUMA_MAJOR vs simple fracture, etc.). Weak or ambiguous hits go to candidate_flags, not flags.
2. signs.py: level1_signs, conservative, each with tests (they force Level 1 in A's rules).
3. category.py with categories.yaml mirroring primer Section 5 and departments.csv: complaint_category, specialty_locked, dept_hint.
4. resources.py with resources.yaml from primer Section 3D: resource_estimate 0/1/2 and resource_evidence.
5. Tests: one positive and one negative per code, the 8 demo-case complaints from master Section 12 give the expected flags, analyse() < 5 ms average over 1,000 rows.
6. Re-run lexicon_eval.json. Targets on the holdout: emitted-flag micro-F1 ≥ 0.70, precision ≥ 0.85 for every code with ≥ 10 cases. Then do one improvement pass on the 30 most common missed-emergency complaints in the FIT period.

Green checks, commit, push, update progress. Report the per-code table, micro-F1, and the full-pipeline holdout score.
```

---

## Phase 3 — queue simulation, language fairness, optional LLM

```
You are Laptop C on branch part-c/language-sim. Read CLAUDE.md, the master spec, the Part C spec ("Queue simulation", "Language fairness", "Optional LLM layer") and part-c.md; resume from the first unchecked item. `git merge main` first. Edit only Part C files.

Build:
1. nexus/sim/: simulate() per the contract. The FCFS policy must reproduce fcfs_consult_start_ts in arrival_log.csv exactly (test over all visits). Nexus policy: non-preemptive priority, ABSTAIN per sim.yaml, FIFO within level, with and without aging. timeline_sample for one day. replay.py helper for A's replay endpoint.
2. reports/simulation.json: holdout week with true labels (upper bound) and with pipeline predictions (realistic): emergency median/p90 wait, all-patients p90, median by level, and how much longer level-5 patients wait.
3. reports/fairness_language.json: emergency recall of "any flag" and of the full pipeline by detected language. Add phrases for any language more than 5 points below English (fit period only).
4. Wave 3, only if everything above is green: nexus/llm/ (Groq, Gemini, Ollama providers behind LLM_ENABLED=false; translate reason lines to Hindi/Telugu; primer Q&A citing section numbers; 1.5 s timeout; JSON-schema-checked output; cache; keys only in .env). The LLM may never change a level, flag or department. Also write web-facing UI label translations to docs/i18n/hi.json and te.json for Laptop D.

Green checks, commit, push, update progress. Report the simulation numbers (FCFS vs Nexus emergency median wait) and the language fairness table.
```

---

## Phase 4 — open the Part C pull request (second in the merge order)

```
You are Laptop C on branch part-c/language-sim. Part A should be merged into main. Read CLAUDE.md, the master spec (Section 6), the Part C spec ("Acceptance for merging") and part-c.md.

1. `git merge main`, run ruff, mypy, pytest, `python -m nexus run --split holdout`. Fix anything red.
2. Tick every acceptance item in part-c.md with evidence (lexicon_eval micro-F1 and precision, simulation FCFS reproduction, analyse speed, holdout score with your text vs the stub).
3. Open a PR part-c/language-sim → main with gh: title "Part C: multilingual red-flag lexicon, context rules, queue simulation", body with the per-code table, holdout ladder rows, simulation numbers, language fairness. Squash-merge when CI is green.
4. Tell me to notify Laptop B immediately (B retrains on your features next) and Laptop A.
```

---

## Phase 5 — support the integration (on main)

```
You are Laptop C. Laptop A is integrating all parts on main. Read master spec Sections 12–13 and part-c.md.
1. `git checkout main && git pull`. Run the 8 demo cases and check every flag, phrase highlight and context_rule string reads correctly to a nurse.
2. Look at the holdout's remaining missed emergencies in the latest results/*/score.json. For each, decide: lexicon gap (fix on branch fix/c-<name> using fit-period evidence only), vital issue (tell Laptop A), or unrecoverable from the form (list it in docs/limitations.md via Laptop A).
3. Write docs/qa-language.md: 5 short answers for judges (how Hinglish and Latin-script Telugu are handled, why rules plus lexicon instead of a translation API, how negation works, how dengue context is decided, what the simulation shows and its honest cost to mild patients).
```

---

## Phase 6 — on site: surprise requirements

```
You are Laptop C at the venue. New requirement from the judges:

<PASTE THE REQUIREMENT TEXT EXACTLY>

git pull and read Laptop A's plan in docs/progress/onsite.md. Do only the Part C items, on branch onsite/<short-name>-c: YAML first (lexicon, text config, sim.yaml), code only where YAML can't express it, tests for every new phrase or rule, re-run lexicon_eval and the holdout, add the ladder row with a note naming the requirement. PR, merge when green, tell me when done (and tell Laptop B if features changed and models need retraining).
```
