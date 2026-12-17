# Nexus Triage

Clinician-assisting OPD triage for an overloaded district-hospital outpatient department
(Zenith '26, problem HC-01). For each intake form it returns, in well under a second:

- a triage level **1–5**, or **ABSTAIN** ("cannot assess: send to the nurse now");
- one of the 13 departments;
- the `RF_` red-flag codes it found;
- an explanation a nurse can check in seconds: which rule fired, which words in the complaint
  mattered, what the models think, and why the chosen level is the cheapest safe one.

A hard rule floor from the triage primer sits above the models. **No model can make a case less urgent than
a rule says it is, and the nurse can always escalate.** The final choice is an expected-cost calculation
that uses the official evaluator's own costs (a missed emergency costs 20, ABSTAIN 1.5), so the system says
"send to nurse now" when that is the cheapest safe answer.

> **Clinician-assisting, not a medical device.** Nexus Triage suggests; the triage nurse decides. It has not
> been clinically validated and must not be used on real patients.
>
> **Synthetic data only.** Every record in this project comes from the synthetic TalentAP Mega Hackathon 2026
> data pack. No real patient data is used, stored or shipped. The pack itself is not redistributed here.

## Contents

1. [What is in the repository](#what-is-in-the-repository)
2. [Setup](#setup) (Windows, macOS/Linux)
3. [Where the data goes](#where-the-data-goes)
4. [Run, score, train, test](#run-score-train-test)
5. [Start the app](#start-the-app) (Docker, or without Docker)
6. [Results](#results)
7. [How it works](#how-it-works)
8. [API](#api)
9. [Limits](#limits)
10. [Packaging the submission](#packaging-the-submission)

## What is in the repository

```
README.md  LICENSE  .gitignore
submission/H1_predictions.csv      predictions for data/intake_test.csv (8,872 rows, official format)
FULL_CODE/
  backend/                         Python 3.12 package `nexus` (pipeline, API, CLI) + tests + config/*.yaml
  web/                             React app (nurse console, queue, safety dashboard, rules, lab)
  docs/                            specs, API schema + examples, limitations, demo script, model card
  results/                         ladder.csv (every scored run), score.json per run, latency.json
  data/                            the official data pack goes here (gitignored, never committed)
  models/                          trained models (gitignored; manifest.yaml is committed)
  docker-compose.yml  start.ps1  start.sh
```

Every threshold, cost and policy switch lives in `FULL_CODE/backend/config/*.yaml`, not in code, and the API can
reload them live (`POST /api/config/reload`).

## Setup

You need **Python 3.12** and **git**. For the web app you also need **Node.js 22**. All commands below run
from `FULL_CODE/backend` unless stated otherwise. [`uv`](https://docs.astral.sh/uv/) is the quickest way
to get Python 3.12 (`uv python install 3.12`), but plain `venv` + `pip` work too.

**Windows (PowerShell)**

```powershell
cd FULL_CODE\backend
uv venv --python 3.12 .venv              # or: py -3.12 -m venv .venv
.venv\Scripts\activate
uv pip install -r requirements.txt       # or: pip install -r requirements.txt
uv pip install -e . --no-deps            # or: pip install -e . --no-deps
```

**macOS / Linux**

```bash
cd FULL_CODE/backend
uv venv --python 3.12 .venv              # or: python3.12 -m venv .venv
source .venv/bin/activate
uv pip install -r requirements.txt       # or: pip install -r requirements.txt
uv pip install -e . --no-deps            # or: pip install -e . --no-deps
```

`requirements.txt` pins every version; `pyproject.toml` lists the direct dependencies. Development tools
(pytest, Hypothesis, ruff, mypy) are included.

## Where the data goes

Copy the **contents** of the official pack's `data/` folder into `FULL_CODE/data/`:

```
FULL_CODE/data/intake_train.csv     train_labels.csv     intake_test.csv
FULL_CODE/data/arrival_log.csv      red_flag_codes.csv   departments.csv   triage_primer.md
```

The folder is gitignored, so the pack is never committed. The paths are set in `config/paths.yaml`, and you
can point elsewhere with the `NEXUS_DATA_DIR` environment variable. Without the pack, the test suite still
runs on a 200-row synthetic fixture. The endpoints that need real records (demo cases, replay, simulation)
answer `503` until the pack is in place.

The official scorer and baseline are kept **unchanged** in `FULL_CODE/backend/tools/`
(`evaluate_official.py`, `baseline_official.py`). Every number in this README comes from
`evaluate_official.py`.

## Run, score, train, test

```bash
# Score the pipeline on the fixed holdout week (arrivals 23-29 Aug; trained only on 3-22 Aug).
# Writes results/<run_id>/score.json and appends a row to results/ladder.csv.
python -m nexus run --split holdout

# Score the official baseline on the same week (ladder row 0).
python -m nexus baseline

# Write the submission for intake_test.csv (validated against the official format; exit code 1 if invalid).
python -m nexus run --input ../data/intake_test.csv --out ../../submission/H1_predictions.csv

# Train the model ensemble (LightGBM + CatBoost, calibrated) on 3-22 Aug; --final retrains on all of August.
python -m nexus train
python -m nexus train --final

# Quality checks: exactly what CI runs.
ruff check . && ruff format --check . && mypy && pytest

# Latency of POST /api/triage over 1,000 holdout records -> results/latency.json
python -m nexus bench --n 1000

# Print the score ladder as a markdown table (and refresh the table below with --update-readme).
python -m nexus ladder
```

The tests run offline in under a minute and cover:
- every vital-cleaning pattern and every primer rule, just inside and just outside its threshold;
- the unassessable gate, which matches `assessable` on all 21,455 training rows;
- Hypothesis property tests: no final level is ever less urgent than the rule floor, Level 1/2 always routes
  to Emergency/Casualty, ABSTAIN always has a blank department;
- every API endpoint, the audit hash chain, the override policy, replay, batch and packaging.

Tests that need the real pack skip themselves when it is absent.

Web app tests (from `FULL_CODE/web`): `npm ci && npm run build && npm test`.

## Start the app

**With Docker** (from `FULL_CODE/`, after the data pack is in `FULL_CODE/data/`):

```bash
docker compose up --build
```

API on http://localhost:8000/api (interactive docs at http://localhost:8000/docs), web app on
http://localhost:5173. The queue and audit database lives in a Docker volume. `data/`, `models/` and
`docs/` are mounted read-only; `results/` is mounted read-write for batch outputs.

**Without Docker** (from `FULL_CODE/`, after [Setup](#setup)):

```powershell
.\start.ps1          # Windows: API in a new window, then the web app
```

```bash
./start.sh           # macOS / Linux / Git Bash
```

Or by hand, in two terminals:

```bash
cd FULL_CODE/backend && python -m nexus serve                 # API on :8000
cd FULL_CODE/web && npm ci && npm run dev                      # web on :5173
```

The web app reads the API address from `VITE_API_URL` (default `http://localhost:8000`). With
`VITE_USE_MOCKS=true` it runs on recorded example responses without any backend. Everything runs offline:
no external API is called, and the optional LLM layer is off by default (`config/policy.yaml: llm_enabled`).

Installable offline shell (PWA): build against the real API and serve the build instead of the dev server.
The app shell is cached on first load, so the console still opens with no network; triage results always
come from the API and are never cached.

```bash
cd FULL_CODE/web && npm run build:real && npm run preview:real   # web on :5173, /api forwarded to :8000
```

## Results

Holdout = arrivals 23–29 Aug 2026 (5,533 visits), scored by the unchanged official `evaluate.py`.
Primary score = 0.6·safety + 0.2·emergency recall + 0.1·department accuracy + 0.1·red-flag F1 (range
−0.6 to 1.0). Every run is logged in `FULL_CODE/results/ladder.csv`; the table below is generated from it by
`python -m nexus ladder --update-readme`.

<!-- ladder:start -->
| Run | Split | Primary | Emergency recall | Safety | Dept acc | Flag F1 | ABSTAIN rate | Notes |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `20261215-173846-holdout` | holdout | 0.4038 | 0.7116 | 0.3470 | 0.5093 | 0.0233 | 0.1963 | stubs: explain,ml,sim,text |
| `20261215-173850-holdout-baseline` | holdout | 0.4569 | 0.5395 | 0.4162 | 0.6439 | 0.3487 | 0.0132 | official baseline (ladder row 0) |
| `20261215-183038-holdout` | holdout | 0.4034 | 0.7116 | 0.3464 | 0.5090 | 0.0233 | 0.1961 | Phase 1: full primer rules + cost decision (B/C stubs), escalate_on_doubt=true |
| `20261215-183042-holdout` | holdout | 0.4041 | 0.7116 | 0.3475 | 0.5094 | 0.0233 | 0.1961 | Phase 1: same, escalate_on_doubt=false |
| `20261215-183046-holdout-baseline` | holdout | 0.4569 | 0.5395 | 0.4162 | 0.6439 | 0.3487 | 0.0132 | official baseline (ladder row 0) |
| `20261215-183306-holdout` | holdout | 0.4275 | 0.6791 | 0.3949 | 0.5239 | 0.0233 | 0.1227 | Phase 1: all primer rules + floor-conditioned cost decision (B/C stubs) |
| `20261215-184139-holdout` | holdout | 0.4275 | 0.6791 | 0.3949 | 0.5239 | 0.0233 | 0.1227 | Phase 2: routing on C categories; API Wave 1 (B/C stubs) |
| `20261215-190356-holdout` | holdout | 0.4275 | 0.6791 | 0.3949 | 0.5239 | 0.0233 | 0.1227 | Phase 2: departments, flags, API, queue/audit |
| `20261215-192409-holdout` | holdout | 0.4275 | 0.6791 | 0.3949 | 0.5239 | 0.0233 | 0.1227 | Phase 3: queue replay, batch, packaging (B/C stubs) |
| `20261215-213518-holdout` | holdout | 0.4275 | 0.6791 | 0.3949 | 0.5239 | 0.0233 | 0.1227 | Phase 4: pre-merge check (B/C stubs) |
<!-- ladder:end -->

Runs marked "stub" use placeholder text and ML stages: rules, vital cleaning, the gate and the cost
decision are real. Text understanding (the multilingual red-flag lexicon) and the trained ensemble replace
the stubs during integration, and their rows are added above. Request latency of `POST /api/triage`
(with explanation, queue write and audit) is in `FULL_CODE/results/latency.json`.

## How it works

```
intake form
  -> vitals.clean_vitals    typos fixed with a note (98.2 read as °F -> 36.8 °C; SpO2 999 -> implausible: re-measure)
  -> gate.check_assessable  junk complaint + <= 1 usable vital -> ABSTAIN (exactly the pack's rule)
  -> text.analyse           language, red-flag phrases with spans, negation, context (diabetic, pregnant...)
  -> rules.rule_floor       31 primer rules (Steps A-D, incl. 4 the official baseline misses) -> max allowed level
  -> ml.predict             calibrated P(emergency), P(level 3/4/5 | not emergency), department, flags
  -> decide.choose          expected cost of every level and of ABSTAIN under the evaluator's costs;
                            only options at or above the rule floor are allowed
  -> departments.route, flags.merge, explain.explain
  -> TriageResult -> API -> nurse console / live queue / submission CSV
```

Safety properties that the tests check on every commit:
- the final level is never less urgent than the rule floor;
- Level 1/2 always go to Emergency/Casualty;
- ABSTAIN always has a blank department;
- every flag is one of the 30 official codes.

Nurse and doctor actions follow the override policy in `config/policy.yaml`:
- anyone may make a case more urgent;
- making a case less urgent needs the doctor role and a written reason.

Every triage, action, batch and config reload goes into a SHA-256 hash-chained audit log
(`GET /api/audit` reports whether the chain is intact).

## API

FastAPI on port 8000, every route under `/api`. The full schema is in `FULL_CODE/docs/api/openapi.json`, and
example payloads are in `FULL_CODE/docs/api/examples/`.

| Area | Endpoints |
|---|---|
| Triage | `POST /triage`, `POST /triage/batch` (CSV upload), `GET /triage/batch/{id}.csv`, `POST /whatif` |
| Rules | `GET /rules`, `POST /rules/test` |
| Queue | `GET /queue`, `POST /queue/{visit_id}/action`, `WS /queue/stream`, `POST/GET/DELETE /queue/replay`, `GET /queue/{visit_id}/slip` (printable) |
| Safety | `GET /metrics`, `GET /simulation?date=`, `GET /audit` |
| Models | `GET /models`, `GET /model-card` |
| Config | `GET /config`, `POST /config/reload` |
| Other | `GET /health`, `GET /demo-cases` |

## Limits

The full list is in [FULL_CODE/docs/limitations.md](FULL_CODE/docs/limitations.md). The main ones:
- **The data is synthetic.** Its labels come from the primer's rules applied to a hidden patient state, so
  the scores measure agreement with those rules, not clinical accuracy.
- **No clinical validation.** It is not a medical device.
- **ABSTAIN costs nurse time.** About 1 in 45 holdout visits (125 of 5,533) go to "nurse now"; 99 of them
  were truly unassessable.
- **Some emergencies are missed.** 9 of 215 on the holdout, mostly wordings that never occur in training.
- **The roles are only declared.** Nurse and doctor are a field in the request, not a login, so this is for
  demos only.
- **The audit log detects tampering but cannot prevent it.**

## Packaging the submission

```bash
python -m nexus package --team-id <TEAM_ID>
```

This builds `<TEAM_ID>_H1.zip` from a fresh `git clone` of the current commit, so uncommitted changes are
left out. The zip's top level holds only `README.md`, `submission/`, `FULL_CODE/`, `.gitignore` and
`LICENSE`; `.github/` and the data pack are excluded. The command refuses to build the zip if
`submission/H1_predictions.csv` fails the format validator, which needs `FULL_CODE/data/intake_test.csv`.

## Licence

MIT for the code (see `LICENSE`). The data pack is synthetic, belongs to the organisers and is not
redistributed here.
