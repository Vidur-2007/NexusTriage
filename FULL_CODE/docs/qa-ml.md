# Part B development and handoff

## Local setup (macOS)

From `FULL_CODE/backend`, use Python 3.12, not the system Python 3.15:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e . --no-deps
```

LightGBM on macOS also requires the OpenMP runtime: `brew install libomp`.
Copy the official synthetic pack's `data/` contents into `FULL_CODE/data/`.
Keep that data, cached evidence, virtual environments and model binaries out of Git.

## Phase 1 commands

```sh
python -m nexus train
python -m nexus run --split holdout
python -m nexus.ml.compare
pytest tests/ml
ruff check .
ruff format --check .
mypy
```

Training creates grouped OOF predictions inside August 3–22, fits isotonic calibrators,
learns nonnegative emergency-model weights and evaluates August 23–29. It publishes
`models/manifest.yaml`, gitignored `models/<version>/bundle.joblib`, and reports under
`backend/reports/`. No hidden test labels are available or used. The holdout is a
development set, not an independent clinical validation set.

The deterministic evidence cache uses joblib rather than parquet because the shared
dependency list has no parquet engine. It is keyed by input content, feature code,
text/vitals/rules code and the feature-relevant YAML. Learned preprocessing is fitted
inside every fold; neither vocabulary nor IDF is fitted on the holdout. Cost changes
do not invalidate features or require retraining. Feature code/lexicon changes do.

`models.yaml: blend_weights` can freeze a holdout-selected candidate without retraining
the estimators. The current selection is CatBoost weight 1, LR/LightGBM weight 0,
because CatBoost achieved the highest full-pipeline development primary score.
The artifact preserves the originally learned OOF weights. The comparison command
uses temporary configuration copies and isolated subprocesses; it never changes the
working config, and it refuses to evaluate a final model trained on holdout visits.

On a fresh clone the committed manifest can exist without its binaries. In that case
inference explicitly returns `blend_method="stub"`, version `stub` and the original
arrival-mode priors. Corrupt artifacts and feature mismatches raise errors instead of
silently using a model trained on a different feature definition.

`--final` requires an existing validated holdout manifest and unchanged model options.
It freezes the selected blend weights, refits on all labelled August visits and does
not claim a new independent holdout score. Preserve the validated manifest before final training.

## Shared-file integration request for Part A

Once `nexus.ml.train` exists, `FULL_CODE/backend/nexus/cli.py` line 181 contains an
obsolete `# type: ignore[attr-defined]`. Strict mypy flags it as `unused-ignore`.
Part A owns that file. The separate contract change is simply:

```diff
-        from nexus.ml import train  # type: ignore[attr-defined]  # Part B delivers nexus.ml.train
+        from nexus.ml import train
```

This is needed for repository-wide mypy/CI. Part B's modules can be checked separately
with `mypy nexus/ml --follow-imports=silent`; that is not a replacement for the full CI check.

## Questions and limitations

- Why an ensemble? Different learners can make different errors. Keep a blend only if
  its measured performance supports it; a longer model list is not inherently better.
- Why calibration? A's expected-cost decision consumes probabilities, so probability
  reliability matters alongside ranking. Isotonic calibration is learned from OOF scores.
- Why not cost-weight training? The main fit estimates probabilities; the provided
  asymmetric costs are applied explicitly by A's decision module.
- What is completed in Phase 1? Emergency prediction, its calibration/blending, shared
  features, model loading and basic validation/calibration reports.
- What is not completed? Learned severity, department and red-flag models; stacking;
  SHAP and other advanced explanations; conformal sets; fairness reports and API latency acceptance.
- Are explanation contributions automatically additive for the final probability blend?
  No. Averaging component log-odds SHAP values does not generally explain a calibrated
  probability average. Later explanations must identify which model and scale they describe.
- Is this clinically validated? No. This is a synthetic-data hackathon assistant with
  human review. Its measured scores cannot establish real-world safety or diagnostic ability.
