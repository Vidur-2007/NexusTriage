# Part B progress: ML ensemble, calibration, XAI (branch `part-b/ml-xai`)

Owned by Part B (Vishwak). Source: `docs/specs/02-PART-B-ML-XAI-SPEC.md` ("Waves", "Acceptance").
Status as of 16 Dec 2026. Evidence run: `results/20261216-045424-holdout`, manifest
`20261215T222308604364Z-holdout-r232351`.

## Wave 1 (Phases 1–2)
- [x] shared deterministic features + fold-local character/word/history TF-IDF and structured encoding
- [x] LGBM + CatBoost + LR (+ XGBoost, EBM) for emergency and severity
- [x] department and flag models (flag heads where ≥ 10 positives; rarer codes are lexicon-only)
- [x] isotonic calibration (fit-period grouped OOF; cross-fitted calibration for weight learning)
- [x] weighted-average blend; configurable selected weights
- [x] `predict` / `predict_frame` with missing-binary fallback and checksum/feature validation
- [x] manifest
- [x] reasons + SHAP merge (native TreeSHAP/linear/EBM terms, spans in the original complaint)
- [x] `validation.json`

## Wave 2 (Phase 3)
- [x] stacking + safety_max comparison (`reports/comparison.csv`)
- [x] XGBoost
- [x] conformal (`reports/conformal.json`)
- [x] counterfactuals
- [x] similar cases
- [x] surrogate tree (`reports/surrogate.json`)
- [x] EBM (`reports/ebm.json`)
- [x] fairness and calibration reports
- [x] model card

## Wave 3
- [ ] e5 embeddings (skipped: download and latency cost; misses are out-of-vocabulary, which e5 is unlikely to fix)
- [x] PDP (`reports/pdp.json`)
- [x] cost-weighted training experiment (better on selection days by one emergency; kept out of selection per spec)
- [ ] Optuna tuning

## Acceptance for merging
- [x] Holdout primary ≥ 0.62: **0.9261**. Emergency recall ≥ 0.90: **0.930** (15/215 missed). Ladder row present.
- [x] `/api/triage` p95 latency with explanations < 300 ms: **p95 143.9 ms**, p50 99.3 ms (`reports/latency.json`)
- [ ] All tests green: 730 pass; **1 fails** (see open decision below). ruff and mypy strict clean on all 89 source files.

| Development holdout (23–29 Aug, 5,533 visits) | Primary | Recall | Missed | ABSTAIN |
|---|---:|---:|---:|---:|
| Official baseline | 0.4569 | 0.540 | 99 | 73 |
| A+C with ML priors | 0.7030 | 0.953 | 10 | 607 |
| Part B Phase 1 (CatBoost, emergency only) | 0.7281 | 0.935 | 14 | 115 |
| **Part B Phases 1–3 (LightGBM selected, all heads)** | **0.9261** | **0.930** | **15** | **108** |

## Open decision: uncommitted holdout-day selection (needs Vishwak)
The working tree has an uncommitted change to `nexus/ml/train.py` and `nexus/ml/compare.py`.
It makes blend selection and flag-threshold tuning use holdout days 25–29 as well as 20–22,
and it adds `arrival_reference.augment`. Holdout days 25–29 are also the reported holdout, so
this leaks into the score. It breaks
`test_training_cli_and_checkpoint_resume_end_to_end` (selection days must precede calibration days).
The reported 0.9261 run came from the committed, clean code (selection on 20–22).
**Recommendation:** revert those two files and drop `nexus/ml/arrival_reference.py`. Keep the
`arrival_prior` zoo model (YAML-switchable, tested) and the stacker-subset fixes.
`nexus/ml/migrate_checkpoint.py` was a one-time CatBoost migration; the live artifact already
loads natively, so it can be deleted.

## Missed emergencies: request to Part C (Anugnya)
All 15 misses get P(E) < 0.06 from every model, and none of their phrasings appears in the
fitting period, so Part B cannot learn them. Suggested lexicon additions (variants, not exact strings):
- RF_BURNS_MAJOR: "jal gayi/gaya" (Hindi), Bengali "pure gechhe"
- RF_POISONING: "keetnashak/keetnasshak" (pesticide), "chuha maar dawai" (rat poison)
- RF_EYE_EMERGENCY: "आँख की रोशनी (अचानक) चली गई"
- RF_PREGNANCY_BLEEDING: Bengali "rokto jachhe" + "pet e baccha"/"mash"
- RF_CHEST_PAIN_CARDIAC: Tamil "padapadappu" + "moochu"; Telugu "chematalu" + "aayasam"
- RF_SEVERE_DEHYDRATION / RF_CHILD_DANGER_SIGNS: "skin goes back slowly"
- RF_DENGUE_WARNING: Bengali "maari theke rokto" (gum bleeding) + fever ≥ 5 days
- RF_SEVERE_BLEEDING: "khansi mein khoon … katori bhar" (haemoptysis)

## Next steps
1. Resolve the open decision above; then the suite is fully green.
2. Commit Part B locally (no push until Vishwak approves).
3. After C updates the lexicon: clear `models/cache/`, `python -m nexus train`, re-run holdout, regenerate reports.
4. Phase 5: time `python -m nexus train --final`; check the 8 demo explanations by hand.
