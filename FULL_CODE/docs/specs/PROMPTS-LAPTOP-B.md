# Laptop B prompts: ML ensemble and explainability

Branch `part-b/ml-xai`. Spec: `02-PART-B-ML-XAI-SPEC.md`.

How to use this file:
- Before Phase 0: install Git, Python 3.12, the GitHub CLI (`gh auth login` with GitHub account 2) and Claude Code. Accept the collaborator invite for `nexus-triage`. Copy the pack folder `H1_OPD_Triage_Assistant` to this laptop.
- Open Claude Code inside `nexus-triage/FULL_CODE`. Run `/clear` before each phase and paste the whole block.
- Each phase ends with a commit, a push and an update of `docs/progress/part-b.md`. If a usage limit cuts a phase short, paste the same phase again later; it resumes from the progress file.
- Training is CPU-heavy. Keep the laptop plugged in; close the browser during training.

---

## Phase 0 — set up (as soon as Laptop A has pushed the skeleton)

```
You are Laptop B of Nexus Triage (Zenith '26, HC-01 OPD triage). Four laptops build four parts on four branches; you own Part B, the ML ensemble and explanations.

1. Clone the repo if it isn't here yet (`gh repo clone <owner>/nexus-triage`), check out part-b/ml-xai, and run `git merge main`.
2. Read FULL_CODE/CLAUDE.md, docs/specs/00-MASTER-SPEC.md and docs/specs/02-PART-B-ML-XAI-SPEC.md fully. Skim 01 and 03 for the interfaces you consume (vitals.clean_vitals, text.analyse, rules.rule_floor, decide.choose).
3. Create the venv in FULL_CODE/backend (`py -3.12 -m venv .venv` on Windows), install requirements.txt, and copy the pack's data files from <PASTE THE LOCAL PATH TO H1_OPD_Triage_Assistant HERE>/data into FULL_CODE/data/.
4. Run pytest and `python -m nexus run --split holdout` to confirm the stub pipeline works. Report the stub score.
5. Fill docs/progress/part-b.md with the Part B wave checklist if Laptop A left it empty. Commit and push.

Edit only files Part B owns (listed in the Part B spec).
```

---

## Phase 1 — features, split, emergency models

```
You are Laptop B on branch part-b/ml-xai. Read CLAUDE.md, the master spec, the Part B spec and docs/progress/part-b.md; resume from the first unchecked item. Run `git merge main` first. Edit only Part B files.

Build:
1. nexus/ml/train.py data loading with the fixed time split (fit 3–22 Aug, holdout 23–29 Aug) and day-grouped 5-fold out-of-fold predictions inside the fit period.
2. nexus/ml/features.py: build_features() exactly per the feature table, shared by training and inference, calling vitals.clean_vitals and text.analyse (stubs for now; the code must not care), with a parquet cache keyed by config hash. Test: single-record features equal the batch row.
3. The Model protocol and registry, plus logreg, lightgbm and catboost classes in nexus/ml/zoo/, switched on/off in config/models.yaml.
4. Emergency task: train all three, isotonic-calibrate on OOF, weighted-average blend with simplex weights optimised by scipy on OOF log-loss. Report AP, recall at top 10%, Brier, ECE on the holdout for each model and the blend into reports/validation.json. The 15 Dec measurement to beat: LightGBM+CatBoost average AP 0.868.
5. nexus/ml/__init__.py predict() and predict_frame() reading models/manifest.yaml, with the stub fallback when models/ is missing. `python -m nexus train` must work end to end.
6. Run `python -m nexus run --split holdout` (decide.py turns your probabilities into levels) and record the ladder row.

Green ruff/mypy/pytest (use the 200-row fixture for model tests). Commit in small steps ("B: ..."), push, update progress. Report the per-model and blend numbers and the new holdout primary score.
```

---

## Phase 2 — severity, department and red-flag models; blend methods

```
You are Laptop B on branch part-b/ml-xai. Read CLAUDE.md, the master spec, the Part B spec and part-b.md; resume from the first unchecked item. `git merge main` first. Edit only Part B files.

Build:
1. Severity task (levels 3/4/5 among non-emergencies) and department task (12 classes, levels 3–5, assessable) with the same zoo, calibration and blend. Fill p_level_given_non_emergency and dept_probs in ModelOutput.
2. Red-flag one-vs-rest models (logreg + lightgbm only; codes with < 10 positives get no model). Tune each code's threshold on the holdout for micro-F1 of the final merged flag output (A's flags.merge), save thresholds in config/models.yaml.
3. Add XGBoost to the zoo. Implement the three blend methods (weighted_average, stacking, safety_max) and choose the winner by the holdout primary score of the full pipeline, not by AP alone. Write reports/comparison.csv; record the winner and weights in models/manifest.yaml.
4. Try cost-weighted sample weights once for the emergency task; record the result in comparison.csv and keep the unweighted version unless it wins clearly on the primary score.
5. Tests: manifest add/remove needs no code change; calibration monotone; blend weights on the simplex; safety_max ≥ inputs.

Green checks, commit, push, update progress. Report the comparison table and the holdout primary score.
```

---

## Phase 3 — explainability, conformal, reports, model card

```
You are Laptop B on branch part-b/ml-xai. Read CLAUDE.md, the master spec, the Part B spec ("Explanations", "Conformal", "Reports") and part-b.md; resume from the first unchecked item. `git merge main` first. Edit only Part B files.

Build nexus/explain/ and the reports:
1. explain() returning the full Explanation: reasons in the fixed order (rule hits, lexicon evidence, top SHAP lines, cost line), no generated text.
2. shap_merge.py: TreeExplainer for the tree models, LinearExplainer for logreg, weighted by blend weight, summed in log-odds; text features mapped back to n-grams with character spans in the original complaint (use nexus.text.normalise.normalise_with_offsets if Part C's code is on main, else rapidfuzz to locate the n-gram). Test SHAP additivity per model.
3. counterfactual.py (one change at a time, max 3, 150 ms budget, never reports a level below the floor of the input it ran on), similar.py (NearestNeighbors top 5), cost_view.py.
4. conformal.py: split conformal sets at alpha from models.yaml (MAPIE ≥ 1.0 or the 30-line manual version); report coverage.
5. surrogate.py (depth-4 tree mimicking the blend, fidelity on holdout, JSON export) and an EBM challenger in the zoo; PDP for SpO2, pulse, age, temp.
6. reports: validation.json, fairness.json (recall, abstain and over-triage by age band, sex, language, arrival mode, missing vitals), calibration.json, comparison.csv. Generate docs/model-card.md from them, then edit it by hand so it reads well.
7. Measure /api/triage latency with explanations over 200 holdout records (start A's API locally if it's on main); must be p95 < 300 ms. Turn off whatever blows the budget in models.yaml.

Green checks, commit, push, update progress. Report the fairness gaps you found and the latency numbers.
```

---

## Phase 4 — retrain on Part C's features, then open the Part B pull request (third in the merge order)

```
You are Laptop B on branch part-b/ml-xai. Part A and Part C should now be merged into main. Read CLAUDE.md, the master spec (Section 6), the Part B spec ("Acceptance for merging") and part-b.md.

1. `git merge main`. Confirm text.analyse is Part C's real implementation, not the stub. Clear the feature cache.
2. Retrain everything (`python -m nexus train`), re-tune flag thresholds and the blend on the holdout, regenerate all reports and the model card.
3. Run `python -m nexus run --split holdout`. Acceptance: primary ≥ 0.62 (target 0.65+), emergency recall ≥ 0.90. If below, look at score.json's missed emergencies and cost breakdown, and tell me what you'd change before changing anything big.
4. ruff, mypy, pytest green. Tick every acceptance item in part-b.md with evidence.
5. Open a PR part-b/ml-xai → main with gh: title "Part B: ensemble, calibration, XAI", body with the comparison table, holdout ladder rows (before/after C's features), fairness gaps, latency, and how to rebuild models. Squash-merge when CI is green, then tell me to notify Laptop D and Laptop A.
```

---

## Phase 5 — support the integration (on main)

```
You are Laptop B. All parts are merging into main and Laptop A is integrating. Read the master spec Sections 12–13 and part-b.md.
1. `git checkout main && git pull`. Run `python -m nexus train --final` locally to confirm the final training works on all of August and finishes in reasonable time; report the time.
2. Run the 8 demo cases through the pipeline and check each explanation reads correctly for a nurse: reasons in order, highlighted spans on the right words, a sensible counterfactual. Fix anything in Part B files on a branch fix/b-<name>, PR, merge.
3. Prepare 5 short answers for judges' questions about the models (why an ensemble, why isotonic, why the cost step instead of thresholds, how conformal works here, what the surrogate fidelity means) in docs/qa-ml.md.
```

---

## Phase 6 — on site: surprise requirements

```
You are Laptop B at the venue. New requirement from the judges:

<PASTE THE REQUIREMENT TEXT EXACTLY>

Laptop A's plan for it is in docs/progress/onsite.md (git pull first). Do only the Part B items in that plan, on branch onsite/<short-name>-b: config first (models.yaml), retrain only what changed, re-run the holdout, add the ladder row with a note naming the requirement, update reports and the model card if numbers moved. PR, merge when green, tell me when done.
```
