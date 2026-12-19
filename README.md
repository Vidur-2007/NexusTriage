<div align="center">

# Nexus Triage

### _800 patients. 2 doctors. Who goes first?_

**A clinician-assisting OPD triage assistant: it reads one intake form, in the languages patients actually write, and in well under a second suggests a triage level (1–5) or "send to nurse now", a department, the red-flag codes it found, and a reason a nurse can check in seconds**

**Zenith '26 · Healthcare track · Problem HC-01: OPD Triage Assistant for an Overloaded Government Hospital**

[**Results**](#5-results) · [**How it works**](#4-how-it-works) · [**Screenshots**](#8-screenshots) · [**Run it**](#9-run-it-locally) · [**Demo walkthrough**](#10-demo-walkthrough) · [**Limitations**](#15-limitations) · [**Master spec**](FULL_CODE/docs/specs/00-MASTER-SPEC.md) · [**Model card**](FULL_CODE/docs/model-card.md)

![Python](https://img.shields.io/badge/Backend-Python%203.12%20·%20FastAPI-3776AB?logo=python&logoColor=white)
![Models](https://img.shields.io/badge/Models-LightGBM%20·%20CatBoost%20·%20XGBoost%20·%20EBM-9ACD32)
![Rules](https://img.shields.io/badge/Safety-31%20hard--coded%20primer%20rules-FF3B5C)
![React](https://img.shields.io/badge/UI-React%2019%20·%20Vite%20·%20Tailwind%20v4-61DAFB?logo=react&logoColor=black)
![Languages](https://img.shields.io/badge/Complaints-English%20·%20Hinglish%20·%20Hindi%20·%20Telugu%20·%20Tamil%20·%20Bengali%20·%20Marathi-2F6B4F)
![Offline](https://img.shields.io/badge/Runs-fully%20offline%20on%20a%20laptop%20CPU-brightgreen)
![Tests](https://img.shields.io/badge/Tests-1%2C167%20pytest%20·%20362%20Vitest%20·%20Playwright-blueviolet)
![Features](https://img.shields.io/badge/Feature%20packs-50%20on%20main-0EA5E9)

![The Nexus Triage landing page: "800 patients. Two doctors. Every second matters." A particle heart beside illustrative cards (a patient count, a Level 1 emergency token, a pulse trace) and the 95.8 % holdout emergency recall](FULL_CODE/docs/screenshots/landing-hero.jpg)

_The landing page: a scroll story from one patient to the triage decision, nurse oversight and the OPD queue._

</div>

---

> [!IMPORTANT]
> **Clinician-assisting, not a medical device.** Nexus Triage suggests; the triage nurse decides. It has not been clinically validated and must not be used on real patients.
>
> **Synthetic data only.** Every record in this project comes from the synthetic TalentAP Mega Hackathon 2026 data pack. No real patient data is used, stored or shipped. The pack itself is not redistributed here.

## At a glance

| | |
|---|---|
| **Holdout score** (official `evaluate.py`, arrivals 23–29 Aug, 5,533 visits) | **Primary 0.9387** (official baseline: 0.4569) |
| **Emergency recall** | **95.8 %**: 206 of 215 true emergencies caught |
| **Department accuracy · red-flag F1** | 0.965 · 0.953 |
| **"Send to nurse now" (ABSTAIN)** | 2.3 per 100 patients; all 99 truly unassessable visits caught |
| **Emergency wait in the OPD queue** (simulation, 2 doctors) | median **21.2 min → 0.3 min** against first-come-first-served |
| **Speed** | `POST /api/triage` p50 123 ms, p95 237 ms, with the full explanation |
| **Submission** | [`submission/H1_predictions.csv`](submission/H1_predictions.csv): 8,872 rows, passes the official format checks |
| **Around the triage** | 50 feature packs on top of the core: emergency alerts and board, tokens and waiting-area display, doctor view, kiosk, referrals, forecasts, a scenario lab, model monitoring and more ([Feature packs](#feature-packs-v2)) |

---

## The challenge: requirements, and how we meet each

**Problem statement (HC-01):** Chandrapuri District Hospital (fictional) sees about 800 walk-ins a day in its outpatient department. Two doctors work at the first-contact desk, and patients are seen in arrival order, so a person with chest pain waits behind 40 people with a mild fever. A nurse makes the triage decision in about 30 seconds. For each patient's short intake form and free-text complaint, the system must **safely**:

1. assign a **triage priority (1–5)**, where 1 is the most urgent;
2. recommend the **right department** (one of 13);
3. list the **red-flag symptoms** it detected (30 official `RF_` codes).

It may also say **"cannot assess, send to nurse now"** (`ABSTAIN`). Under-triaging a true emergency costs **20 times** more than over-triaging a mild case.

### What the pack asks for, and where to find it

| # | Requirement (from the pack's README) | How Nexus Triage meets it | See it in |
|---|---|---|---|
| 1 | A triage level 1–5 or `ABSTAIN` for every test visit | Rules floor + calibrated model ensemble + an expected-cost choice built from `evaluate.py`'s own constants | [`submission/H1_predictions.csv`](submission/H1_predictions.csv), Console |
| 2 | The right department | Level 1/2 always go to Emergency/Casualty; otherwise a department model plus age and specialty rules from `config/departments.yaml` | Console, `/safety` (0.965 accuracy) |
| 3 | The red-flag codes found | A 30-code multilingual lexicon with negation and context rules, merged with per-code flag models | Console (highlighted spans), `/safety` (F1 0.953) |
| 4 | **Safely**: a missed emergency costs 20× | Rule floor no model can lower; the level is the cheapest **safe** option under the scorer's cost table; ABSTAIN when a nurse's look is the cheapest choice | `/rules`, cost chart in the Console |
| 5 | Clean the vitals carefully | Every vital is marked ok / recovered / implausible / missing, with a note (102.7 in the °C box → 39.3 °C; SpO2 999 → re-measure) | Console vital chips, `/rules` "Test it" |
| 6 | Handle Hinglish, Devanagari and Latin-script Telugu, Tamil, Bengali, Marathi | Script and language detection, normalisation, shorthand ("c/o fever x3d"), negation, and red-flag phrases for every code in each language | Console, [`config/lexicon/`](FULL_CODE/backend/config/lexicon) |
| 7 | Recognise unassessable cases | A gate that reproduces the pack's `assessable` label exactly, on all 21,455 training rows | Console ABSTAIN card |
| 8 | The nurse has ≤ 60 s per patient: near-instant | p95 237 ms per request; keyboard-first console (`Enter`, `Alt+1…8`, `Ctrl+K`) | Console, [`results/latency.json`](FULL_CODE/results/latency.json) |
| 9 | **Demo must show the hard-coded escalation rules for critical vitals** (primer §8) | All 31 rules as a table, with how often each fired on the holdout, and a live "Test it" panel; the rule banner tops every Console result | `/rules`, Console |
| 10 | **Demo must show emergency recall** | The first and largest number on `/safety`, with "X of Y emergencies caught" and the list of misses | `/safety` |
| 11 | Clinician-assisting, with a safety/escalation path and a human in the loop | Accept / Escalate / Re-measure / Override on every result; only a doctor, with a written reason, can make a case less urgent; tamper-evident audit log | Console, `/audit` |
| 12 | **Stretch:** expected wait-time reduction for true emergencies vs first-come-first-served | A queue simulation on `arrival_log.csv` with 2 doctors from 08:00, reproducing the pack's FCFS times, against the Nexus priority order | `/queue`, [section 5](#queue-impact-the-stretch-goal) |

### The judging rubric, and what earns each part

| Criterion | Weight | What earns it in Nexus Triage |
|---|---:|---|
| Problem framing & assumptions | 20 % | The labels are rule-generated, so we rebuild the hidden patient state (clean vitals, read the complaint, apply the primer in code). The decision uses the scorer's own costs. ABSTAIN is a staffing policy with a measured nurse load. Every limit is written down. |
| Technical soundness | 25 % | Typed, modular pipeline; config over code; the rule-floor invariant tested with Hypothesis; a calibrated model ensemble selected on held-out days; grouped cross-validation by day; conformal sets; CI with ruff, `mypy --strict`, pytest, the web build and the web tests. |
| Score on the hidden split | 20 % | Exact unassessable gate, the four primer rules the official baseline misses, the multilingual lexicon, the ensemble, and the expected-cost decision. Holdout 0.9387 against the baseline's 0.4569. |
| Real-world usability | 15 % | One-screen, keyboard-first nurse console; result in under a second on the API; live queue; printable A5 triage slip; works offline; English, Hindi and Telugu UI; phone layout. |
| Responsibility | 15 % | Human in the loop on every result, ABSTAIN path, explanations that never invent reasons, fairness breakdown, model card, limitations, audit hash chain, synthetic-data notice. |
| Demo & communication | 5 % | A landing page that tells the story in 60 seconds, eight scripted demo cases on `Alt+1…8`, and the two mandatory demo items. |

### Submission checklist

| Requirement (pack README, "What to submit") | Status |
|---|---|
| `submission/H1_predictions.csv` at the top of the project, committed to git | ✅ 8,872 rows, one per test `visit_id`, no duplicates |
| All 5 columns: `visit_id, triage_level, department, red_flags, confidence` | ✅ validated against the official format checks by `python -m nexus run` and `nexus package` |
| Department blank only on ABSTAIN; flags `;`-separated; confidence 0–1 or blank | ✅ |
| All code in `FULL_CODE/`: the demo app **and** the code that made the submission | ✅ backend, web app, configs, tests, docs |
| Top level holds only `README.md`, `submission/`, `FULL_CODE/`, `.gitignore`, `LICENSE` | ✅ enforced by `python -m nexus package` |
| Our own `README.md` that explains how to set up and run everything | ✅ this file; the pack's README is kept as `FULL_CODE/data/PACK_README.md` (gitignored, with the data) |
| `data/`, `models/`, `.env`, `.venv/`, `node_modules/` in `.gitignore`; README says where to put the data and how to get the models | ✅ [Where the data goes](#93-where-the-data-goes), [Getting the models](#94-getting-the-trained-models) |
| `TeamID_UsecaseID.zip` from a fresh `git clone` | ✅ `python -m nexus package --team-id ZE26H01 --out ../../ZE26H01_HC01.ZIP` builds `ZE26H01_HC01.ZIP` |

---

## Team

**Team name:** Maximus Decimus Meridius · **Team ID:** ZE26H01 · **College:** Chaitanya Bharathi Institute of Technology, Hyderabad

We split the work into four parts, each built on its own branch from one shared specification ([`00-MASTER-SPEC.md`](FULL_CODE/docs/specs/00-MASTER-SPEC.md)). Each part edits only the files it owns, so the branches merged without conflicts.

| Part | Owner | What |
|---|---|---|
| **A · Safety core and API** | Vidur Bandaru | Vital cleaning, the unassessable gate, the 31 primer rules, the expected-cost decision, departments, the FastAPI backend, queue and audit, CLI, packaging, integration |
| **B · Machine learning and explainability** | Vishwak | Feature pipeline, the model ensemble, calibration, blend selection, conformal sets, SHAP, counterfactuals, similar cases, surrogate tree, model card |
| **C · Language and simulation** | Anugnya S | Text normalisation, language detection, the 30-code multilingual red-flag lexicon, negation and context rules, the FCFS-vs-Nexus queue simulation, the optional LLM layer |
| **D · Frontend** | Murari Geddam | The landing page, the nurse console, queue, safety, rules, lab, model card, batch and audit pages, i18n, PWA |

Each part ran on its own, against stubs or recorded API examples, until integration, so nobody waited on anybody.

**The feature build (v2).** After the core was on `main`, three laptops added 50 feature packs in parallel, from one spec ([`docs/specs/features/`](FULL_CODE/docs/specs/features)). Laptop 1 built the scaffold (feature slots, records, audit and feed helpers), emergency coordination and clinical input safety; Laptop 2 patient flow, the front desk and the doctor workflow; Laptop 3 operations, analytics, simulation and governance. Each laptop owned its own files and merged one PR per tier. The models, the rules and the scored pipeline were frozen during this work, so the scores above are unchanged.

---

## Table of contents

**Start here:** [At a glance](#at-a-glance) · [The challenge](#the-challenge-requirements-and-how-we-meet-each)

1. [The problem](#1-the-problem)
2. [Our approach](#2-our-approach)
3. [Features](#3-features)
4. [How it works](#4-how-it-works)
5. [Results](#5-results)
6. [Architecture](#6-architecture)
7. [Tech stack](#7-tech-stack)
8. [Screenshots](#8-screenshots)
9. [Run it locally](#9-run-it-locally)
10. [Demo walkthrough](#10-demo-walkthrough)
11. [Responsible AI and safety](#11-responsible-ai-and-safety)
12. [Config over code](#12-config-over-code)
13. [API](#13-api)
14. [AI tools used](#14-ai-tools-used)
15. [Limitations](#15-limitations)
16. [Repository structure](#16-repository-structure)
17. [Packaging the submission](#17-packaging-the-submission)
18. [Roadmap and future scope](#18-roadmap-and-future-scope)

---

## 1. The problem

In a government OPD, **arrival time, not urgency, decides who sees the doctor first.** About 1 in 25 visits is a true emergency (Level 1 or 2), and under first-come-first-served the median one waits 21 minutes for a doctor; one in ten waits almost an hour and a half. A triage nurse has under a minute per patient to spot them, and the form makes that hard:

- **Complaints are written the way people talk.** English, Hinglish, Devanagari, and Telugu, Tamil, Bengali or Marathi in Latin script, with spelling mistakes, SMS shortcuts, clerk shorthand ("c/o fever x3d") and truncated text. Only 7.7 % of test complaints appear word for word in the training data, so a lookup table fails.
- **Emergencies hide in ordinary words.** A heart attack is described as "pet mein gas, thanda pasina" (gas in the stomach, cold sweat). "Thoda sa" may hide something serious; "bahut tez dard, emergency!" may be minor.
- **Vital signs lie.** Temperatures typed in °F into the °C box, SpO2 recorded as 999, BP of 0, decimal slips, BP not measured in young children.
- **Some forms cannot be assessed at all:** a complaint of "OPD" and no vitals.
- **The cost is lopsided.** Missing an emergency is 20 times worse than over-triaging a mild case, so a model tuned for plain accuracy scores badly.

A useful assistant has to clean the vitals without guessing, read the complaint in any of these languages, apply the triage primer's hard rules exactly, use models only for what the rules cannot see, choose the level with the lowest expected cost, say "send to nurse now" when that is safest, and show a nurse why, in seconds.

---

## 2. Our approach

**The claim we defend:** _a triage assistant should be built around the scorer's cost of a missed emergency, with rules the nurse can read on top and models underneath, and it should say "send to nurse now" when sending to the nurse is the cheapest safe choice._

The pack's labels were made by applying the primer's rules to each patient's hidden **true** state. So Nexus Triage rebuilds that state step by step:

| Step | What happens | Where you see it |
|---|---|---|
| **1. Clean the vitals** | Each vital is ok, recovered (with a note), implausible ("re-measure") or missing. Nothing is silently guessed. | Console vital chips |
| **2. Check it can be assessed** | A junk complaint with at most one usable vital → ABSTAIN, exactly as the pack defines "unassessable" | ABSTAIN card |
| **3. Read the complaint** | Language and script, normalisation, red-flag phrases with their spans, negation, context (diabetic, pregnant, infant), fever days, complaint category | Highlighted complaint |
| **4. Apply the primer's rules** | 31 hard-coded rules (Steps A–D) set a **floor**: the least urgent level allowed. No model can go below it. | Rule banner, `/rules` |
| **5. Ask the models** | Calibrated models estimate P(emergency) (six models), P(level 3/4/5 \| not emergency) and the department (four each), and each flag (two each) | Model votes, SHAP bars |
| **6. Pick the cheapest safe answer** | Expected cost of every level and of ABSTAIN under the scorer's own cost table, only among options the floor allows | Cost chart |
| **7. The nurse decides** | Accept, Escalate, Re-measure or Override; every action is logged | Actions, `/audit` |

Principles that drove every decision:

1. **Rules over models.** The primer's escalation rules run first and set a floor. A model can make a case more urgent, never less.
2. **The scorer's costs decide.** The decision is an expected-cost calculation built from the constants in `evaluate.py`, kept in `config/costs.yaml`. Change a cost, and the decisions change with no code change.
3. **Abstain honestly.** "Send to nurse now" is a policy with a measured price (nurse time), not a failure.
4. **Never invent a reason.** Every reason line comes from a rule that fired, a phrase that matched, a model contribution or the cost calculation.
5. **Config over code.** Thresholds, costs, rules, lexicons and policy switches live in YAML and reload live.
6. **Offline by default.** The scored pipeline and the whole demo run on a laptop CPU with no network. The optional LLM layer is off and never part of the decision.
7. **Honest evaluation.** Fit on 3–19 Aug, choose the blend on 20–22 Aug, report on the 23–29 Aug holdout. The holdout is a **development holdout**: it was scored after each stage of the build (every run is in the [score ladder](#from-baseline-to-final)), so it is not an untouched final test. Phrases seen only in the holdout were never added to the lexicon.

---

## 3. Features

<details open>
<summary><b>Safety core (Part A)</b></summary>

- **Vital cleaning** with a note for every change:
  - a temperature of 86–113 in the °C box is read as °F (102.7 → 39.3 °C);
  - decimal slips (3.63 → 36.3), swapped systolic and diastolic, and BP of 0 are handled;
  - impossible values (SpO2 999, pulse 722) are marked **implausible** and the nurse is asked to re-measure; a possibly critical implausible reading lifts the case to at least Level 2 (`escalate_on_doubt`).
- **Unassessable gate:** one of the pack's 20 junk complaints and at most one usable vital → ABSTAIN. It reproduces the `assessable` label on all 21,455 training rows.
- **31 primer rules as data** (`config/rules.yaml`), in four steps:
  - **A** · Level 1 now (SpO2 < 85, systolic BP < 80, PALS hypotension by age, Level-1 signs in the complaint…);
  - **B** · at least Level 2 (SpO2 < 92, NEWS2-style heart-rate limits, any red flag…);
  - **C** · at least Level 3 (temperature ≥ 39.1 °C…);
  - **D** · never Level 5 (infants under 3 months…).
  Four of these rules are ones the official baseline misses. Each rule carries its primer section and a reason template.
- **Expected-cost decision:** the cost of every level and of ABSTAIN, under the scorer's cost matrix, using the calibrated probabilities. Only options at or above the rule floor are allowed. ABSTAIN is offered only when the floor allows Level 3 or less urgent.
- **Department routing:** Level 1/2 → Emergency/Casualty; paediatric age cut-off at 12; specialty-locked complaint categories; otherwise the department model.
- **FastAPI backend** with 19 original core paths (122 in total with the feature packs): triage, batch CSV, what-if, rules and a rule tester, live queue over WebSocket, queue replay, simulation, metrics, audit, models, model card, config reload, demo cases.
- **Queue and audit** in SQLite (WAL). Every triage, action, batch and config reload goes into a **SHA-256 hash-chained** audit log.
- **Override policy:** anyone may escalate; making a case less urgent needs the doctor role and a written reason.
- **CLI:** `run`, `baseline`, `train`, `bench`, `ladder`, `package`, `serve`.

</details>

<details open>
<summary><b>Models and explanations (Part B)</b></summary>

- **Features:** character n-gram and word TF-IDF on the complaint, conditions and medicines, reduced with SVD (256 components), plus cleaned vitals and their states, age, sex, pregnancy, arrival mode, rule-floor and lexicon signals. Vocabulary, IDF, scaling and SVD are refitted inside every fold.
- **Models per task:**
  - **emergency:** six models: logistic regression, LightGBM, CatBoost, XGBoost, a cost-weighted LightGBM and an Explainable Boosting Machine (glass-box);
  - **severity** (given not-emergency) and **department:** four: logistic regression, LightGBM, CatBoost, XGBoost;
  - **each red flag** with at least 10 positives: logistic regression and LightGBM.
- **Validation:** grouped 5-fold cross-validation **by day**, so no day is in both training and validation.
- **Calibration:** isotonic, fitted on out-of-fold predictions.
- **Blend selection:** weighted average, stacking, `safety_max` and each single model are compared on the 20–22 Aug selection days, with a minimum emergency recall. **`safety_max`** won (primary 0.9525 on those days).
- **Conformal prediction sets** (α = 0.1) give the confidence band: one class in the set → High.
- **Explanations:** merged SHAP contributions across models, weighted by blend weight; up to three counterfactuals ("If SpO2 were 95 → Level 3"), never below the rule floor; the five most similar past visits; a surrogate decision tree; EBM shape functions; partial-dependence curves.
- **Reports** for the dashboard: calibration curves, fairness, missed emergencies, conformal coverage, blend comparison, latency.
- **A model card** ([`docs/model-card.md`](FULL_CODE/docs/model-card.md)) generated from the manifest.

</details>

<details open>
<summary><b>Language and simulation (Part C)</b></summary>

- **Normalisation:** Unicode, case, repeated letters, emoji, SMS shortcuts and clerk shorthand.
- **Language and script detection:** English, Hinglish, Devanagari Hindi, and Telugu, Tamil, Bengali and Marathi in Latin script.
- **A 30-code red-flag lexicon** (`config/lexicon/RF_*.yaml`, one file per official code), with phrases per language, fuzzy matching for spelling variants, and highlight spans.
- **Negation** ("no chest pain", "seene mein dard nahi") and **context rules**: for example cold sweat + "gas" + age ≥ 50 or diabetic → `RF_CHEST_PAIN_CARDIAC`.
- **Clinical context:** known conditions and medicines mapped from mixed vocabulary ("sugar", "DM", "metformin" → diabetic).
- **Complaint category, fever duration and a resource estimate** as model features.
- **Queue simulation:** FCFS vs Nexus priority with 2 doctors from 08:00, using the pack's consultation times. It reproduces the pack's `fcfs_consult_start_ts`. An optional **aging** rule limits how long a Level-5 patient can wait.
- **Optional LLM layer** (off by default, never in the decision): translates reason lines into Hindi or Telugu, answers questions about the primer with section citations, and transcribes a spoken complaint for the nurse to check. Groq or Gemini free tiers, or a local Ollama.

</details>

<details open>
<summary><b>Web app (Part D)</b></summary>

- **Landing page `/`:** a scroll story on 2D canvas and Motion: a first-visit intro, a beating-heart hero with illustrative example cards (the emergency-recall card reads the stored holdout metrics), one patient turning into a triage decision, the five levels, a nurse-oversight demo card and the queue lanes.
- **Nurse console `/console`**, the main screen:
  - the intake form in the pack's column order, keyboard-first (`Enter` submits, `Alt+1…8` loads a demo case, `Esc` clears, `Ctrl+K` palette);
  - live vital chips as you type ("102.7 → 39.3 °C");
  - the result card, in a fixed order: rule banner, level badge with target time, department, flags, confidence, the highlighted complaint, top reasons, a counterfactual, similar visits, and details (model votes, cost chart, conformal set, SHAP bars, vitals table);
  - a full-width magenta **"Cannot assess: send to nurse now"** card for ABSTAIN;
  - **Accept, Escalate, Re-measure, Override** and **Print slip** (an A5 triage slip);
  - **What if…** sliders on every vital, and checkboxes to remove matched phrases, re-running the pipeline live;
  - focus mode.
- **Queue `/queue`:** a live list by level with overdue warnings; "Replay this day" from the arrival log at 30×, 60× or 120×; the FCFS-vs-Nexus panel for that day.
- **Safety `/safety`:** emergency recall first, then the primary score and its four parts, the cost breakdown, nurse load, the confusion matrix, missed emergencies, the score ladder, fairness, calibration and latency.
- **Rules `/rules`:** every hard-coded rule with its primer reference and holdout firings; a "Test it" panel with presets (SpO2 88, BP 0/0, Temp 101.3 °F, infant of 2 months at 38.4 °C, pulse 722).
- **Lab `/lab`:** the model zoo with holdout AP, recall and Brier; the blend comparison; global SHAP; the surrogate tree; EBM shapes; partial dependence.
- **Model card `/model-card`, Batch `/batch`** (drag in a CSV, download predictions), **Audit `/audit`** (with a "chain valid" check).
- **English, हिन्दी and తెలుగు** UI; nurse and doctor roles; dark and light themes; reduced-motion support; phone layout with a bottom tab bar.
- **Installable offline shell (PWA):** the app opens with no network; triage results always come from the API and are never cached.

</details>

### Feature packs (v2)

50 packs landed on `main` (F1–F51; F14 is folded into F10 and F41 into F3; F11, the paper-form scan, was built before v2). Each pack is a backend module, its page or panel, tests and en/hi/te text, switched on by `config/features/<name>.yaml`. Staff actions are written to the audit log as `<feature>_<verb>`.

> [!NOTE]
> **Simulated** marks data the pack does not contain: doctor rooms and rosters, staffing beyond the brief's 2 doctors, alert acknowledgements during a replay, department capacity, re-check intervals beyond the primer's targets, injected duplicates, ambulance pre-alerts, kiosk sessions, feedback, incidents, referrals made in a demo, and every what-if scenario. The UI shows a **Simulated** tag on them. Wait-time claims come from the queue simulator and say so.

<details>
<summary><b>Emergency coordination and clinical input safety (Laptop 1)</b></summary>

- **F1 Emergency alert:** a Level 1/2 result pops an alert on every screen, with acknowledgement and an escalation timer. Acknowledgements during a replay are _simulated_.
- **F2 Doctor handover summary:** a template summary of the case, built offline with no LLM.
- **F3 Emergency board `/emergencies`:** today's Level 1/2 cases, each with a timeline, a replay and "seen N minutes earlier than first-come-first-served" (from the simulator).
- **F10 Input quality:** a form quality score, an out-of-distribution warning and a contradiction checker (F14), for example a pregnant male.
- **F13 Follow-up questions:** up to three targeted questions when the form is thin, then re-triage. The level can only go up.
- **F22 Duplicate registrations:** a heuristic match on age, sex, complaint and time. The demo's duplicates are _simulated_ (injected).
- **F25 Reference `/reference`:** the primer, the 30 red-flag codes and the departments, searchable.
- **F26 Structured complaint:** the complaint as symptom, site and duration, alternative departments, and "possible" flags below the threshold.
- **F27 Risk badges:** paediatric mode and pregnancy prompts.
- **F28 Visit history:** the vitals trend and a deterioration check across re-checks of the same visit.
- **F29 Offline fallback:** with the server down, the console runs the hard vital rules in the browser (a TypeScript port checked case by case against the API), queues the form in an outbox that syncs in order on reconnect, and autosaves the form.
- **F40 Ambulance pre-alerts `/prealert`:** the crew sends age, sex, complaint and ETA; a countdown banner shows on every screen; "Start triage" opens the console as ambulance-referred. Pre-alerts are _simulated_.
- **F44 FHIR R4 export:** "Download FHIR JSON" writes a Bundle (Patient, Encounter, vital Observations with LOINC codes and UCUM units, the level, flags). A file only; no FHIR server.
- **F46 Allergies and medicines:** an allergy field (stored separately, never sent to the models), allergy–medicine class conflicts and duplicate medicine classes, worded "Check with the doctor".
- **F48 Read prescription:** a photo of a prescription fills current medicines as a draft for the nurse to check. Shown only when the optional LLM layer is on.

</details>

<details>
<summary><b>Patient flow, front desk and doctor workflow (Laptop 2)</b></summary>

- **F4 Predicted wait:** an estimated wait per patient on the console, the queue and the printed slip, from the queue model.
- **F5 Re-check reminders:** "N due for re-check" when a patient waits past the level's target; re-entered vitals can raise the level. Intervals beyond the primer's targets are team-chosen.
- **F6 Tokens and display `/display`:** token numbers, "call next", and a waiting-area screen in English, Telugu and Hindi with spoken calls.
- **F12 Voice input:** the browser's speech-to-text for the complaint, as a fallback to the LLM voice layer.
- **F16 Self-registration kiosk `/kiosk`:** large text, en/te/hi; the nurse reviews each draft. Kiosk sessions are _simulated_.
- **F17 Doctor view `/doctor`:** room, "call next" (emergencies first), the current patient with the handover, a consult note and "mark seen". Rooms and rosters are _simulated_.
- **F18 Sign-in `/login`:** nurse, doctor and admin PINs, an idle timeout and a lockout, all audited. Off by default (`sign_in: false`) so the demo keeps the role switch.
- **F30 Patient status page `/status/:token`:** a QR on the slip opens the place in the queue, directions and a feedback form (feedback is _simulated_).
- **F31 Missed tokens:** recall, room reassignment and the least-loaded room.
- **F32 Referral board `/referrals`:** referrals between departments with acknowledgement and a transfer checklist. Demo referrals are _simulated_.
- **F33 Tasks `/tasks`:** tasks and visit notes between nurses and doctors.
- **F34 Wait model v2:** quantile models for the wait, with accuracy monitoring and delay reasons.
- **F42 Accessibility:** large-text mode, an accessibility pass and spoken announcements.
- **F43 Privacy:** consent capture, a data-access log, name masking on public screens and a failed-PIN alert.
- **F47 Kiosk FAQ:** an offline helpdesk on the kiosk.
- **F49 Consult note:** a template prefilled from the vitals, a completeness check, and identity and handover confirmation.
- **F50 Thermal token:** a 58 mm printer token.

</details>

<details>
<summary><b>Operations, analytics, simulation and governance (Laptop 3)</b></summary>

- **F7 Staffing what-if:** 1–5 doctors on the queue simulator. Anything other than 2 doctors is _simulated_.
- **F8 Operations `/ops`:** one OPD day: arrivals by hour, levels, waits and how the triage order changed them.
- **F9 Department load:** load per department with overload alerts. Capacity and thresholds are team-chosen (_simulated_).
- **F15 Staff vs AI:** a dashboard of nurse decisions that differ from the suggestion.
- **F19 Ask the data:** natural-language analytics through fixed query templates (the optional LLM only picks a template).
- **F20 Trends:** fever, dengue and monsoon complaints over time, with a spike alert.
- **F21 Daily briefing:** a printable OPD summary for the day.
- **F23 Side-by-side replay `/replay-compare`:** one whole day, the same arrivals, FCFS and Nexus side by side, with the cost to Level 5 shown.
- **F24 Model monitor `/monitor`:** input drift and abstain rate against the holdout.
- **F35 Scenario lab `/twin`:** a digital twin of an OPD day for what-if questions. Every scenario is _simulated_.
- **F36 Forecast `/forecast`:** arrivals by hour from the weekday profiles, remaining capacity and a staffing recommendation.
- **F37 Data quality:** a data-quality dashboard over the pack.
- **F38 Safety board `/safety-board`:** one card per safety source for the day, and incident and near-miss reports (_simulated_ in the demo).
- **F39 System `/system`:** health, latency, disk, backups (automatic and "Back up now"). Restore is a manual step with the server stopped ([`docs/backup-restore.md`](FULL_CODE/docs/backup-restore.md)); the retention purge is a command-line tool (`tools/purge.py`) that never deletes audit rows.
- **F45 Ops extras:** a patient-flow Sankey, CSV export, measured triage time and room statistics.
- **F51 Search and audit filters:** visit search and filters on `/audit`.

</details>

---

## 4. How it works

### The pipeline, for one intake form

```mermaid
flowchart TD
    I["IntakeRecord<br/>age, sex, pregnancy, arrival mode,<br/>5 vitals, complaint, conditions, medicines"] --> V["1. vitals.clean_vitals<br/>ok / recovered / implausible / missing,<br/>with a note for each change"]
    V --> G{"2. gate.check_assessable<br/>junk complaint and ≤ 1 usable vital?"}
    G -- "unassessable" --> AB["ABSTAIN<br/>send to nurse now"]
    G -- "assessable" --> T["3. text.analyse<br/>language, red-flag phrases with spans,<br/>negation, context, category"]
    T --> R["4. rules.rule_floor<br/>31 primer rules, Steps A–D<br/>→ least urgent level allowed"]
    R --> M["5. ml.predict<br/>6 calibrated models: P(emergency),<br/>P(level 3/4/5 | not E), department, flags"]
    M --> D["6. decide.choose<br/>expected cost of L1–L5 and ABSTAIN,<br/>only options at or above the floor"]
    D --> O["7. departments.route · flags.merge ·<br/>explain.explain"]
    O --> TR["TriageResult"]
    TR --> API["FastAPI → nurse console, live queue"]
    TR --> CSV["submission CSV + format check"]
```

### Choosing the level

```
unassessable form          -> ABSTAIN
a Level-1 rule fired       -> Level 1
a Level-2 floor            -> Level 2
otherwise, for each option o in {ABSTAIN, Level 2, 3, 4, 5} the rule floor allows:
    expected_cost(o) = Σ over truth classes t in {E, 3, 4, 5}   P(t) × cost(o, t)     # cost(o, t) from config/costs.yaml
    P(E) = calibrated P(emergency);  P(3|4|5) = P(level | not emergency) × (1 − P(E))
    cost(o, t) = 20 if t = E and o is 3, 4 or 5                        (missed emergency)
                 2 × (o − t) if o is less urgent than t                 (under-triage)
                 min(4, t − o) if o is more urgent than t               (over-triage)
                 1.5 for ABSTAIN on a non-emergency, 0 for ABSTAIN on an emergency
choice = the option with the lowest expected cost (ties go to the more urgent option)
```

Because a missed emergency costs 20 and an over-triage at most 4, a case needs only about a **7 % chance of being an emergency** before Level 2 is cheaper than Level 4 (with a typical mix of Levels 3–5 for the rest). The console's cost chart shows these numbers for every result.

### The explanation a nurse sees

Every result carries, in a fixed order: the rule banner (every rule that fired, with its primer section), the level and its target time, the complaint with the red-flag phrases underlined, the top three reasons, one counterfactual ("If you remove the phrase 'thanda pasina' → Level 5"), "N of 5 similar past visits were emergencies", and, under Details, every model's vote, the cost chart, the conformal set, all SHAP contributions and the vitals table with notes.

### Which part does what

| Task | Done by | Never done by |
|---|---|---|
| The level floor for critical vitals and danger signs | The 31 hard-coded primer rules | A model |
| P(emergency), severity, department, flag probabilities | Calibrated models (six for emergency, four for severity and department, two per flag), blended with `safety_max` | An LLM |
| The final level | The expected-cost calculation, inside the rule floor | A model alone |
| Reasons and explanations | Rule hits, lexicon matches, SHAP, counterfactuals, similar cases | Free text from an LLM |
| Translating reason lines, primer Q&A, voice to text (optional, off) | Groq, Gemini or local Ollama | The decision path |

---

## 5. Results

Every number here comes from the unchanged official scorer (`FULL_CODE/backend/tools/evaluate_official.py`) on the **holdout week, arrivals 23–29 Aug 2026 (5,533 visits, 215 true emergencies)**. The models behind these numbers were trained on 3–22 Aug only; these are development-holdout results; this split was evaluated repeatedly during development.

### Holdout scores

| Metric | Nexus Triage | Official baseline |
|---|---:|---:|
| **Primary score** (range −0.6 to 1.0) | **0.9387** | 0.4569 |
| Emergency recall | **0.958** (206 / 215) | 0.540 |
| Normalised safety score | 0.925 | 0.416 |
| Department accuracy | 0.965 | 0.644 |
| Red-flag micro-F1 | 0.953 (precision 0.983, recall 0.925) | 0.349 |
| Exact level accuracy (non-abstained) | 0.957 | – |
| ABSTAIN | 125 visits (2.3 %); all 99 truly unassessable caught | – |

**Where the remaining cost comes from** (team cost 610.5, against 8,181 for "every patient is Level 4"):

| Source | Cost | Cases |
|---|---:|---:|
| Over-triage | 201 | 136 |
| Under-triage of non-emergencies | 192 | 85 |
| Missed emergencies | 180 | 9 |
| ABSTAIN on assessable non-emergencies | 37.5 | 25 |

The 9 missed emergencies all got a low emergency probability from every model, because their wordings never occur in the training days: a Hindi phrase for a burn ("jal gayi"), Bengali descriptions of a burn and of bleeding in pregnancy, and a few others. We did not add phrases found only in the holdout, so the score stays honest. They are listed on `/safety` and in [`reports/missed_emergencies.json`](FULL_CODE/backend/reports/missed_emergencies.json).

### From baseline to final

| Stage | Primary | Emergency recall | Safety | Dept acc | Flag F1 | ABSTAIN rate |
|---|---:|---:|---:|---:|---:|---:|
| Official baseline (reference) | 0.4569 | 0.5395 | 0.4162 | 0.6439 | 0.3487 | 0.0132 |
| Part A: rules + cost decision (text and ML still placeholders) | 0.4275 | 0.6791 | 0.3949 | 0.5239 | 0.0233 | 0.1227 |
| + Part C: multilingual red-flag lexicon | 0.7030 | 0.9535 | 0.5387 | 0.9566 | 0.9339 | 0.1097 |
| + Part B: calibrated model ensemble | 0.9261 | 0.9302 | 0.9171 | 0.9681 | 0.9300 | 0.0195 |
| Integration on main | 0.9290 | 0.9349 | 0.9204 | 0.9681 | 0.9300 | 0.0193 |
| **Final (pre-demo)** | **0.9387** | **0.9581** | **0.9254** | **0.9651** | **0.9533** | **0.0226** |

Each row adds one part of the system. The lexicon makes the largest jump in recall; the calibrated ensemble then cuts the over-triage and ABSTAIN rate that the lexicon alone leaves (safety 0.54 → 0.92). The Part C row is from Part C's own holdout run ([`docs/progress/part-c.md`](FULL_CODE/docs/progress/part-c.md)); every other run, including all model candidates, is in [`FULL_CODE/results/ladder.csv`](FULL_CODE/results/ladder.csv). The full ladder, generated by `python -m nexus ladder --update-readme`:

<details>
<summary><b>Full score ladder (every scored run)</b></summary>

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
| `20261216-004015-holdout` | holdout | 0.7030 | 0.9535 | 0.5387 | 0.9566 | 0.9339 | 0.1097 | Part C merge: real analyse (lexicon, signs, category, resources) + B stub |
| `20261216-031751-holdout` | holdout | 0.7030 | 0.9535 | 0.5387 | 0.9566 | 0.9339 | 0.1097 | Part B starting point: current A+C with ML priors |
| `20261216-032924-holdout` | holdout | 0.7246 | 0.9302 | 0.5810 | 0.9653 | 0.9339 | 0.0213 | Part B Phase 1 emergency ensemble 20261215T215424911012Z-holdout |
| `20261216-033038-holdout` | holdout | 0.7246 | 0.9302 | 0.5810 | 0.9653 | 0.9339 | 0.0213 | Part B candidate: weighted_average |
| `20261216-033050-holdout` | holdout | 0.7264 | 0.9395 | 0.5814 | 0.9630 | 0.9339 | 0.0271 | Part B candidate: safety_max |
| `20261216-033102-holdout` | holdout | 0.7252 | 0.9349 | 0.5810 | 0.9621 | 0.9339 | 0.0222 | Part B candidate: logreg |
| `20261216-033115-holdout` | holdout | 0.7246 | 0.9302 | 0.5810 | 0.9653 | 0.9339 | 0.0213 | Part B candidate: lightgbm |
| `20261216-033127-holdout` | holdout | 0.7281 | 0.9349 | 0.5853 | 0.9651 | 0.9339 | 0.0208 | Part B candidate: catboost |
| `20261216-033334-holdout` | holdout | 0.7281 | 0.9349 | 0.5853 | 0.9651 | 0.9339 | 0.0208 | Part B Phase 1: CatBoost selected by full-pipeline primary score; recall regression remains |
| `20261216-033552-holdout` | holdout | 0.7246 | 0.9302 | 0.5810 | 0.9653 | 0.9339 | 0.0213 | Part B candidate: weighted_average |
| `20261216-033607-holdout` | holdout | 0.7264 | 0.9395 | 0.5814 | 0.9630 | 0.9339 | 0.0271 | Part B candidate: safety_max |
| `20261216-033621-holdout` | holdout | 0.7252 | 0.9349 | 0.5810 | 0.9621 | 0.9339 | 0.0222 | Part B candidate: logreg |
| `20261216-033635-holdout` | holdout | 0.7246 | 0.9302 | 0.5810 | 0.9653 | 0.9339 | 0.0213 | Part B candidate: lightgbm |
| `20261216-033648-holdout` | holdout | 0.7281 | 0.9349 | 0.5853 | 0.9651 | 0.9339 | 0.0208 | Part B candidate: catboost |
| `20261216-045424-holdout` | holdout | 0.9261 | 0.9302 | 0.9171 | 0.9681 | 0.9300 | 0.0195 | Part B completed Phases 1-3: 20261215T222308604364Z-holdout-r232351 |
| `20261217-153238-holdout` | holdout | 0.9290 | 0.9349 | 0.9204 | 0.9681 | 0.9300 | 0.0193 | Integration on main (7f11dee): holdout retrain on the Windows laptop; selection tie -> weighted_average |
| `20261217-223202-holdout` | holdout | 0.9387 | 0.9581 | 0.9254 | 0.9651 | 0.9533 | 0.0226 | Improvement round 1 (improve/round-1): faster API, regional red-flag forms, resource fixes, cost-weighted LightGBM in the blend; selection -> safety_max |
| `20261218-003639-holdout` | holdout | 0.9387 | 0.9581 | 0.9254 | 0.9651 | 0.9533 | 0.0226 | Pre-final check (fix/pre-demo): holdout bundle 20261217T145603719272Z re-signed with line-ending-normalised signature |
<!-- ladder:end -->

</details>

### Choosing the blend (selection days 20–22 Aug, before the holdout)

| Method | Primary | Emergency recall | AP | Brier | Missed |
|---|---:|---:|---:|---:|---:|
| **`safety_max` (chosen)** | **0.9525** | **0.972** | 0.971 | 0.0048 | **3** |
| cost-weighted LightGBM | 0.9496 | 0.963 | 0.968 | 0.0040 | 4 |
| LightGBM | 0.9488 | 0.963 | 0.969 | 0.0039 | 4 |
| stacking | 0.9443 | 0.953 | 0.966 | 0.0035 | 5 |
| XGBoost | 0.9443 | 0.953 | 0.967 | 0.0041 | 5 |
| CatBoost | 0.9443 | 0.953 | 0.960 | 0.0035 | 5 |
| weighted average | 0.9437 | 0.953 | 0.973 | 0.0036 | 5 |
| EBM | 0.9434 | 0.953 | 0.962 | 0.0037 | 5 |
| logistic regression | 0.9426 | 0.953 | 0.965 | 0.0045 | 5 |

`safety_max` takes the highest calibrated emergency probability of any model, which suits a cost table where a miss costs 20. Source: [`reports/comparison.csv`](FULL_CODE/backend/reports/comparison.csv).

### Red flags, calibration and confidence

| Check | Result | Source |
|---|---|---|
| Lexicon alone, holdout (never mined) | precision 0.983, recall 0.890, F1 0.934 | [`reports/lexicon_eval.json`](FULL_CODE/backend/reports/lexicon_eval.json) |
| Lexicon alone, fit period (mined) | precision 0.999, recall 0.963, F1 0.981 | same |
| Lexicon + flag models, full pipeline, holdout | precision 0.983, recall 0.925, F1 0.953 | `score.json` |
| Calibration | isotonic, curves per model on `/safety` | [`reports/calibration.json`](FULL_CODE/backend/reports/calibration.json) |
| Conformal sets (α = 0.1), calibrated 23–24 Aug, measured 25–29 Aug | coverage **0.905** (target 0.90), average set size 0.91 | [`reports/conformal.json`](FULL_CODE/backend/reports/conformal.json) |

The conformal sets only set the confidence band shown to the nurse; they never change the level.

### Fairness: emergency recall by group (holdout)

| Group | Emergencies | Recall | ABSTAIN rate |
|---|---:|---:|---:|
| Female · Male | 108 · 107 | 0.963 · 0.953 | 2.5 % · 2.0 % |
| Ambulance-referred · brought by family · walk-in | 31 · 90 · 94 | 1.000 · 0.967 · 0.936 | 2.9 % · 4.8 % · 1.9 % |
| Hinglish · English · Devanagari Hindi | 124 · 46 · 15 | 0.968 · 0.957 · 0.933 | 0.4 % · 1.0 % · 0.0 % |
| Tamil · Telugu · Marathi (Latin script) | 9 · 4 · 4 | 1.000 · 1.000 · 1.000 | 1.9 % · 0.0 % · 0.6 % |
| **Bengali (Latin script)** | 8 | **0.750** ⚠ | 0.0 % |
| **Children under 12 / under 8** (age bands) | 4 / 5 | **0.75 / 0.80** ⚠ | 2.8 % / 1.3 % |
| 0 · 1 · 2+ vitals missing | 108 · 85 · 22 | 0.981 · 0.918 · 1.000 | 0.6 % · 0.3 % · 18.4 % |

⚠ marks a gap of more than 5 points from the overall 0.958. These groups have only 4–8 emergencies each, so the gaps are noisy, but the Bengali gap matches two of the nine misses. Source: [`reports/fairness.json`](FULL_CODE/backend/reports/fairness.json).

### Queue impact (the stretch goal)

FCFS against the Nexus priority order on the holdout week, 2 doctors from 08:00, the pack's consultation times, Nexus levels from **our predictions** (not the true labels). Waits are minutes from arrival to the start of the consultation, grouped by the **true** level.

| | FCFS (today) | Nexus | Nexus + aging |
|---|---:|---:|---:|
| **Emergency wait, median** | **21.2** | **0.3** | 0.3 |
| Emergency wait, 90th percentile | 87.9 | 0.7 | 0.7 |
| Emergency wait, mean | 35.0 | 1.5 | 1.6 |
| Level 1 wait, median (20 patients) | 49.3 | 0.2 | – |
| **The honest cost: extra median wait for Level-5 patients** | – | **+74.4** | +28.2 |

Seeing emergencies first means mild cases wait longer. The optional aging rule (`config/sim.yaml`) cuts that extra wait from 74 to 28 minutes at the median, with no change for emergencies. Source: [`results/20261218-003639-holdout/simulation.json`](FULL_CODE/results/20261218-003639-holdout/simulation.json).

### Speed and quality

| Check | Result |
|---|---|
| `POST /api/triage` with explanation, queue write and audit (200 holdout records, Windows laptop) | p50 **123 ms**, p95 **237 ms**, p99 304 ms ([`results/latency.json`](FULL_CODE/results/latency.json)) |
| The pipeline stages alone | p50 114 ms, p95 223 ms |
| Lighthouse, desktop, 15 Dec (`docs/lighthouse/`) | Console: performance 99, accessibility 100 · Landing: 96, 96 |
| Backend tests (pytest, offline) | **1,167**: core 247, text 442, ML 36, LLM 29, simulation 10, paper-form scan 84, feature packs 319 |
| Web tests | 362 Vitest tests in 49 files, 2 Playwright end-to-end specs |
| Static checks | ruff, ruff format, `mypy --strict` on `nexus/` and TypeScript strict run in CI on every push (the web job runs `npm run build` and the tests); ESLint runs locally with `npm run lint` |

Tests include one per primer rule (just inside and just outside its threshold), every vital-cleaning pattern, the gate on all 21,455 training rows, Hypothesis property tests (the final level is never less urgent than the rule floor; Level 1/2 always go to Emergency/Casualty; ABSTAIN always has a blank department), SHAP additivity, counterfactuals never below the floor, the simulation reproducing the pack's FCFS times, every API endpoint, the audit chain and packaging.

### The submission file

[`submission/H1_predictions.csv`](submission/H1_predictions.csv) was made with the **final models**, retrained on all of August (3–29 Aug) with the blend fixed from the holdout run, as the plan in the master spec describes. On the 8,872 test visits (30 Aug – 9 Sep):

| Level 1 | Level 2 | Level 3 | Level 4 | Level 5 | ABSTAIN | Rows with red flags |
|---:|---:|---:|---:|---:|---:|---:|
| 70 | 364 | 1,433 | 4,146 | 2,636 | 223 | 289 (29 codes) |

The final models have trained on the holdout week, so they have no honest holdout score of their own; the numbers above are from the models trained on 3–22 Aug. The demo app runs those holdout models, so every number it shows matches the models answering.

---

## 6. Architecture

```mermaid
flowchart LR
    subgraph PACK["Official data pack (gitignored, FULL_CODE/data)"]
        TR["intake_train.csv<br/>train_labels.csv"]
        TE["intake_test.csv"]
        AL["arrival_log.csv"]
        PR["triage_primer.md<br/>red_flag_codes.csv<br/>departments.csv"]
    end
    subgraph CFG["config/*.yaml (hot-reloadable)"]
        C1["costs · vitals · rules · departments · policy"]
        C2["models · lexicon/RF_* · text/* · sim · llm"]
    end
    subgraph CORE["nexus (Python 3.12)"]
        A["Part A · vitals, gate, rules,<br/>decide, departments, flags, pipeline"]
        C["Part C · text.analyse,<br/>sim (queue model)"]
        B["Part B · ml.predict,<br/>explain.explain"]
        A --> C
        A --> B
    end
    MOD[("models/<version>/bundle.joblib<br/>+ manifest.yaml")]
    FEAT["nexus/features/l1 · l2 · l3<br/>50 feature packs<br/>(config/features/*.yaml)"]
    API["FastAPI :8000 /api<br/>triage · batch · whatif · rules · queue (WS) ·<br/>replay · simulation · metrics · audit · models · config ·<br/>alerts · emergency · tokens · doctor · referrals · ops · twin · …"]
    DB[("SQLite (WAL)<br/>queue + feature records +<br/>hash-chained audit")]
    CLI["CLI: run · train · baseline ·<br/>bench · ladder · package"]
    WEB["React 19 web app :5173<br/>console · queue · safety · rules · lab ·<br/>emergencies · doctor · display · kiosk ·<br/>ops · forecast · twin · monitor · …"]
    SUB["submission/H1_predictions.csv"]
    TR --> B
    TE --> CLI
    AL --> C
    PR --> A
    CFG --> CORE
    MOD --> B
    CORE --> API
    CORE --> FEAT
    FEAT --> API
    CORE --> CLI
    API --> DB
    CLI --> SUB
    WEB -- "/api REST + WebSocket" --> API
```

**Key decisions**

- **One typed contract.** `nexus/contracts.py` defines every object that crosses a part boundary (`IntakeRecord`, `CleanVitals`, `TextAnalysis`, `RuleFloor`, `ModelOutput`, `Decision`, `Explanation`, `TriageResult`) as Pydantic models. The web app's types and mocks are built from the exported OpenAPI schema and example payloads (`docs/api/`).
- **Four parts, built in parallel.** Each part owned its own files. Until integration, Parts A and D ran against stubs and recorded example responses, so everyone could work from the first hour.
- **Config over code.** Everything a judge might change in a surprise round lives in YAML, is validated, hashed (the hash is on every result and audit row) and reloads live with `POST /api/config/reload`.
- **Reproducible models.** `manifest.yaml` records the version, options, blend weights, the selection metrics and a signature of the feature code and config. A bundle whose signature does not match the code is refused ("retrain models"). The signature ignores line endings, so a Windows and a Linux checkout agree.
- **Offline first.** The scored pipeline and the default app call no external API. The optional LLM layer is off by default and sits outside the decision path.
- **Features plug in, the pipeline stays frozen.** Feature packs live in `nexus/features/l1|l2|l3` with their own routers and `config/features/*.yaml`. They store their data as typed feature records in SQLite, write audit rows through the same hash chain, and push live events on one feed. In the web app they fill fixed slots (result cards, overlays, nav entries), so 50 packs landed without touching the console's core. The models, rules and scored pipeline were not changed by any pack.

---

## 7. Tech stack

All free and open source. The scored pipeline runs offline on a laptop CPU.

| Layer | Technologies |
|---|---|
| **Backend** | Python 3.12, FastAPI, Pydantic v2 + pydantic-settings, PyYAML, SQLAlchemy 2 + SQLite (WAL), uvicorn |
| **ML** | scikit-learn, LightGBM, CatBoost, XGBoost, interpret-core (EBM), SHAP, MAPIE (conformal), pandas, NumPy, SciPy, joblib |
| **Text** | indic-transliteration, rapidfuzz, jellyfish |
| **Simulation** | SimPy |
| **Optional LLM layer** (off) | Groq or Gemini free tiers, local Ollama |
| **Frontend** | React 19, TypeScript, Vite 8, Tailwind CSS v4, React Router, TanStack Query, Zustand, Radix UI (shadcn/ui), lucide-react, cmdk; a small built-in i18n module (en, hi, te) |
| **Charts and motion** | Recharts, React Flow (`@xyflow/react`), Motion, Lenis; the landing page draws on 2D canvas |
| **Patient-facing** | `qrcode` (status-page QR on the slip and display), the browser's Web Speech API (voice input, spoken token calls) |
| **Offline** | A hand-written service worker and web app manifest; IndexedDB for the offline rule cache and the outbox; localStorage for form autosave |
| **Testing and quality** | pytest, Hypothesis, ruff, mypy (strict), Vitest, Testing Library, MSW, Playwright, ESLint (local), GitHub Actions |
| **Packaging** | Docker Compose, `start.ps1` / `start.sh`, `python -m nexus package` |

---

## 8. Screenshots

All screenshots are of the running app against the real API, with the models trained on 3–22 Aug. The visits are synthetic rows from the pack.

### Nurse console

|  |  |
|---|---|
| ![Level 1 result: a hard-rule banner lists systolic BP 66 < 80 and an anaphylaxis sign, the red Level 1 Resuscitation badge, Emergency/Casualty, RF_ANAPHYLAXIS](FULL_CODE/docs/screenshots/console-level1.jpg) **Demo case 1: bee sting, BP 66/40, SpO2 87. The hard-rule banner forces Level 1.** | ![Level 2 result for "pet mein gas, thanda pasina": the cold-sweat phrase is underlined, RF_CHEST_PAIN_CARDIAC, and the reasons and counterfactual explain it](FULL_CODE/docs/screenshots/console-atypical-chest-pain.jpg) **Demo case 2: "gas in the stomach, cold sweat" in a 66-year-old diabetic is caught as cardiac chest pain.** |
| ![Level 3 result: 102.7 in the °C box is recovered as °F to 39.3 °C, which fires the temperature rule](FULL_CODE/docs/screenshots/console-fahrenheit.jpg) **Demo case 6: 102.7 typed in the °C box is read as °F (39.3 °C), with a note.** | ![The magenta "Cannot assess: send to nurse now" card, listing what is missing](FULL_CODE/docs/screenshots/console-abstain.jpg) **Demo case 7: complaint "OPD" and no vitals. ABSTAIN, and what is missing.** |

![The console in the light theme: a 2-month-old with fever who is not drinking, pulse 181, Level 2 with two red flags](FULL_CODE/docs/screenshots/console-light.jpg)

_Light theme. Demo case 3: a 2-month-old with fever who is not drinking, pulse 181. Two infant rules the official baseline misses._

### The two mandatory demo items

|  |  |
|---|---|
| ![The Rules page: every hard-coded rule with its primer reference and holdout hits, and a "Test it" panel showing SpO2 88 forcing at least Level 2](FULL_CODE/docs/screenshots/rules-test-spo2.jpg) **`/rules`: the 31 hard-coded escalation rules, with a live test (SpO2 88 → at least Level 2)** | ![The Safety page: emergency recall 95.8 %, 206 of 215 caught, primary score 0.9387 and its four parts, the cost breakdown, nurse load and latency](FULL_CODE/docs/screenshots/safety.jpg) **`/safety`: emergency recall first, then the score, the cost and the misses** |

### Queue, models and audit

|  |  |
|---|---|
| ![The live queue replaying 25 Aug, with the FCFS vs Nexus panel: emergencies seen 39 minutes sooner, and Level 5 waiting longer](FULL_CODE/docs/screenshots/queue.jpg) **`/queue`: replaying 25 Aug, with FCFS vs Nexus for that day** | ![The Lab page: six model cards with holdout AP, recall and Brier, the blend comparison with safety_max chosen, and global SHAP](FULL_CODE/docs/screenshots/lab.jpg) **`/lab`: the model zoo, the blend comparison and global SHAP** |
| ![The Audit page: a hash-chained log of triage and nurse actions, "Chain valid"](FULL_CODE/docs/screenshots/audit.jpg) **`/audit`: every triage and action, hash-chained** | ![The landing page's "How it works" section: one real form, six steps, under a second](FULL_CODE/docs/screenshots/landing-how-it-works.jpg) **Landing: "One real form, six steps, under a second"** |

### On a phone

<table>
  <tr>
    <td align="center" width="50%"><img src="FULL_CODE/docs/screenshots/mobile-console.jpg" alt="The nurse console on a phone, with a bottom tab bar" width="260" /><br /><b>Nurse console</b></td>
    <td align="center" width="50%"><img src="FULL_CODE/docs/screenshots/mobile-safety.jpg" alt="The Safety page on a phone" width="260" /><br /><b>Safety</b></td>
  </tr>
</table>

---

## 9. Run it locally

> **Fastest way to look around:** the web app has recorded example responses built in, and `npm run dev` uses them by default. `cd FULL_CODE/web && npm ci && npm run dev`, then open http://localhost:5173 (a "mock API" badge shows). No Python, data or models needed.

### 9.1 Prerequisites

- **Python 3.12** and **git**
- **Node.js 22** and npm, for the web app
- The official data pack (`H1_OPD_Triage_Assistant`), for real data
- Optional: [`uv`](https://docs.astral.sh/uv/) (the quickest way to get Python 3.12: `uv python install 3.12`); Docker

### 9.2 Setup

All commands run from `FULL_CODE/backend` unless stated otherwise.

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

`requirements.txt` pins every version; `pyproject.toml` lists the direct dependencies. The development tools (pytest, Hypothesis, ruff, mypy) are included.

**Web app** (from `FULL_CODE/web`): `npm ci`.

### 9.3 Where the data goes

Copy the **contents** of the official pack's `data/` folder into `FULL_CODE/data/`:

```
FULL_CODE/data/intake_train.csv     train_labels.csv     intake_test.csv
FULL_CODE/data/arrival_log.csv      red_flag_codes.csv   departments.csv   triage_primer.md
```

The folder is gitignored, so the pack is never committed. Paths are set in `config/paths.yaml`; point elsewhere with `NEXUS_DATA_DIR`. Without the pack, the test suite still runs on a 200-row synthetic fixture, and the endpoints that need real records (demo cases, replay, simulation) answer `503`.

The official scorer and baseline are kept **unchanged** in `FULL_CODE/backend/tools/` (`evaluate_official.py`, `baseline_official.py`).

### 9.4 Getting the trained models

Model binaries are not in git (only `FULL_CODE/models/manifest.yaml` is). Either:

- **train them:** `python -m nexus train` (3–22 Aug; about 2 hours on a 4-thread laptop CPU). This writes `models/<version>-holdout/` and the manifest; or
- **copy them** from a team laptop: the folder named in `manifest.yaml` (`artifact:`), for example `FULL_CODE/models/20261217T145603719272Z-holdout/`.

The API refuses a bundle whose feature signature does not match the code, so a stale bundle never runs silently.

### 9.5 Run, score, train, test

```bash
# Score the pipeline on the fixed holdout week (arrivals 23-29 Aug; trained only on 3-22 Aug).
# Writes results/<run_id>/score.json and appends a row to results/ladder.csv.
python -m nexus run --split holdout

# Score the official baseline on the same week (ladder row 0).
python -m nexus baseline

# Train the ensemble on 3-22 Aug (selection on 20-22 Aug), then retrain on all of August
# with the blend fixed from the holdout manifest (this is what made the submission).
python -m nexus train
python -m nexus train --final

# Write the submission for intake_test.csv (validated against the official format; exit code 1 if invalid).
python -m nexus run --input ../data/intake_test.csv --out ../../submission/H1_predictions.csv

# Quality checks: exactly what CI runs.
ruff check . && ruff format --check . && mypy && pytest

# Latency of POST /api/triage over N holdout records -> results/latency.json
python -m nexus bench --n 1000

# Print the score ladder (and refresh the README's copy with --update-readme).
python -m nexus ladder
```

The backend tests run offline. Tests that need the real pack skip themselves when it is absent.

Web checks (from `FULL_CODE/web`): `npm run build && npm run lint && npm test`; end to end: `npm run e2e`.

### 9.6 Start the app

**With Docker** (from `FULL_CODE/`, after the data pack and models are in place):

```bash
docker compose up --build
```

**Without Docker** (from `FULL_CODE/`, after [Setup](#92-setup)):

```powershell
.\start.ps1          # Windows: the API in a new window, then the web app
```

```bash
./start.sh           # macOS / Linux / Git Bash
```

**Or by hand, in two terminals:**

```bash
cd FULL_CODE/backend && python -m nexus serve          # API on http://127.0.0.1:8000/api (docs at /docs)
cd FULL_CODE/web && npm run dev:real                   # web on http://localhost:5173, /api forwarded to :8000
```

Open **http://localhost:5173** (landing) or **http://localhost:5173/console** (the nurse console).

**Installable offline shell (PWA):** build against the real API and serve the build. The app shell is cached on first load, so the console still opens with no network; triage results always come from the API and are never cached.

```bash
cd FULL_CODE/web && npm run build:real && npm run preview:real   # web on :5173, /api forwarded to :8000
```

### 9.7 Environment variables (all optional)

Copy `FULL_CODE/backend/.env.example` to `FULL_CODE/backend/.env`. Never commit `.env`.

| Variable | What it does | Default |
|---|---|---|
| `NEXUS_DATA_DIR`, `NEXUS_MODELS_DIR`, `NEXUS_RESULTS_DIR`, `NEXUS_CONFIG_DIR` | Override the paths in `config/paths.yaml` | `../data`, `../models`, `../results`, `config` |
| `LLM_ENABLED` | Turns on the optional LLM layer (translation, primer Q&A, voice) | `false` |
| `GROQ_API_KEY`, `GEMINI_API_KEY` | Keys for that layer (or use a local Ollama) | empty |
| `VITE_USE_MOCKS` (web, `FULL_CODE/web/.env`) | `true`: the built-in recorded responses; `false`: the real API. The `real` mode (`dev:real`, `build:real`, `preview:real`) always uses the real API. | `true` |
| `VITE_API_URL` (web) | Where the dev and preview servers forward `/api` (HTTP and WebSocket) | `http://localhost:8000` |

### 9.8 Troubleshooting

| Problem | What to do |
|---|---|
| `models not loaded` / "retrain models" | The bundle in `manifest.yaml` is missing, or was trained on different code or config. Copy the right folder into `FULL_CODE/models/`, or run `python -m nexus train`. |
| Demo cases, replay or simulation answer `503` | The data pack is not in `FULL_CODE/data/`. |
| A "mock API" badge shows in the web app | It is using recorded responses. Use `npm run dev:real` and start the API. |
| The browser blocks API calls (CORS) | The API allows only `http://localhost:5173` and `http://127.0.0.1:5173` (`config/policy.yaml: cors_origins`). Use port 5173. |
| Port 8000 or 5173 is in use | Another server is running; stop it first. |
| The API feels slow on Windows | Use `127.0.0.1` instead of `localhost`; Windows tries IPv6 first. |
| A page says "This page is being built" | You are running an older branch. `git checkout main && git pull`, then `npm ci` in `FULL_CODE/web` and restart both servers. |
| The browser still shows an old version after a pull | The offline shell cached it. Hard-reload (`Cmd+Shift+R` / `Ctrl+Shift+R`). |
| `Failed to resolve import "qrcode"` | New web packages arrived with the pull: run `npm ci` in `FULL_CODE/web`. |
| The sign-in page appears | Sign-in (F18) is on: `AUTH_ENABLED` or `sign_in` in `config/features/auth.yaml`. Set the PINs in `backend/.env`, or turn it off for demos. |

---

## 10. Demo walkthrough

All demo cases are real rows from `intake_train.csv` (synthetic data, safe to show). In the console, `Alt+1…8` loads each one; `Enter` triages it.

| Key | Visit | What it shows | Result |
|---|---|---|---|
| `Alt+1` | OPD-NQZ6G5N3: bee sting, BP 66/40, SpO2 87 | Hard-coded escalation: the rule banner | **Level 1**, Emergency/Casualty, `RF_ANAPHYLAXIS` |
| `Alt+2` | OPD-4SS70U83: "pet mein gas, thanda pasina", diabetic, 66 | Atypical cardiac pain caught by the lexicon and the models; SHAP highlights | **Level 2**, `RF_CHEST_PAIN_CARDIAC` |
| `Alt+3` | OPD-V8J0EPC7: 2-month-old, fever, not drinking, pulse 181 | Infant rules the official baseline misses | **Level 2**, `RF_CHILD_DANGER_SIGNS`, `RF_HIGH_FEVER_INFANT` |
| `Alt+4` | OPD-Q8K71VHX: "paamu karichindi" (Telugu, Latin script) | The multilingual lexicon | **Level 2**, `RF_SNAKEBITE` |
| `Alt+5` | OPD-209AAQYY: snakebite, SpO2 recorded as 999 | Vital cleaning: 999 → implausible, re-measure | **Level 2** |
| `Alt+6` | OPD-JTJBNK4A: temperature 102.7 in the °C box | °F → 39.3 °C, the temperature rule, a counterfactual | **Level 3** |
| `Alt+7` | OPD-K0VZAJJD: complaint "OPD", no vitals | Unassessable → the magenta ABSTAIN card | **ABSTAIN** |
| `Alt+8` | OPD-SBTCTQO1: "aankh aayii hai" (conjunctivitis) | A mild case; the cost chart shows why Level 5 | **Level 5**, Ophthalmology |

All eight pass end to end against the real API, with the network blocked too.

### The 5-minute story

| Time | Screen | What you see |
|---|---|---|
| 0:00–0:40 | Landing | "800 patients. Two doctors. Every second matters." Scroll once: one patient becomes a triage decision |
| 0:40–2:30 | Console | Cases 1, 2, 3, 7 and 8: a rule banner, the cardiac phrase underlined, the infant rules, the ABSTAIN card, the cost chart; Accept and Escalate |
| 2:30–3:10 | `/rules` | Every hard-coded rule; "Test it" with SpO2 88 → at least Level 2 **(mandatory item 1)** |
| 3:10–3:50 | `/safety` | Emergency recall first, 206 of 215 **(mandatory item 2)**; the misses and the fairness table |
| 3:50–4:30 | `/queue` | Replay 25 Aug: emergencies seen 39 minutes sooner; Level 5 waits longer, shown honestly |
| 4:30–5:00 | Live config | Raise the missed-emergency cost in `config/costs.yaml` → `POST /api/config/reload` → the decisions change with no code change |

### The feature tour (about 6 minutes, after the story)

| Step | Screen | What you see |
|---|---|---|
| 1 | `/queue` + `/display` on a second screen | Replay a holdout Monday at 60×; the queue fills and the waiting-area display calls tokens |
| 2 | Console | The chest-pain-as-"gas" case (`Alt+2`): Level 2, the alert pops on every screen, the timer runs, a nurse acknowledges (F1); the display calls the token (F6) |
| 3 | `/doctor` | "Call next" brings the emergency first, with the handover summary (F2, F17) |
| 4 | `/emergencies` | That case's timeline and "seen N minutes earlier than first-come-first-served" (F3) |
| 5 | Console | A routine patient waits past target: re-check, vitals re-entered, the level goes up (F5, F28) |
| 6 | `/ops`, `/replay-compare` | Emergency median wait FCFS vs Nexus, with the cost to Level 5 shown honestly (F8, F23); the staffing slider from 2 to 3 doctors (F7) |
| 7 | `/monitor` | Drift and abstain rate against the holdout, and staff-vs-AI disagreements (F24, F15) |
| 8 | `/audit` | Every action of the tour, hash-chained |

The full script, with what to say and the clicks for every pack, is in [`docs/demo-script.md`](FULL_CODE/docs/demo-script.md).

### Try these yourself

1. **What if…:** in the console, load case 6 and drag the temperature slider down to 37 °C. The level drops from 3 to 4, live.
2. **Remove a phrase:** load case 2 and tick "thanda pasina" under "Remove matched phrases". Without that phrase the case is no longer cardiac.
3. **Doctor-only de-escalation:** switch the role to Nurse and try Override to a less urgent level: a reason and the doctor role are required.
4. **Languages:** switch the UI to हिन्दी or తెలుగు in the header. Clinical codes stay in English.
5. **A new CSV:** drop any file with the pack's columns on `/batch` and download the predictions.
6. **Offline:** build the PWA, open the console once, then turn the network off and reload.

### Follow your own patient

One visit from the front desk to the audit log, with the real API running (`npm run dev:real`):

1. **Console `/console`:** fill the form, or press `Alt+1…8` for a demo case, then **Triage** (`Enter`). The visit enters the live queue and gets a token. Note the **visit ID** and **token** on the result card.
2. **Accept** (or Escalate, Re-measure, Override) records the nurse's decision in the audit log. The visit is already queued; Accept does not move it.
3. **Queue `/queue`:** the visit appears in its level's lane, with its predicted wait.
4. **Doctor view `/doctor`:** pick a room by hand (rooms are simulated), then **Call next**. Call next takes the **first waiting patient in priority order**, not a chosen one, so your patient comes up only when everyone more urgent has been called. The token shows on the waiting-area display `/display`.
5. **Consult:** the current patient card shows the handover summary; write the consult note (with the template on, complaint, findings and plan are required and identity must be ticked), then **Seen** (or "Save note and mark Seen"). The visit leaves the queue.
6. **Audit `/audit`:** triage, accept, call and seen are each a hash-chained row; filter by the visit ID.

Two things are separate from this flow:
- **Acknowledge** is for the emergency alert (F1) that pops up for Level 1/2 results. It stops the escalation timer; it does not call or treat the patient.
- **Journey:** `/emergencies?visit=<visit ID>` shows the timeline of any triaged visit (triage, acknowledgement, call, seen); the board lists Level 1/2 cases, and other pages (staff vs AI, incidents) link visits there. The "seen N minutes earlier than first-come-first-served" comparison exists only for visits from the data pack (replays), using the simulator; a case entered live in the console has no FCFS comparison.

---

## 11. Responsible AI and safety

- **The nurse decides.** Every result has Accept, Escalate, Re-measure and Override. Escalating is always allowed; making a case less urgent needs the doctor role and a written reason (`config/policy.yaml`).
- **The rule floor is a tested invariant.** Hypothesis property tests check, on every commit, that no final level is ever less urgent than the rule floor, that Level 1/2 always go to Emergency/Casualty, and that ABSTAIN always has a blank department.
- **"Send to nurse now" is built in.** Unassessable forms and cases where a nurse's look is the cheapest safe choice go to a separate lane with a 5-minute target.
- **No silent guesses.** Every changed vital shows its note; implausible readings ask for a re-measure; a possibly critical implausible reading lifts the case to at least Level 2.
- **No invented reasons.** Reasons come from rule hits, lexicon matches, model contributions and the cost calculation. Counterfactuals are labelled "input-sensitivity example, not a treatment recommendation".
- **Tamper-evident audit.** Each triage, action, batch and config reload is logged with the config hash, and each row's SHA-256 covers the previous row's, so an edited or deleted row breaks the chain (`GET /api/audit` checks it).
- **No LLM in the decision.** The optional LLM layer only translates, answers primer questions and transcribes voice for the nurse to check; it is off by default.
- **Privacy.** Synthetic data only. With the default settings nothing leaves the laptop and no external API is called. If the optional LLM layer is switched on with a cloud provider (Groq or Gemini), the text, audio or images sent to it (translation, primer Q&A, voice transcription, form and prescription reading) go to that provider; a local Ollama keeps the supported text requests (translation, primer Q&A) on the machine, but voice transcription always uses Groq and image reading always uses Gemini. Keys, if any, live only in `.env`.
- **Fairness is measured, not assumed.** Recall and ABSTAIN rate by age band, sex, language, arrival mode and missing vitals, with gaps over 5 points marked on `/safety`.
- **Clear labelling.** "Clinician-assisting", "synthetic data" and "not for clinical use" appear on the landing page, in the console footer, on the printed slip and in the model card.

### What works without the internet

| Works offline | Needs a key or the internet |
|---|---|
| The whole triage pipeline, the API, every page of the web app | The optional LLM layer (Groq, Gemini), unless a local Ollama is used |
| Training, scoring, the submission and packaging | – |
| The console shell after one visit (PWA) | – |
| With the API down: the hard vital rules in the browser, an outbox that syncs on reconnect, form autosave (F29) | Reading a prescription photo (F48), the LLM side of "Ask the data" (F19) |

---

## 12. Config over code

Everything a judge might change in a surprise round lives in YAML under `FULL_CODE/backend/config/`, is validated by typed settings, hashed, and reloads live with `POST /api/config/reload`.

| File | Holds |
|---|---|
| `costs.yaml` | The 8 constants from `evaluate.py`: missed emergency 20, under-triage 2 per level, over-triage 1 per level capped at 4, ABSTAIN 1.5, reference level 4, score weights |
| `vitals.yaml` | Plausible ranges, the °F window, decimal-slip and swap rules |
| `rules.yaml` | Every primer rule as data: step, vital, operator, threshold, age range, pregnancy condition, level, reason, primer section |
| `departments.yaml` | The 13 departments, the paediatric cut-off, specialty-locked categories |
| `policy.yaml` | ABSTAIN eligibility, doubt escalation, flag dropping, roles, override rules, queue targets, CORS, LLM switch |
| `models.yaml` | The model zoo on or off, blend method, calibration, per-flag thresholds, conformal α |
| `lexicon/RF_*.yaml` | Phrases per code per language, and context-rule parameters |
| `text/*.yaml` | Junk strings, shorthand, conditions and medicines, negation cues, categories, languages, translations |
| `sim.yaml` | Doctors, OPD start time, priority order, aging |

| Likely surprise | Change |
|---|---|
| New cost weights, or a different missed-emergency penalty | `costs.yaml` → reload; the decision changes on its own |
| A new vital or a changed threshold | Rows in `vitals.yaml` / `rules.yaml`; the `/rules` page shows them with no frontend change |
| A new red-flag code or a new language | A new `lexicon/RF_NEW.yaml`; retrain the flag model |
| "3 doctors now" or different OPD hours | `sim.yaml` |
| "Process this new CSV live" | `/batch`, or `POST /api/triage/batch` |
| "Explain why not Level 3" | The cost chart and counterfactuals already answer it |
| "Work with no internet" | Already the default |

---

## 13. API

FastAPI on port 8000, every route under `/api` (122 paths). The full schema is in [`FULL_CODE/docs/api/openapi.json`](FULL_CODE/docs/api/openapi.json) (interactive docs at http://127.0.0.1:8000/docs), and example payloads are in [`FULL_CODE/docs/api/examples/`](FULL_CODE/docs/api/examples).

| Area | Endpoints |
|---|---|
| Triage | `POST /triage`, `POST /triage/batch` (CSV upload, 20 MB limit), `GET /triage/batch/{id}.csv`, `POST /whatif` |
| Rules | `GET /rules`, `POST /rules/test` |
| Queue | `GET /queue`, `POST /queue/{visit_id}/action`, `WS /queue/stream`, `POST/GET/DELETE /queue/replay`, `GET /queue/{visit_id}/slip` (printable) |
| Safety | `GET /metrics`, `GET /simulation?date=`, `GET /audit` |
| Models | `GET /models`, `GET /model-card` |
| Config | `GET /config`, `POST /config/reload` |
| Other | `GET /health`, `GET /demo-cases` |
| Emergency (L1) | `/alerts`, `/emergency`, `/prealerts`, `GET /queue/{visit_id}/handover` |
| Clinical input (L1) | `/quality` (incl. allergies, medicines, prescription read), `/followup`, `/duplicates`, `/reference`, `GET /visits/{id}/fhir` |
| Patient flow (L2) | `/waits`, `/reassess`, `/tokens`, `/display`, `/doctor`, `/kiosk`, `/status`, `/referrals`, `/tasks`, `/auth`, `/consent` |
| Operations and governance (L3) | `/ops`, `/forecast`, `/twin`, `/simulation`, `/monitor`, `/trends`, `/briefing`, `/analytics`, `/dataquality`, `/safetyboard`, `/incidents`, `/system` |

```bash
curl -s -X POST http://127.0.0.1:8000/api/triage -H "Content-Type: application/json" -d '{
  "visit_id": "DEMO-1", "arrival_ts": "2026-08-25T09:41:07", "age_years": 66, "sex": "F",
  "arrival_mode": "walk-in", "bp_systolic": 160, "bp_diastolic": 104, "pulse_bpm": 88,
  "temp_c": 36.9, "spo2_pct": 97, "chief_complaint": "pet mein gas hai, thanda pasina aa raha hai",
  "known_conditions": "sugar", "current_medications": "metformin 500 BD"}'
```

---

## 14. AI tools used

**To build the project**

| Tool | How we used it |
|---|---|
| **Claude** (Anthropic): Claude Code | Our AI development tool. We wrote one master specification and one spec per part with Claude ([`docs/specs/`](FULL_CODE/docs/specs)), then used Claude Code on each laptop, each part on its own branch, following phase-by-phase prompts (`docs/specs/PROMPTS-LAPTOP-*.md`). Progress logs for every part are in [`docs/progress/`](FULL_CODE/docs/progress). |

Hindi and Telugu UI text and many lexicon variants were drafted with AI help. All AI-generated code was reviewed, run and tested by the team, and every score was measured with the official scorer.

**Inside the product (runtime)**

| Tool | How the product uses it |
|---|---|
| **Our trained models** (logistic regression, LightGBM, CatBoost, XGBoost, cost-weighted LightGBM, EBM) | Emergency, severity, department and flag probabilities |
| **SHAP, MAPIE, interpret** | Explanations, conformal sets, glass-box shapes |
| **Groq, Gemini or Ollama** (optional, off by default) | Translating reason lines, primer Q&A with citations, voice to text. Never part of the decision. |

---

## 15. Limitations

The full list is in [`FULL_CODE/docs/limitations.md`](FULL_CODE/docs/limitations.md). The main ones:

- **The data is synthetic, and so are the labels.** They come from the primer's rules applied to a hidden patient state, so a high score means agreement with that rule set, not with clinicians on real patients.
- **No clinical validation.** It is not a medical device.
- **The holdout is one week.** A dengue peak, a heat wave, another hospital or a new registration desk would change the case mix.
- **Some emergencies are still missed:** 9 of 215 on the holdout, mostly wordings never seen in training (Bengali and Hindi phrases for burns and pregnancy bleeding, pesticide and rat-poison words). More vocabulary, checked by speakers, is the fix.
- **Recall comes first, by design.** The system over-triages on purpose (136 holdout cases), which uses emergency-bay capacity, and Level-5 patients wait longer in the queue.
- **ABSTAIN costs nurse time:** 2.3 per 100 patients on the holdout. That rate is a staffing decision set by `costs.yaml`.
- **It sees only the registration form:** no respiratory rate, examination or history beyond the free text.
- **Small-group fairness gaps:** Bengali-script emergencies and young children had lower recall on the holdout (4–8 emergencies per group).
- **The final models have no holdout score of their own** (they trained on the holdout week). The quoted numbers are from the models trained on 3–22 Aug, which the demo app runs.
- **Sign-in is a demo, off by default.** F18 adds PINs, an idle timeout and a lockout, but sessions live in memory and the demo uses the role switch. Real identity belongs to the hospital's system.
- **Many operational features run on simulated inputs.** Rooms, rosters, capacity, pre-alerts, kiosk sessions, referrals, feedback, incidents and twin scenarios are not in the pack; they carry a Simulated tag ([Feature packs](#feature-packs-v2)).
- **Hindi and Telugu UI text still needs a native speaker's proofread**, including the feature packs' strings.
- **The audit log detects tampering but cannot prevent it.**
- **One machine.** SQLite and one API process suit one OPD desk, not several hospitals.

---

## 16. Repository structure

```
README.md  LICENSE  .gitignore
submission/H1_predictions.csv            predictions for data/intake_test.csv (8,872 rows, official format)
FULL_CODE/
├─ backend/                              Python 3.12 package `nexus`
│  ├─ nexus/
│  │  ├─ contracts.py                    the shared typed contract (Pydantic)
│  │  ├─ vitals.py gate.py rules.py      Part A: cleaning, unassessable gate, primer rules
│  │  ├─ decide.py departments.py flags.py pipeline.py output.py
│  │  ├─ api/                            FastAPI routes: the core (triage, batch, whatif, rules, queue, replay, sim, metrics, audit, slip) and one module per feature area
│  │  ├─ features/l1 · l2 · l3/          the 50 feature packs (logic behind the feature routes)
│  │  ├─ db/  audit.py                   SQLite queue and the hash-chained audit log
│  │  ├─ ml/                             Part B: features, model zoo, fitting, calibration, blend, conformal, reports, train
│  │  ├─ explain/                        Part B: SHAP merge, counterfactuals, similar cases, surrogate, cost view
│  │  ├─ text/                           Part C: normalise, script, lexicon, negation, context, category, duration
│  │  ├─ sim/                            Part C: queue model, replay, simulation report
│  │  ├─ llm/                            Part C: optional LLM layer (translate, Q&A, voice), off by default
│  │  └─ cli.py                          run · baseline · train · bench · ladder · package · serve
│  ├─ config/                            costs, vitals, rules, departments, policy, models, sim, llm, lexicon/RF_* (30), text/*,
│  │                                     features/*.yaml (one switch and settings file per feature)
│  ├─ reports/                           calibration, comparison, conformal, fairness, lexicon_eval, missed emergencies, …
│  ├─ tests/                             1,167 tests: core, ml, text, sim, llm, scan, features
│  └─ tools/                             evaluate_official.py, baseline_official.py (unchanged copies)
├─ web/                                  React 19 app
│  ├─ src/pages/                         Landing, Console, Queue, Safety, Rules, Lab, ModelCard, Batch, Audit,
│  │                                     Emergencies, Reference, Prealert, Doctor, Display, Kiosk, Login, Status,
│  │                                     Referrals, Tasks, Ops, Forecast, Twin, ReplayCompare, Monitor, SafetyBoard, System
│  ├─ src/components/                    RuleBanner, LevelBadge, AbstainCard, HighlightedComplaint, ShapBars, CostChart, TriageSlip, …
│  │                                     slots/ (result cards and overlays the feature packs plug into)
│  ├─ src/lib/offline/                   offline rule check, outbox and autosave (F29)
│  ├─ src/i18n/                          en, hi, te (features/ holds one file per pack)
│  ├─ src/mocks/                         recorded API responses (MSW)
│  ├─ public/sw.js                       the offline service worker
│  └─ e2e/                               Playwright
├─ docs/
│  ├─ specs/                             master spec, one spec per part, prompts; features/ for the v2 packs
│  ├─ progress/                          part-a … part-d and feature-l1 … feature-l3 progress logs
│  ├─ api/                               openapi.json and example payloads
│  ├─ model-card.md  limitations.md  demo-script.md  qa-ml.md
│  ├─ screenshots/  lighthouse/  bundle-report.html
├─ results/                              ladder.csv, score.json per run, latency.json, simulation.json
├─ models/                               manifest.yaml (committed); model bundles (gitignored)
├─ data/                                 the official data pack goes here (gitignored)
└─ docker-compose.yml  start.ps1  start.sh  CLAUDE.md
```

**Contributing.** Keep to the project rules: thresholds and costs in `config/*.yaml`, never in code; one public function per module with full type hints; `mypy --strict` clean; tests for new logic; never tune on the holdout week; never commit `FULL_CODE/data/`, model binaries or `.env`. Commit messages are imperative and prefixed with the part (`A: add PALS hypotension rule`).

---

## 17. Packaging the submission

```bash
cd FULL_CODE/backend
python -m nexus package --team-id ZE26H01 --out ../../ZE26H01_HC01.ZIP
```

This builds `ZE26H01_HC01.ZIP` (team ID `ZE26H01`, use case `HC01`) at the repository root from a fresh `git clone` of the current commit, so uncommitted changes are left out. The zip's top level holds only `README.md`, `submission/`, `FULL_CODE/`, `.gitignore` and `LICENSE`; `.github/` and the data pack are excluded. The command refuses to build the zip if `submission/H1_predictions.csv` fails the official format checks, which need `FULL_CODE/data/intake_test.csv`.

---

## 18. Roadmap and future scope

**None of this is built yet.**

| What | Why it matters |
|---|---|
| **A prospective study** against nurse and doctor triage on real, consented data | The only way to know clinical accuracy, not agreement with a synthetic rule set |
| **More vocabulary, checked by native speakers**, for Bengali, Tamil, Telugu and Marathi | The remaining misses are mostly unseen wordings in these languages |
| **Respiratory rate and a mental-status check** on the intake form | The primer's breathing and consciousness rules could then fire directly |
| **Real logins and roles** from the hospital's identity system | Replaces the demo PIN sign-in, so the override policy is enforced per person |
| **An audit hash anchored outside the system** | Makes the log tamper-proof, not only tamper-evident |
| **Calibration drift alerts** on real outcomes | `/monitor` already tracks input drift and ABSTAIN rate; real outcomes would let it check calibration too |
| **Queue aging tuned with the OPD** | Balances emergency speed against how long mild cases can fairly wait |
| **Several OPD desks and hospitals** | A shared database and API service in place of SQLite on one laptop |

**Roadmap: needs external systems or real data the pack lacks**

- ABHA/ABDM identity, FHIR server exchange, HL7, HMIS/EHR, lab, pharmacy, radiology, ambulance and inter-hospital integrations. F44 already exports a FHIR-shaped file to show the data model is ready.
- SMS and app notifications; the status page (F30) covers this offline.
- Longitudinal patient records, previous visits and document storage: the pack has no patient identity.
- Equipment, inventory and stock tracking, real-time location tracking and indoor maps.
- MFA, encryption at rest and TLS, as deployment steps.
- Drug interaction checks and medication reconciliation need a licensed drug database. Differential-diagnosis prompts and discharge instructions are out of scope for a triage assistant.
- Report and voice summarisation by LLM, and rapid-response-team paging.

---

## Licence and credits

MIT for the code (see [`LICENSE`](LICENSE)). The data pack is synthetic, belongs to the organisers and is not redistributed here. The triage primer is simplified for the hackathon and is not for clinical use.

Open-source packages are listed in `FULL_CODE/backend/requirements.txt` and `FULL_CODE/web/package.json`. Fonts via Fontsource (OFL).

<div align="center">

Built for **Zenith '26** (MLRIT) by **Maximus Decimus Meridius**.

_Nexus Triage: the model suggests; the nurse decides._

</div>
