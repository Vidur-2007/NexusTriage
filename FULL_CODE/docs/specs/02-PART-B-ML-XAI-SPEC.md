# Part B: ML ensemble, calibration and explainability (Laptop B)

Branch `part-b/ml-xai`. Read `00-MASTER-SPEC.md` first.

You own everything that learns from data and everything that explains a single answer: features, the model zoo, the learned blend, calibration, red-flag and department models, conformal sets, SHAP, counterfactuals, similar cases, the surrogate tree, the EBM challenger, the model card, and the validation and fairness reports. Your outputs feed `decide.choose`, which you don't own: you supply honest calibrated probabilities and the cost step does the rest.

## Files you own

```
FULL_CODE/backend/nexus/ml/        (__init__.py exports predict, predict_frame; train.py; features.py; zoo/; blend.py; calibrate.py; conformal.py; registry.py; reports.py)
FULL_CODE/backend/nexus/explain/   (__init__.py exports explain; shap_merge.py; counterfactual.py; similar.py; cost_view.py; surrogate.py)
FULL_CODE/backend/config/models.yaml
FULL_CODE/models/manifest.yaml     (committed; binaries are gitignored)
FULL_CODE/backend/reports/         (validation.json, fairness.json, calibration.json, comparison.csv, surrogate.json, ebm.json)
FULL_CODE/docs/model-card.md  FULL_CODE/docs/qa-ml.md  FULL_CODE/docs/progress/part-b.md
FULL_CODE/backend/tests/ml/
```

## What the measurements already say (15 Dec, emergency task, holdout 23–29 Aug, 5,533 visits, 215 emergencies, untuned, no new lexicon)

| Model | AP | Recall @ top 10% |
|---|---|---|
| Logistic regression | 0.742 | 0.865 |
| LightGBM | 0.857 | 0.912 |
| CatBoost (text feature) | 0.837 | 0.926 |
| Average LR + LGBM + CatBoost | 0.840 | 0.921 |
| **Average LGBM + CatBoost** | **0.868** | **0.940** |

So: blend the two strong, different models; learn the weights so weak models get ~0; keep LR for explanations and as a fallback, not as a vote. XGBoost and e5 join only if they raise the holdout score.

## Data and split (`ml/train.py`)

- Load `intake_train.csv` + `train_labels.csv` (paths from `config/paths.yaml`).
- `fit` = arrival 3–22 Aug; `holdout` = 23–29 Aug. Inside `fit`, 5-fold **grouped by day** out-of-fold predictions for fitting calibrators and the stacker without leakage.
- Final mode (`--final`): refit every model on all of August with the hyperparameters, weights and thresholds chosen on the holdout.
- Seeds fixed (42). Each run writes `models/<version>/` and updates `models/manifest.yaml`.

## Features (`ml/features.py`)

One function `build_features(df, analyses, vitals) -> FeatureFrame` used by both training and inference so there is no train/serve skew. It calls A's `vitals.clean_vitals` and C's `text.analyse` per row (cache results in a parquet under `models/cache/` keyed by config hash, because `text.analyse` over 30k rows takes time).

| Group | Features |
|---|---|
| Text sparse | char 2–5-gram TF-IDF on `text.normalised` (sublinear tf, min_df 3, max_features ~200k); word 1–2-gram TF-IDF; same on conditions + medicines concatenated |
| Text dense | TruncatedSVD(256) of the char TF-IDF for the tree models |
| Lexicon | one 0/1 column per RF_ code from `text.flags`; another per code from `text.candidate_flags`; count of flags; `level1_signs` count |
| Context | every `ContextFlags` bool; `age_band` one-hot; `fever_days`; `resource_estimate`; `complaint_category` one-hot; language one-hot; negation count |
| Vitals | each cleaned value (NaN when not usable), each vital's state one-hot, `usable_count`, rule-floor `max_allowed_level`, number of amber/danger hits |
| Demographics | age (years, float), sex, pregnant (Y/N/unknown/blank), **arrival_mode** |
| Time | hour, weekday, is_sunday_session |

Test: the feature frame for a single record equals the corresponding row of the batch frame.

## The model zoo (`ml/zoo/`)

A `Model` protocol (`fit(X, y)`, `predict_proba(X)`, `explain(X) -> per-feature contributions`, `name`), one class per model, all registered in `registry.py` and switched on/off in `models.yaml`. Adding or removing a model is a YAML change only (test it).

| Name | Implementation | Default |
|---|---|---|
| `logreg` | scikit-learn LogisticRegression (saga, class_weight none) on sparse TF-IDF + scaled dense | on, weight learned (expect ~0) |
| `lightgbm` | LightGBM on sparse TF-IDF (or SVD) + all dense features; native NaN handling | on |
| `catboost` | CatBoost with `text_features=["complaint"]` + categorical + numeric | on |
| `xgboost` | XGBoost hist on the LightGBM matrix | on in the bake-off, kept if it helps |
| `e5_logreg` | `intfloat/multilingual-e5-small` sentence embeddings (prefix `query: `) + dense → LR | off by default (needs a one-time model download; cache it under `models/hf/`) |
| `ebm` | interpret `ExplainableBoostingClassifier` on dense features + top lexicon columns | trained as a glass-box challenger, shown on the Lab page, weight learned |

Tasks (each task trains its own zoo):

1. **Emergency**: y = `true_emergency`. The most valuable output (each caught emergency ≈ +0.0006 primary score).
2. **Severity given non-emergency**: rows with level 3–5, multiclass {3, 4, 5}. Add the resource estimate as a feature. Report macro-F1 and the expected cost on the holdout.
3. **Department**: rows with level 3–5 and assessable, 12 classes (no Emergency/Casualty).
4. **Red flags**: one-vs-rest per code, models `logreg` + `lightgbm` only. Codes with < 10 training positives: lexicon only (no model). Per-code threshold tuned on the holdout for micro-F1 *of the final merged output*, saved in `models.yaml`.

## Calibration and blending (`calibrate.py`, `blend.py`)

- Every model's out-of-fold probabilities are calibrated with isotonic regression (sklearn `IsotonicRegression`, or `CalibratedClassifierCV(method="isotonic", cv="prefit")`). For multiclass, calibrate one-vs-rest and renormalise.
- Three blend methods, chosen on the holdout by **the official primary score of the full pipeline** (not by AP alone):
  1. `weighted_average` — weights on the simplex optimised with `scipy.optimize.minimize` (SLSQP) for log-loss on OOF, then checked on the holdout.
  2. `stacking` — a small LogisticRegression on the calibrated model probabilities + `usable_count` + "any lexicon hit" + model disagreement (std of P(E)).
  3. `safety_max` — max of calibrated P(E) across voting models.
- Record all three in `reports/comparison.csv` with AP, Brier, ECE, recall at the chosen operating point and the holdout primary score; the winner goes in `manifest.yaml: blend_method` with its weights.
- **Do not train with cost-weighted samples** for the main run (they distort calibration; costs belong in `decide.py`). Try it once in the bake-off and record the result.

## Conformal prediction (`conformal.py`)

Split conformal on the calibrated level distribution (classes E, 3, 4, 5), α from `models.yaml` (default 0.10), calibration set = holdout OOF. Use MAPIE (≥ 1.0) if its API cooperates; otherwise implement the split-conformal set (score = 1 − p_true, quantile, include classes above the threshold) in ~30 lines. Output set strings like `["2","3"]` (E shown as "1/2"). Report empirical coverage on the holdout.

## Inference (`ml/__init__.py`)

- `predict(rec, vitals, text, floor) -> ModelOutput` and `predict_frame(df) -> list[ModelOutput]`.
- Load the manifest once (module-level lazy singleton). If `models/` is missing, fall back to the Phase 0 stub priors and set `blend_method="stub"` so the app never crashes on a fresh clone.
- `votes`: every enabled model's calibrated P(E) with its blend weight.
- Latency budget per request: all tree models + LR < 30 ms total on a laptop CPU; e5 adds 20–50 ms (only if enabled).

## Explanations (`explain/`)

`explain(result, rerun) -> Explanation`. Order on the nurse screen is fixed by master spec: rule trace → lexicon evidence → top 3 SHAP → one counterfactual → similar-cases count. Everything else is for the Lab page.

| Piece | How |
|---|---|
| `reasons` | Rule hits (`result.rule_floor.hits[*].reason`) first, then lexicon hits with their phrase and context rule, then the top SHAP lines in words, then the cost line from `decision.reason`. Every line points to a rule id, a lexicon entry or a SHAP value from this request. **No generated text.** |
| `shap_merge.py` | TreeExplainer for LightGBM/CatBoost/XGBoost, LinearExplainer for LR, EBM's own local explanation. Multiply each model's contributions by its blend weight and sum in log-odds space. Map TF-IDF/SVD features back to n-grams present in the complaint and give their character spans in `text.original` (map through the normaliser's offset table from C; if unavailable, fuzzy-locate with rapidfuzz). Structured features get plain labels ("brought by ambulance", "on insulin", "no SpO2 recorded"). e5 contributes one bar "overall meaning of the complaint". |
| `counterfactual.py` | For each abnormal vital: set it to a normal value and `rerun`; for each matched phrase: remove it and `rerun`. Keep changes that alter the level. Never report a counterfactual whose new level is less urgent than the *original* rule floor without saying the floor changed because the input changed. Max 3, cheapest first. Budget 150 ms; skip if exceeded. |
| `similar.py` | NearestNeighbors (cosine) on the char TF-IDF of the fit set, top 5 with complaint, level, flags. "4 of 5 similar past visits were emergencies." Training data is synthetic, so showing it is safe. |
| `cost_view.py` | Format `decision.expected_costs` for the bar chart (the frontend draws it). |
| `surrogate.py` (global) | Depth-4 DecisionTree trained to mimic the blended P(E) > operating point on the fit set; report fidelity % on the holdout; export the tree as JSON (nodes with feature label, threshold, samples, value) for the Lab page. |
| Partial dependence | sklearn `partial_dependence` for SpO2, pulse, age, temp on the LightGBM emergency model → `reports/pdp.json`. |

## Reports (`reports.py`) — feed the Safety dashboard and the model card

- `validation.json`: per-task metrics on the holdout for each model and each blend; the operating point; latency p50/p95.
- `fairness.json`: emergency recall, abstain rate and over-triage rate by age band, sex, language (from C's `text.language`), arrival mode, and "vitals missing (0/1/2+)". Flag any group whose recall is > 5 points below overall.
- `calibration.json`: reliability curve points (10 bins) per model and for the blend.
- `docs/model-card.md`: intended use (clinician-assisting, synthetic data only), training data and split, models and blend, metrics, fairness table, known failure modes (atypical chest pain wording, blank complaints with true emergencies, implausible vitals), what the system must never do (lower a rule floor, decide without a nurse), version and date. Generated from the reports by a script, then hand-edited.

## Tests (`tests/ml/`)

- Manifest: enabling/disabling a model in YAML changes `votes` with no code change.
- Calibration: isotonic output is monotone and in [0, 1].
- Blend: weights sum to 1 and are ≥ 0; safety_max ≥ every input.
- SHAP additivity per tree model: sum of contributions + base ≈ model margin (tolerance 1e-3).
- Counterfactual never claims a level below the floor of the input it ran on.
- `predict` on a fresh clone (no models) returns the stub output.
- Feature parity: single-record features == batch row.
- Use a tiny fixture model trained on the 200-row synthetic fixture in `conftest.py` so CI runs without the pack.

## Waves

- Wave 1 (Phases 1–2): features, LGBM + CatBoost + LR for emergency and severity, department and flag models, isotonic calibration, weighted-average blend, `predict`/`predict_frame`, manifest, reasons + SHAP merge, `validation.json`.
- Wave 2 (Phase 3): stacking + safety_max comparison, XGBoost, conformal, counterfactuals, similar cases, surrogate tree, EBM, fairness and calibration reports, model card.
- Wave 3: e5 embeddings, PDP, cost-weighted training experiment, Optuna tuning.

## Acceptance for merging `part-b/ml-xai`

- After C's lexicon is on `main` and merged into your branch, retrain and show in the PR: holdout primary score of the full pipeline ≥ 0.62 (target 0.65+), emergency recall ≥ 0.90, and the ladder row.
- `/api/triage` p95 latency with explanations < 300 ms on the laptop.
- All tests green; mypy strict clean; `manifest.yaml`, `reports/*.json`, `model-card.md` committed; binaries not committed (A's README says `python -m nexus train` rebuilds them in a few minutes).
