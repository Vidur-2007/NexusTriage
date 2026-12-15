# Nexus Triage

Clinician-assisting OPD triage assistant for an overloaded district-hospital OPD
(Zenith '26, problem HC-01). For each intake form it returns a triage level 1–5 or **ABSTAIN**
("cannot assess, send to nurse now"), a department, the red-flag codes it found, and an
explanation a nurse can check in seconds. A hard rule floor from the triage primer sits above
the models: no model can make a case less urgent than a rule says it is, and the nurse can
always escalate.

> **Not for clinical use.** All data is synthetic (TalentAP Mega Hackathon 2026 pack). The system
> assists a nurse; it never replaces clinical judgement.

**Status:** Phase 0 skeleton. B/C stages are stubs. The full README (rule 12) arrives in Phase 3.

## Layout

```
README.md  LICENSE  .gitignore
submission/H1_predictions.csv     the scored submission
FULL_CODE/                        all code: backend/ (Python), web/ (React), docs/, results/
```

## Quick start (Python 3.12)

```bash
cd FULL_CODE/backend
uv venv --python 3.12 .venv            # or: python3.12 -m venv .venv
uv pip install -r requirements.txt && uv pip install -e . --no-deps
# Put the official pack's data/ files in FULL_CODE/data/ (gitignored, never committed).
python -m nexus run --split holdout    # scores the 23–29 Aug holdout with the official evaluator
python -m nexus run --input ../data/intake_test.csv --out ../../submission/H1_predictions.csv
pytest                                 # runs offline; data-dependent tests skip without the pack
```

Specs for every part: `FULL_CODE/docs/specs/`. Scores: `FULL_CODE/results/ladder.csv`.

## Licence

MIT (code). The data pack is synthetic and is not redistributed here.
