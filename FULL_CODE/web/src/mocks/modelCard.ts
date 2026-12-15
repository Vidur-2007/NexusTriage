/** Mock of GET /api/model-card until Part B commits docs/model-card.md. */
export const MODEL_CARD = `# Nexus Triage model card (mock)

> Mock content served by MSW. The real card is \`docs/model-card.md\`, written by Part B with the trained models.

## Intended use
Clinician-assisting OPD triage suggestion. The triage nurse decides. **Synthetic data only; not for clinical use.**

## Training data and split
Synthetic OPD intake forms from the Zenith '26 HC-01 pack. Train: 1 Aug – 22 Aug. Holdout: 23 – 29 Aug.

## Models and blend
| Model | Task | Blend weight |
|---|---|---|
| LightGBM | P(emergency) | 0.40 |
| CatBoost | P(emergency) | 0.35 |
| XGBoost | P(emergency) | 0.25 |
| Logistic regression | P(emergency) | shown, not voting |
| EBM (glass box) | P(emergency) | shown, not voting |

Isotonic calibration on out-of-fold predictions; expected-cost decision in \`decide.py\` with the scorer's own costs.

## Metrics (holdout)
See the Safety page: every number there comes from \`tools/evaluate_official.py\`.

## Fairness
Emergency recall and abstain rate by age band, sex, language, arrival mode and missing vitals. Groups more than 5 points below overall recall are flagged.

## Known failure modes
- Atypical chest-pain wording ("gas", "acidity") in older diabetics.
- Blank or administrative complaints ("OPD") on true emergencies: the system abstains (sends to the nurse) rather than guessing.
- Implausible vitals (SpO2 999, pulse 722): never guessed; the nurse is asked to re-measure.

## What the system must never do
- Lower a level below what a hard rule allows.
- Decide without a nurse: every suggestion can be escalated; de-escalation needs a doctor and a reason.
`
