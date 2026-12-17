# Part B: training, validation and judge Q&A

## Rebuild and run

From `FULL_CODE/backend`, use Python 3.12:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e . --no-deps
python -m nexus train
python -m nexus run --split holdout
python -m nexus.ml.compare
python -m nexus serve
```

Windows activation: `.venv\Scripts\activate`. macOS LightGBM needs `brew install libomp`.
Copy the official synthetic pack's data files into `FULL_CODE/data/`. Data, binaries,
caches and virtual environments remain gitignored. Commit the manifest, reports and code.
A complete five-fold, multi-task model zoo is CPU-heavy; actual training duration is
recorded in `backend/reports/validation.json`, rather than promised as a few minutes.

The driver saves a trusted local checkpoint after fitting. If postprocessing is
interrupted, use the exact saved path:

```sh
python -m nexus.ml.train --resume ../models/cache/<version>-trained.joblib
```

Resume checks the feature fingerprint and reuses fitted models. CatBoost estimators
are stored through native CBM payloads, avoiding an observed repeated-pickle loading
crash. Never load a joblib artifact supplied by an untrusted source.

## Validation design

The original pack fit window is August 3–22. The driver reserves its last three days
for internal model/blend and flag-threshold selection, fitting Part B models on the
remaining days. Five folds grouped by day fit vocabulary, IDF, scaling and SVD inside
each fold. Isotonic calibration uses fit-period OOF predictions; blend/stacker learning
uses cross-fitted calibration. Severity and department heads use multiclass calibrated
ensembles. Per-code flag models use LR/LGBM; rare codes retain lexical rules.

C's committed lexicon was mined across August 3–22, including the internal selection
days. Internal selection results can be optimistic and are not independent tests.
The first two days of the later reporting week calibrate conformal sets; they are
excluded from model selection and from reported conformal coverage. That avoids
calling C's lexicon-mining days independent calibration data. The remaining later days
measure coverage. Temporal exchangeability remains unproven.
OOF refits Part B's learned encoders and models, while C's lexicon stays fixed;
it is not fully cross-fitted validation of upstream lexicon development.

The official scorer reports the full August 23–29 week. Earlier project iterations
already inspected this week, so it remains development evidence. The hidden test
labels are never available. Read each comparison's `period` and `n_scored`: the
internal selection scores and full-week reporting scores cover different visits.

`models.yaml` controls enabled models, the selected emergency method, optional frozen
weights, flag thresholds and explanation budgets. Disabling a model removes it from
task-head prediction as well as emergency votes. A stacker requires its trained model
list; switch to weighted averaging or retrain if that list changes.

The deterministic evidence cache uses joblib, since the shared dependency list has no
parquet engine. Its key includes input content, feature code, A/C feature code and
feature-relevant YAML. Fitted preprocessing never enters this raw-evidence cache.
Cost-policy edits require no model refit; feature-definition edits require rebuilding.

`--final` requires validated, unchanged model choices, freezes those choices and refits
on all labelled visits. It reports no independent holdout score. With no independent
calibration visits left, final-refit conformal sets are disabled rather than claiming
unvalidated coverage. Preserve the validated manifest before the final refit.

## Evidence and checks

Training writes the manifest and `validation.json`, `comparison.csv`, `calibration.json`,
`fairness.json`, `conformal.json`, `surrogate.json`, `ebm.json`, `pdp.json` and
`missed_emergencies.json`. A 200-request API benchmark writes `results/latency.json`,
mirrored to `backend/reports/latency.json`. Its model version must match the manifest.
The generated model card includes measured results and subgroup denominators.

```sh
ruff check .
ruff format --check .
mypy
pytest
```

Tests use a small generated fixture and run offline. They cover feature/prediction
parity, all task heads, grouped-day separation, native SHAP additivity, calibration,
model toggles, rule-floor sensitivity, report generation, artifact integrity and a
complete training/checkpoint-resume path. Missing binaries explicitly produce stub
priors; corrupt or incompatible artifacts fail clearly.

The obsolete ignore on A's training import in `nexus/cli.py` was removed in the separate
integration commit `7f94f0f`. This is a one-line type-check cleanup for A to review at merge.

## Five answers for judges

1. **Why an ensemble?** Learners can make different errors. Candidate selection measures
   the full pipeline's official cost/recall/department/flag score. Extra models earn their
   place through results; a longer model list is not evidence of a better system.
2. **Why isotonic calibration?** The expected-cost decision consumes probabilities.
   OOF calibration checks reliability without fitting on a row's in-sample prediction.
   Reliability curves and Brier scores still need inspection; calibration is not perfection.
3. **Why apply costs after training?** Main learners estimate natural-frequency risk.
   A's explicit cost matrix applies the provided asymmetric penalty and hard safety floor.
   A cost-weighted LightGBM challenger is trained/calibrated and scored separately.
4. **What do conformal sets mean?** They are experimental uncertainty sets fitted on
   separate later calibration visits. Coverage is measured on other dates. These synthetic,
   temporal data do not establish a clinical coverage guarantee or override safety rules.
5. **What does surrogate fidelity mean?** Agreement with a probability-alert threshold,
   not accuracy against patients' true urgency. The depth-four tree does not reproduce
   the safety floor or expected-cost decision. Native model SHAP explains an identified
   raw-margin model; it is not falsely relabelled as SHAP of a calibrated probability blend.

## Frontend integration notes for Phase 4

The model-zoo metrics use the full reporting week. Candidate-comparison rows carry
their own internal-selection `period` and visit count. Native `shap_summary` values
are raw log-odds contributions; the Lab chart caption should use that unit rather
than label them probability contributions. PDP curves are probabilities. The
manifest's `weight_semantics` distinguishes probability mixtures, maxima and stacking.
