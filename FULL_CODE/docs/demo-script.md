# Demo script (about 5 minutes)

Source: master spec Section 12. All eight cases are real rows from `intake_train.csv`. The data is
synthetic, so it is safe to show on screen. The API serves them at `GET /api/demo-cases` (ids in
`backend/config/demo.yaml`), and the console has a "Demo cases" picker.

The two items the brief requires us to show are **marked ★**:
1. the hard-coded escalation rules for critical vitals;
2. emergency recall.

## Before the judges arrive (10 minutes)

1. The data pack is in `FULL_CODE/data/` and the trained models are in `FULL_CODE/models/` (check
   `GET /api/health`: `models_loaded: true`).
2. Score the holdout so the dashboard is current: from `FULL_CODE/backend`, run
   `python -m nexus run --split holdout --notes "demo"` (about 3 s).
3. Start the app: `docker compose up` or `.\start.ps1` / `./start.sh` (README, "Start the app").
4. Check the setup:
   - `http://localhost:5173` opens;
   - `http://localhost:8000/docs` lists every endpoint;
   - `GET /api/audit` shows `chain_valid: true`.
5. Reset the config: `costs.yaml` has `missed_emergency: 20.0`, then `POST /api/config/reload`.
6. Have a terminal open in `FULL_CODE/backend` and an editor open on `config/costs.yaml` for the live config
   change.
7. Go offline (Wi-Fi off) for one rehearsal. Everything runs locally.

## The run

| Time | Where | Do | Say |
|---|---|---|---|
| 0:00 | Landing page | Scroll once | "A district OPD sees hundreds of walk-ins a morning and one nurse. Nexus reads the intake form and says who must be seen first, and says so when it cannot tell." |
| 0:30 | Console, case 1 | Load **OPD-NQZ6G5N3** (bee sting, BP 66/40, SpO2 87) | ★ "The red banner is a hard-coded rule from primer Section 8, not a model. BP < 80 and SpO2 < 85 mean Level 1, and no model can override that." Expect **L1, Emergency/Casualty, RF_ANAPHYLAXIS**. |
| 1:00 | Console, case 2 | **OPD-4SS70U83**: "pet mein gas, thanda pasina", diabetic, 66 | "No chest pain in the words. The lexicon reads gas plus cold sweat in a 66-year-old diabetic as a cardiac equivalent, and the SHAP bars light up those words." Expect **L2, RF_CHEST_PAIN_CARDIAC**. |
| 1:30 | Console, case 3 | **OPD-V8J0EPC7**: 2-month-old, fever, not drinking, pulse 181 | "Infant rules the official baseline misses: heart rate over 180 under 3 months." Expect **L2, RF_CHILD_DANGER_SIGNS, RF_HIGH_FEVER_INFANT**. |
| 1:50 | Console, case 4 | **OPD-Q8K71VHX**: "paamu karichindi" | "Telugu written in Latin script: snakebite." Expect **L2, RF_SNAKEBITE**. |
| 2:05 | Console, case 5 | **OPD-209AAQYY**: snakebite, SpO2 999 | "999 is not a reading. We mark it implausible and ask the nurse to re-measure; we never use it silently." Expect **L2**. |
| 2:20 | Console, case 6 | **OPD-JTJBNK4A**: temp 102.7 | "102.7 is Fahrenheit: 39.3 °C, an amber sign, so Level 3. The counterfactual shows what would change the level." Expect **L3**. |
| 2:35 | Console, case 7 | **OPD-K0VZAJJD**: "OPD", no vitals | "Nothing to assess, so it doesn't guess. The red card says send to nurse now." Expect **ABSTAIN**, no department. |
| 2:50 | Console, case 8 | **OPD-SBTCTQO1**: "aankh aayii hai" | "A mild case: Level 5, Ophthalmology. The cost chart shows why waiting is safe here." Expect **L5, Ophthalmology**. |
| 3:05 | Console | Press **Escalate** on case 8, then try **Override → 5** as nurse | "A nurse can always make a case more urgent. Making it less urgent needs a doctor and a reason; the API refuses otherwise. Every action lands in a hash-chained audit log." |
| 3:20 | `/rules` | Type SpO2 **88** in the test box | ★ "Here are all 31 rules, each with how many holdout patients it caught. SpO2 88 means at least Level 2, live." |
| 3:45 | `/safety` | Point at the first number | ★ "Emergency recall comes first: the share of true emergencies we sent to Level 1/2. Then the misses, one by one, then fairness by language and age." |
| 4:10 | `/queue` | **Replay 25 Aug** at 60×, open the simulation panel | "That Monday, replayed. The ABSTAIN lane is on top, overdue patients glow. FCFS vs Nexus: emergency median wait drops; mild cases wait a little longer, and we show that cost too." |
| 4:35 | Editor + terminal | Set `missed_emergency: 30.0` in `costs.yaml`, then **Reload config** (or `POST /api/config/reload`), then rerun `python -m nexus run --split holdout --notes "missed cost 30"` | "Policy lives in config, not code. The hash changes, the reload is audited, and the dashboard's ABSTAIN rate moves." Refresh `/safety`. |
| 5:00 | | | "Clinician-assisting, synthetic data, limits written down in `docs/limitations.md`." |

After the demo, set `missed_emergency` back to `20.0` and reload.

## If something breaks

- **The web app won't start:** use `http://localhost:8000/docs` and run the same calls (`/api/demo-cases`,
  `/api/triage`, `/api/rules/test`, `/api/metrics`). Every screen above has an endpoint behind it.
- **The API won't start:** run the web app with `VITE_USE_MOCKS=true`; it plays recorded responses.
- **The replay is too slow:** stop it with `DELETE /api/queue/replay` and restart it at speed 120.
- **The printer is asked for:** open `GET /api/queue/{visit_id}/slip` and press Print.

## Status check (rerun before each rehearsal)

Last checked 15 Dec on `part-a/safety-core`, with Part B and C stubs in place (no lexicon, no trained
models):

| Case | Expected | Now | Waiting on |
|---|---|---|---|
| 1 | L1, RF_ANAPHYLAXIS | L1 ✓, no flag | Part C lexicon (flag) |
| 2 | L2, RF_CHEST_PAIN_CARDIAC | L4 | Part C lexicon + Part B models |
| 3 | L2, RF_CHILD_DANGER_SIGNS, RF_HIGH_FEVER_INFANT | L2 ✓, no flags | Part C lexicon (temperature is missing on the form, so both flags come from the text) |
| 4 | L2, RF_SNAKEBITE | ABSTAIN | Part C lexicon |
| 5 | L2 | ABSTAIN | Part C lexicon (snakebite) |
| 6 | L3 | L3 ✓ | |
| 7 | ABSTAIN | ABSTAIN ✓ | |
| 8 | L5, Ophthalmology | L4, General Medicine | Part C specialty lock + Part B models |

`tests/core/test_demo_cases.py` checks the cases that rules and cleaning alone can decide.

## L3: operations and simulation (about 2 minutes)

Before: data pack in `FULL_CODE/data/`; `python tools/ops_precompute.py` once (about 20 s; the ops pages also work without it, slower on first load).

1. **Staffing what-if (Queue page, FCFS vs Nexus panel).** "Same day, same arrivals and consult times from the pack, two policies." Click 1, 2, 3 doctors: the chart moves; 2 is the brief, every other count carries the *Simulated* tag. Point at the honest cost table (Level 5 waits longer).
2. **Operations (/ops).** Pick 25 Aug: 907 arrivals, peak 10:00. Every panel says where its numbers come from: *pack* (arrivals, hours, ages, arrival mode), *our pipeline* (levels, departments, flags, languages), *simulation* (wait KPI). Click 15 Aug in the day strip: Independence Day is marked, Sundays too.
3. **Overload alerts.** On the Queue page replay 25 Aug at 120x. Within about a minute a card appears bottom-right: "General Medicine busy: 68 in the last hour (capacity 85, simulated)" with a suggestion line and "nothing happens automatically". Open /ops: the live panel shows all 13 departments. Open /audit: each status change is an `overload_changed` row by `system`.

Say: patient counts are real (the queue); department capacities are team-chosen, so they are labelled simulated everywhere.

4. **Side-by-side replay (/replay-compare).** 10 Aug at 300x: by 10:30 FCFS has 11 emergencies waiting (longest 38 min), Nexus 1. Same arrivals and consult times from the pack, one clock. Drag the scrubber; try 3 doctors (*Simulated*).
5. **Trends and briefing (/ops).** The trends panel: no outbreak in the pack, only borderline days, and it says so. Tick "Simulate outbreak": dengue goes above the band on the last three days, labelled synthetic. "Print briefing" opens the one-page A4 summary for the selected day.
6. **Model monitoring (/monitor).** Tab Model: holdout vs the last 200 triages, all green. Upload an odd CSV (all ambulance, blank vitals): inputs turn red with a plain line ("Missing SpO₂ shifted …"). Tab Staff vs AI: agreement rate and the override list from real clicks.
7. **Ask the data (/ops).** Click "Busiest departments on 25 Aug": "I read this as: department load on 25 Aug", *matched by keywords*, *our pipeline*, then the sentence, chart and table. Click "Emergency wait under FCFS": the answer carries *Simulated*. Type "tell me a joke": it says it cannot map it. Switch to हिंदी: chips, the read-as line and the answer are in Hindi; the question still goes to the server in English. With an LLM key set, the chip reads *read by AI*: the AI only picks the question type and dates, never the numbers.

8. **Scenario lab (/twin).** The default scenario reproduces the staffing what-if exactly. Add a surge (ambulance cluster at 10:00) and compare FCFS vs Nexus: surge patients wait minutes under Nexus, about half an hour under FCFS. Point at the nurse desk: with one nurse it is the bottleneck. "Find the smallest roster" searches the grid and names the cheapest roster that meets the targets. Everything is *Simulated*; save a scenario and it appears in the audit log.
9. **Forecast (/forecast).** Pick a holdout day: forecast bars with the pack's actual as a line. Accuracy: weekday profiles beat "same weekday last week" (MAPE 6.9% vs 8.4%). The capacity line says when today's queue clears at the current pace; staffing per weekday comes from the scenario lab's search.
10. **Safety board (/safety-board) and data quality (/monitor, tab Data quality).** Every section names its source; sections without data say "no data yet" instead of showing zeros. Report an incident anonymously, then review it. Data quality shows what the cleaner fixed on the real pack: 1,270 temperatures read as °F, 374 BP of 0.
11. **System (/system).** Models, uptime, request latency p50/p95, database and WAL size, startup integrity check. Click "Back up now": the file and size appear and an audited `system_backup` row is written. Stop and restart the server: the downtime list shows the gap. Restore steps: `docs/backup-restore.md`.
12. **Ops extras (/ops).** Scroll to "Patient flow": 25 Aug, 907 arrivals from walk-in, family and ambulance into levels and departments (93 "send to nurse now" have no department). Every table has a CSV button. "Week-by-week and month summary": August is marked partial (the pack starts on 3 Aug). "Measured call and consult times" fill from real clicks: call two patients on the Queue page and mark one seen.
13. **Visit search and audit filters.** In the /ops search box type "chest pain" (or a token number such as #3): today's matching visits, each linking to the emergency journey page. Open /audit and pick Role = doctor: only the doctor's rows remain, and the chain badge still checks the whole log.

Screenshots: `docs/screenshots/l3-ops.jpg`, `l3-staffing.jpg`, `l3-replay.jpg`, `l3-trends.jpg`, `l3-monitor-file.jpg`, `l3-monitor-staff.jpg`, `l3-analytics.jpg`, `l3-twin.jpg`, `l3-forecast.jpg`, `l3-safetyboard.jpg`, `l3-dataquality.jpg`, `l3-system.jpg`, `l3-flow.jpg`, `l3-summaries.jpg`, `l3-search.jpg`, `l3-audit-filters.jpg`.
