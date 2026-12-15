# Part B progress: ML ensemble, calibration, XAI (branch `part-b/ml-xai`)

Owned by Part B. Source: `docs/specs/02-PART-B-ML-XAI-SPEC.md` ("Waves", "Acceptance").

## Wave 1 (Phases 1–2)
- [x] shared deterministic features + fold-local character/word/history TF-IDF and structured encoding
- [ ] LGBM + CatBoost + LR for emergency and severity
- [ ] department and flag models
- [x] isotonic calibration (fit-period grouped OOF; cross-fitted calibration for weight learning)
- [x] weighted-average blend; configurable selected weights; safety-max comparison
- [x] `predict` / `predict_frame` with missing-binary fallback and checksum/feature validation
- [x] manifest
- [ ] reasons + SHAP merge
- [x] `validation.json` (emergency and official full-pipeline scores; other tasks explicitly pending)

## Wave 2 (Phase 3)
- [ ] stacking + safety_max comparison
- [ ] XGBoost
- [ ] conformal
- [ ] counterfactuals
- [ ] similar cases
- [ ] surrogate tree
- [ ] EBM
- [ ] fairness and calibration reports
- [ ] model card

## Wave 3
- [ ] e5 embeddings
- [ ] PDP
- [ ] cost-weighted training experiment
- [ ] Optuna tuning

## Acceptance for merging
- [ ] After C's merge: holdout primary ≥ 0.62 (target 0.65+), emergency recall ≥ 0.90, ladder row
- [ ] `/api/triage` p95 latency with explanations < 300 ms
- [ ] All tests green; mypy strict clean; manifest.yaml, reports/*.json, model-card.md committed

## Development checkpoint — 16 December 2026

Phase 0 complete locally: Python 3.12 environment, exact pinned dependencies, editable
install, macOS libomp, official synthetic pack copied into the gitignored data directory.
Branch `part-b/ml-xai` fast-forwarded to main `be4e140` before implementation, including real C features.

Phase 1 emergency training and inference implemented. All three reference models train
using five folds grouped by day within August 3–22. Preprocessing is fitted independently
in every fold. Model binaries/caches remain gitignored. Training took about 311 seconds
for the first full run on this Mac. `python -m nexus train` works end to end.

| Development holdout configuration | Primary | Emergency recall | Missed emergencies | ABSTAIN |
|---|---:|---:|---:|---:|
| A+C with original ML priors | 0.702954 | 0.953488 | 10 | 607 |
| Learned weighted average | 0.724588 | 0.930233 | 15 | 118 |
| Safety-max | 0.726443 | 0.939535 | 13 | 150 |
| Logistic regression alone | 0.725201 | 0.934884 | 14 | 123 |
| LightGBM alone | 0.724588 | 0.930233 | 15 | 118 |
| **Selected CatBoost** | **0.728069** | **0.934884** | **14** | **115** |

All are the full A+C+B pipeline over 5,533 holdout visits, using the official scorer.
CatBoost is selected by the highest development primary score; config gives it weight
1, with LR/LGBM retained as zero-weight references. `reports/comparison.csv` records exact
scores and run IDs. The learned OOF weights are preserved separately in the manifest.

**Unresolved safety regression:** selected CatBoost misses four more emergencies than
the original priors. Do not present the higher aggregate score as improved emergency
safety. Inspect those misses and improve severity/abstention behavior in Phase 2.
This is a development checkpoint, not a merge-ready Part B delivery.

Inference benchmark: 200 holdout POST requests through in-process ASGI with queue/audit
writes; p50 13.63 ms, p95 14.98 ms. Current explanations are still the original rule trace;
the advanced-XAI latency acceptance remains unchecked. Evidence: `backend/reports/latency.json`.

Checks: 15 new offline ML tests pass. The final full backend suite passed with 713 tests
and one unexpected pass in 41 seconds. Ruff check/format and
Part B strict mypy pass. Full mypy has one error: the obsolete ignore on A's CLI import
at `backend/nexus/cli.py:181`. Exact separate contract fix is documented in `docs/qa-ml.md`.
LR reached its 500-iteration limit in the full run; it is not used in the selected prediction.

Next: learned severity, department and red-flag tasks; inspect missed emergencies;
then SHAP/explanations, fairness and the remaining acceptance work. No submission
regeneration, PR merge or external push has been performed for this checkpoint.
