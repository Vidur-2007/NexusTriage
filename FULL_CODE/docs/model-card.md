# Nexus Triage model card

Version: `20261217T145603719272Z-holdout`. Generated 2026-12-17T17:03:09+00:00.

## Intended use and limits

A clinician-assisting synthetic-data hackathon prototype. It is not clinically validated,
not for real patient care, and must never diagnose or make autonomous treatment decisions.
A nurse/clinician reviews outputs and can escalate. An unassessable visit goes to a nurse.

## Data and training

Only the supplied synthetic HC-01 pack is used. Actual fitting dates:
2026-08-03T08:00:51 to 2026-08-19T13:54:26 (13557 visits).
Reserved conformal-calibration days: 2026-08-23, 2026-08-24
(1399 visits). Those days are excluded from fitting every base
model, text vocabulary, SVD, calibrator and stacker. Development evaluation uses August
23–29. Hidden test labels are unavailable and unused.

Five folds grouped by day within the fitting portion produce OOF probabilities.
Preprocessing is fitted separately within every fold. Isotonic calibrators fit OOF
scores. Cross-fitted calibration feeds nonnegative weighted blending and the stacker.
These OOF estimates condition on C's previously developed fixed lexicon; they are not
fully cross-fitted validation of that upstream feature-engineering process.
Severity and department heads use calibrated multiclass models; red flags use LR/LGBM
where at least the configured minimum positives exist. Rarer flags retain lexicon rules.
Costs are applied by Part A's explicit decision module, after its hard safety floor.

Models: logreg, lightgbm, catboost, xgboost, cost_weighted_lightgbm, ebm.
Selected method: **safety_max**.
Selection compared the official full-pipeline development score while preferring the
configured emergency-recall requirement. Internal selection/flag-tuning dates were
2026-08-20, 2026-08-21, 2026-08-22. C's fixed lexicon was mined
over the original August 3–22 fit period, which includes those internal selection
days; internal estimates can therefore be optimistic. Conformal calibration is later
than C's mining period, and coverage excludes its calibration days. Coverage evaluation
dates: 2026-08-25, 2026-08-26, 2026-08-27, 2026-08-28, 2026-08-29 (4134 visits).
The full August 23–29 reporting week has been examined in earlier project iterations;
these remain development results, not an independent external test or clinical validation.

## Measured development results

- Official primary score: **0.938693**.
- Emergency recall: **0.958140**, including ABSTAIN nurse referrals.
- Missed emergencies: **9 / 215**.
- ABSTAIN: **125 / 5533**.
- Department accuracy: 0.965052.
- Red-flag micro-F1: 0.953347.
- Total safety cost: 610.5.

Local POST /api/triage benchmark over 200 requests: p50 123.14 ms, p95 236.88 ms. Mode: in-process ASGI (TestClient), temp database; explanations and queue/audit writes enabled.

The original A+C pipeline with ML priors scored 0.702954, recall 0.953488 and missed
10 emergencies on the same development period. Current additional misses relative
to that reference: **-1**. A higher aggregate score alone
must never be presented as higher emergency safety.

## Uncertainty and explanations

Split-conformal alpha is 0.1; measured development coverage is
0.9047, average set size 0.915. Temporal
exchangeability is unproven, so these numbers do not guarantee clinical coverage.
Sets group levels 1/2 as emergency and do not override mandatory safety rules.

Reasons come from the actual rule trace, lexical matches, named native model
contributions and the exact expected-cost decision. Native tree/linear/EBM SHAP
values are on the identified model's raw log-odds scale. They are not falsely summed
as SHAP of a nonlinear calibrated probability mixture. For stacking, the displayed
linear contributions describe the fitted stacker's actual meta-feature log-odds.
Counterfactuals rerun edited inputs through the full safety pipeline, report changed
rule floors, and are input-sensitivity examples, never treatment recommendations.
Nearest cases come only from synthetic fitting visits. The surrogate approximates
an explicit probability alert; it does not replace rules or the cost-based decision.

## Subgroup checks

Recall gaps over five percentage points below overall are flagged. Null recall means
no emergencies were observed. Groups with fewer than 20 emergencies are marked in
`fairness.json`; sparse groups cannot establish fairness or parity.

| Dimension | Group | Emergencies | Recall | ABSTAIN | Flagged gap |
|---|---|---:|---:|---:|---|
| age_band | <12y | 4 | 0.750 | 0.028 | True |
| age_band | <15y | 3 | 1.000 | 0.044 | False |
| age_band | <16y | 4 | 1.000 | 0.016 | False |
| age_band | <1y | 7 | 1.000 | 0.022 | False |
| age_band | <3m | 5 | 1.000 | 0.000 | False |
| age_band | <5y | 20 | 0.950 | 0.020 | False |
| age_band | <8y | 5 | 0.800 | 0.013 | True |
| age_band | >=16y | 167 | 0.964 | 0.023 | False |
| sex | F | 108 | 0.963 | 0.025 | False |
| sex | M | 107 | 0.953 | 0.020 | False |
| sex | Other | 0 | — | 0.000 | False |
| language | bn-latn | 8 | 0.750 | 0.000 | True |
| language | en | 46 | 0.957 | 0.010 | False |
| language | hi-deva | 15 | 0.933 | 0.000 | False |
| language | hinglish | 124 | 0.968 | 0.004 | False |
| language | mr-latn | 4 | 1.000 | 0.006 | False |
| language | ta-latn | 9 | 1.000 | 0.019 | False |
| language | te-latn | 4 | 1.000 | 0.000 | False |
| language | unknown | 5 | 1.000 | 0.583 | False |
| arrival_mode | ambulance-referred | 31 | 1.000 | 0.029 | False |
| arrival_mode | brought by family | 90 | 0.967 | 0.048 | False |
| arrival_mode | walk-in | 94 | 0.936 | 0.019 | False |
| vitals_missing | 0 | 108 | 0.981 | 0.006 | False |
| vitals_missing | 1 | 85 | 0.918 | 0.003 | False |
| vitals_missing | 2+ | 22 | 1.000 | 0.184 | False |

## Failure modes and reproduction

Atypical or incomplete complaints, implausible/missing vitals, negation/language errors
and rare red flags remain limitations. Training and development data are synthetic;
real-world generalisation has not been established. Inspect `missed_emergencies.json`.
The system must never lower the urgency required by a safety rule, invent a reason,
or treat absent model files as trained inference.

Use Python 3.12, install the committed requirements and the local backend package,
put the synthetic pack in `FULL_CODE/data/`, and run `python -m nexus train` from
`FULL_CODE/backend`. On macOS install `libomp`. Model binaries and data remain
uncommitted; the manifest identifies artifacts by version and checksum. Missing
binaries produce an explicit stub result. Feature-definition changes require retraining.

See `validation.json`, `comparison.csv`, `calibration.json`, `fairness.json`,
`conformal.json`, `surrogate.json`, `ebm.json`, `pdp.json` and `latency.json` under
`FULL_CODE/backend/reports/` for measured evidence. Latency is measured separately
after training; do not reuse an earlier model version's benchmark.
