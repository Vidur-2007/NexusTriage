# Part B progress: ML ensemble, calibration, XAI (branch `part-b/ml-xai`)

Owned by Part B. Source: `docs/specs/02-PART-B-ML-XAI-SPEC.md` ("Waves", "Acceptance").

## Wave 1 (Phases 1–2)
- [ ] features
- [ ] LGBM + CatBoost + LR for emergency and severity
- [ ] department and flag models
- [ ] isotonic calibration
- [ ] weighted-average blend
- [ ] `predict` / `predict_frame`
- [ ] manifest
- [ ] reasons + SHAP merge
- [ ] `validation.json`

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
