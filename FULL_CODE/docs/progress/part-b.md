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
- [x] All tests green: **731 pass**, 1 xpass; ruff and mypy strict clean (87 source files).

| Development holdout (23–29 Aug, 5,533 visits) | Primary | Recall | Missed | ABSTAIN |
|---|---:|---:|---:|---:|
| Official baseline | 0.4569 | 0.540 | 99 | 73 |
| A+C with ML priors | 0.7030 | 0.953 | 10 | 607 |
| Part B Phase 1 (CatBoost, emergency only) | 0.7281 | 0.935 | 14 | 115 |
| **Part B Phases 1–3 (LightGBM selected, all heads)** | **0.9261** | **0.930** | **15** | **108** |

## Resolved: holdout-day selection (16 Dec)
An uncommitted change selected the blend and tuned flags on holdout days 25–29, which are also
the reported days. With Vishwak's approval it was reverted, and the one-time helpers
`arrival_reference.py` and `migrate_checkpoint.py` were deleted. Selection stays on 20–22.
The `arrival_prior` zoo model (YAML-switchable, tested) and the stacker-subset fixes were kept.

## Phase 5 checks (16 Dec)
- All 8 demo cases return the expected level, department and flags through `POST /api/triage`
  (103–262 ms each, in-process, including explanation).
- Explanations rewritten for nurses: model lines now read e.g. "Model (lightgbm) raised emergency
  risk: 1 red-flag phrase matched (+9.32 log-odds)" instead of raw feature names. Counterfactuals
  use cleaned units ("temperature 39.3 °C → 37 °C" instead of "temp_c: 102.7 → 37").
- Complaint highlights come from lexicon spans. The emergency model's text features are 2–5
  character fragments, so only word-length (≥ 4 chars) fragments may carry a highlight span.
- Explanations merge every active model's native contributions, weighted by blend weight
  (summed in log-odds, merged by plain label). Reasons end with "N of 5 similar past visits
  were emergencies", then the cost line.
- `python -m nexus train --final`: still running when this branch was pushed (over 15 min on this Mac;
  the holdout run took about 5 min). The time will be recorded in a follow-up commit.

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
1. Send the lexicon list above to Anugnya (Part C).
2. After C's lexicon is on main: `git merge origin/main`, clear `models/cache/`, `python -m nexus train`,
   re-run `python -m nexus run --split holdout`, regenerate reports and the model card.
3. When Vishwak approves: push `part-b/ml-xai`, open the Part B PR, then notify Vidur (A) and Murari (D).

## Integration notes (17 Dec, on `integration/final`, by the integration laptop)
- Holdout retrain on main (Windows laptop, 2.9 h): primary **0.9290**, recall 0.935 (14/215 missed), ABSTAIN 107.
  The 20–22 Aug selection tied (lightgbm vs weighted_average, both 0.948 in your table) and picked
  **weighted_average** here, so `config/models.yaml`, `models/manifest.yaml`, `reports/*` and the model card were
  regenerated from that run. Your 0.9261 lightgbm row stays in the ladder.
- Latency on this laptop: p95 **1.05 s** with explanations (yours: 144 ms). Every enabled model is evaluated even at
  weight 0 (`TaskHead.predict`), and `tasks.prepare` / `registry.cat_frame` / isotonic calibration dominate. Worth
  a look: pass the active (weight > 0) models, or cache the categorical frame.
- The suggested lexicon phrases were not added: none occurs in the fit period, so they need a speaker's
  confirmation first (they came from holdout misses).

## Improvement round 1 (17 Dec, branch `improve/round-1`, by the integration laptop)
- **Latency:** `tasks.PreparedInputs` builds each input representation lazily, once per request; `TaskHead.predict`
  skips zero-weight models; isotonic calibration uses `np.interp`; SHAP feature names and the similar-case index
  are cached. Outputs are identical to before (only ties among equally similar cases can reorder).
  API p50 809 → 123 ms, p95 1052 → 237 ms (`results/latency.json`).
- **Cost-weighted LightGBM** is now an ordinary emergency-blend member (`cost_weighted_lightgbm` in
  `config/models.yaml`); its weight is learned from OOF like the others (0.173 this run). The separate
  `experiments.cost_weighted` candidate is off. Training also saves `models/cache/<version>-oof.joblib`
  (OOF calibrated probabilities per model), so future changes can be compared on 3–19 Aug without the holdout.
- **Holdout retrain** (2.1 h): the 20–22 Aug selection picked **safety_max**. Holdout primary **0.9387**
  (was 0.9290), recall 0.958 (9/215 missed, was 14), red-flag F1 0.953 (was 0.930), department accuracy 0.965
  (was 0.968), ABSTAIN 125 (was 107; all 99 unassessable caught). Read once, after the last change.
- Two tests in `tests/ml/test_training.py` were updated: the vote set now includes `cost_weighted_lightgbm`,
  and the single-model test sets `blend_method: weighted_average` itself instead of relying on the committed
  `config/models.yaml` (which now says `safety_max`, and `safety_max` ignores weights).

## Pre-demo fixes (18 Dec, branch `fix/pre-demo`, by the integration laptop)
- `feature_signature` now hashes file contents with CRLF converted to LF, so a Windows checkout
  (`core.autocrlf=true`) and a Linux/macOS clone of the same commit give the same signature. Before this, every
  other machine or fresh clone rejected the bundle with "retrain models". The holdout bundle
  `20261217T145603719272Z-holdout` was re-signed in place (signature and `artifact_sha256` updated in the
  manifest; the model objects are unchanged) and still scores 0.9387 on the holdout. `FULL_CODE/.gitattributes`
  now pins LF for source and config files.
- **Final models** (`python -m nexus train --final`, 3.6 h): refitted on all of August (3–29 Aug) with the
  blend method and weights fixed from the holdout manifest, as the Part A integration phase describes. Version
  `20261217T191212396681Z-final`; audit in `reports/final_training.json`. Before replacing the holdout bundle,
  its holdout score was re-checked: primary 0.9387, recall 0.958 (206/215), above the 0.62 / 0.90 bars
  (`results/20261218-003639-holdout`). The final bundle has trained on the holdout week, so it has no honest
  holdout number of its own; the numbers we quote stay the holdout bundle's. The old manifest and bundle are
  kept in `models/backup/` (gitignored).
- **Demo serves the holdout bundle again** (18 Dec, branch `docs/readme`): with the final manifest every result
  showed "Low confidence" (conformal sets are disabled after the final refit, so the band is always Low) and
  `/lab` was empty (the final manifest has no comparison, SHAP summary, surrogate, EBM, PDP, conformal or latency).
  `models/manifest.yaml` points at `20261217T145603719272Z-holdout` again, byte-for-byte the committed holdout
  manifest, so every number the app shows matches the models answering. The submission CSV stays from the final
  models (`20261217T191212396681Z-final`; its manifest is in tag `v1.0-prototype` and `reports/final_training.json`).
  All 8 demo cases pass on the holdout models.
