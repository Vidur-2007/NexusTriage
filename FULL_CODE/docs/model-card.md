# Nexus Triage — Phase 1 development model card

Clinician-assisting research prototype for the synthetic HC-01 OPD triage task.
Not for clinical use or autonomous diagnosis. A nurse or clinician remains responsible
for assessment, escalation and the final action.

## Current implementation

Emergency probability is learned using logistic regression, LightGBM and CatBoost.
The sparse models use complaint character/word TF-IDF, condition/medicine text and
structured evidence. CatBoost uses native text, categorical and numeric inputs.
Input evidence comes from Part A's vital cleaning/rules and Part C's language analysis.

Five folds grouped by arrival day within August 3–22 provide OOF probabilities for
isotonic calibration. Blend weights are nonnegative, sum to one, and are fitted using
cross-fitted calibrated scores from that fitting period. Fold-local preprocessing
prevents vocabulary/IDF leakage into August 23–29, the development holdout.

The current development configuration selects CatBoost alone after comparing the
official full-pipeline score. The other models remain visible with zero decision
weight. OOF blend weights are retained separately for reproducible comparison.

The final priority is selected by Part A's cost decision subject to its hard safety floor.
The model cannot make a visit less urgent than that floor. A's unassessable gate can
send the visit to a nurse through ABSTAIN.

## Reproduction and evidence

Use Python 3.12 and the committed requirements. Place the synthetic pack in
`FULL_CODE/data/`, then run `python -m nexus train` from `FULL_CODE/backend`.
On macOS install `libomp` for LightGBM. Model binaries stay local and are rebuilt by
training; the manifest records the version, checksum, configuration and training dates.

The authoritative measured results are `backend/reports/validation.json` and its
matching model version in `models/manifest.yaml`. Calibration bins are in
`backend/reports/calibration.json`. No performance number in an example API payload
or UI mock is evidence of achieved model performance.

## Limitations and pending work

The selected configuration scored approximately 0.7281 on 5,533 development holdout
visits, with emergency recall 0.934884 (201/215 caught), 14 missed emergencies and
115 ABSTAIN referrals. The original A+C pipeline with ML priors scored 0.702954 but
missed only 10 emergencies. This safety regression is unresolved. The comparison uses
the same development holdout for selection, so it is not an independent generalization estimate.

Logistic regression reached the configured iteration limit during full training.
It is retained for comparison and has zero selected weight. The measured API p95
was 14.98 ms over 200 in-process ASGI requests with queue/audit writes and the current
rule-trace explanation. This does not establish latency for the pending advanced explanations.

Only the emergency task is learned in Phase 1. Severity uses fitting-period class
priors; department and red-flag behavior primarily use A+C's existing routing and
rules/lexicon. Advanced explanations and subgroup/fairness evaluation are pending.
The model currently retains the rule-trace explanation provided by the original pipeline.

Holdout development results do not establish clinical safety, fairness or robustness
to different hospitals/languages. Blank or atypical complaints and unreliable vitals
remain failure modes. Emergency recall includes ABSTAIN referrals and must be read
alongside nurse-referral rate, missed-emergency counts and cost breakdown.

If binaries are missing, the application explicitly uses stub priors. If input feature
definitions change, retrain before inference. The prototype must never claim that a
stub prediction is learned inference or invent model explanations.
