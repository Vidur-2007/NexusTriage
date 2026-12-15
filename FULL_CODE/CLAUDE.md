# Nexus Triage: Claude Code guide

Clinician-assisting OPD triage for Zenith '26 (HC-01): one intake form → level 1–5 or ABSTAIN,
department, red-flag codes and a nurse-checkable explanation. Rules floor + ML + expected-cost decision.
Synthetic data only; not for clinical use.

## Before coding
- Read `docs/specs/00-MASTER-SPEC.md`, then your part spec (`01`…`04`), then `docs/progress/part-<x>.md`.
- Every number you quote comes from `tools/evaluate_official.py` on the holdout (23–29 Aug).

## Ownership rule (keeps the four branches conflict-free)
- Each branch edits ONLY the files its part owns (master spec Section 5; part spec "Files you own").
- **Never edit files another part owns.** Need a change there? Ask that part.
- Shared files (`nexus/contracts.py`, `pyproject.toml` deps, `config/paths.yaml`) change only via a
  small "contract PR" to `main` that Part A merges; then every branch runs `git merge main`.
- Commit messages: imperative, prefixed with the part (`A: add PALS hypotension rule`).
- Never commit `FULL_CODE/data/`, model binaries, `.env`.

## Commands (run from `FULL_CODE/backend`)
Setup (Python 3.12; `uv` shown, plain `python -m venv` + `pip` also works):
    uv venv --python 3.12 .venv
    uv pip install -r requirements.txt && uv pip install -e . --no-deps
Data: copy the official pack's `data/*` into `FULL_CODE/data/` (gitignored).
Activate: `.venv\Scripts\activate` (Windows) or `source .venv/bin/activate` (Linux/macOS).
Checks (CI runs the same):
    ruff check . && ruff format --check . && mypy && pytest
Run:
    python -m nexus run --split holdout          # writes results/<run_id>/score.json + ladder row
    python -m nexus baseline                     # official baseline on the holdout (ladder row 0)
    python -m nexus serve                        # API on http://127.0.0.1:8000/api (docs at /docs)
    python -m nexus run --input ../data/intake_test.csv --out ../../submission/H1_predictions.csv

## Code rules
- One public function per module, full type hints, docstring naming the primer section.
- Thresholds and costs live in `config/*.yaml`, never in code. `logging`, not `print`, in library code.
- `mypy --strict` clean on `nexus/`; tests run offline in < 3 min (synthetic fixture in `tests/conftest.py`).
