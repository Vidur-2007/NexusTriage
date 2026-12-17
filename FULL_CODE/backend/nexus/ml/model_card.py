"""Generate the reviewable model card from measured reports; no placeholder metrics."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from nexus.config import FULL_CODE_DIR


def write_card(manifest: dict[str, Any], report: dict[str, Any], fairness: dict[str, Any]) -> None:
    score = report["official_full_pipeline"]
    conformal = report["conformal"]
    latency = report.get("latency")
    latency_text = (
        f"Local POST /api/triage benchmark over {latency['n']} requests: p50 {latency['p50_ms']} ms, "
        f"p95 {latency['p95_ms']} ms. Mode: {latency['mode']}; explanations and queue/audit writes enabled."
        if latency
        else "API latency has not yet been measured for this model version."
    )
    rows = [
        "| Dimension | Group | Emergencies | Recall | ABSTAIN | Flagged gap |",
        "|---|---|---:|---:|---:|---|",
    ]
    for group in fairness["groups"]:
        recall = "—" if group["recall"] is None else f"{group['recall']:.3f}"
        abstain = "—" if group["abstain_rate"] is None else f"{group['abstain_rate']:.3f}"
        rows.append(
            f"| {group['dimension']} | {group['group']} | {group['n_emergencies']} | {recall} | {abstain} | {group['flagged']} |"
        )
    text = f"""# Nexus Triage model card

Version: `{manifest["version"]}`. Generated {datetime.now(UTC).isoformat(timespec="seconds")}.

## Intended use and limits

A clinician-assisting synthetic-data hackathon prototype. It is not clinically validated,
not for real patient care, and must never diagnose or make autonomous treatment decisions.
A nurse/clinician reviews outputs and can escalate. An unassessable visit goes to a nurse.

## Data and training

Only the supplied synthetic HC-01 pack is used. Actual fitting dates:
{manifest["training_start"]} to {manifest["training_end"]} ({manifest["training_rows"]} visits).
Reserved conformal-calibration days: {", ".join(manifest["calibration_days"])}
({manifest["calibration_rows"]} visits). Those days are excluded from fitting every base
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

Models: {", ".join(m["name"] for m in manifest["models"])}.
Selected method: **{manifest["options"].get("selection_candidate", manifest["blend_method"])}**.
Selection compared the official full-pipeline development score while preferring the
configured emergency-recall requirement. Internal selection/flag-tuning dates were
{", ".join(manifest["options"].get("selection_days", []))}. C's fixed lexicon was mined
over the original August 3–22 fit period, which includes those internal selection
days; internal estimates can therefore be optimistic. Conformal calibration is later
than C's mining period, and coverage excludes its calibration days. Coverage evaluation
dates: {", ".join(conformal["evaluation_days"])} ({conformal["n_evaluation"]} visits).
The full August 23–29 reporting week has been examined in earlier project iterations;
these remain development results, not an independent external test or clinical validation.

## Measured development results

- Official primary score: **{score["primary_score"]:.6f}**.
- Emergency recall: **{score["emergency_recall"]:.6f}**, including ABSTAIN nurse referrals.
- Missed emergencies: **{score["n_missed_emergencies"]} / {score["n_true_emergencies"]}**.
- ABSTAIN: **{score["n_abstain"]} / {score["n_scored"]}**.
- Department accuracy: {score["department_accuracy"]:.6f}.
- Red-flag micro-F1: {score["red_flag_micro_f1"]:.6f}.
- Total safety cost: {score["team_cost"]}.

{latency_text}

The original A+C pipeline with ML priors scored 0.702954, recall 0.953488 and missed
10 emergencies on the same development period. Current additional misses relative
to that reference: **{score["n_missed_emergencies"] - 10}**. A higher aggregate score alone
must never be presented as higher emergency safety.

## Uncertainty and explanations

Split-conformal alpha is {conformal["alpha"]}; measured development coverage is
{conformal["coverage"]:.4f}, average set size {conformal["avg_set_size"]:.3f}. Temporal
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

{chr(10).join(rows)}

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
"""
    (FULL_CODE_DIR / "docs" / "model-card.md").write_text(text, encoding="utf-8")
