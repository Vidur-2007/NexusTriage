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

## Feature packs, Laptop 1 tier 1: alerts, handover, emergency timeline (demo spine steps 2 and 4)

Run this after the queue replay above, while 25 Aug is still replaying at 60×. Feature build spec:
`docs/specs/features/00-OVERALL-SPEC.md` Section 8. Screenshots: `docs/screenshots/alert-overlay.jpg`,
`handover.jpg`, `emergency-timeline.jpg`.

Before the run: let the replay reach about 10:45 queue time (about 3 minutes at 60×), so the board holds the
morning's emergencies and `OPD-LECPT6RK` (arrived 10:23) is on it.

| Time | Where | Do | Say |
|---|---|---|---|
| +0:00 | Console | **Alt+2** loads **OPD-4SS70U83** ("pet mein gas, thanda pasina"), press **Triage** | "A new patient arrives while the morning replays. Level 2, and the alert pops on every open screen with a two-minute timer." Expect the alert card top right: **L2, High, RF_CHEST_PAIN_CARDIAC, Escalates in 2:00**. |
| +0:15 | Alert card | Press **Acknowledge** (as Nurse) | "A nurse takes it. The time to acknowledge is measured from the click and written to the audit log. If nobody answers in 2 minutes, it escalates to the doctor on duty; a Level 1 escalates in 30 seconds. Those timers are our choice, not the primer's, and the card says so." |
| +0:30 | Result card | Open **Handover**, press **Copy** | "Seven lines the nurse reads to the doctor: who, the complaint in their words, the red flag and the phrase behind it, cleaned vitals, the rule, our suggestion, conditions and medicines. A template, no AI: the same inputs always give the same words. It's on the printed slip too." |
| +0:50 | Result card | Click **Journey** | "Every step of this patient's visit with its time: arrived, triaged, alert, acknowledged by the nurse. This patient was typed in live, so there's no first-come-first-served time to compare against, and the page says why." |
| +1:05 | Emergency board | Click **OPD-LECPT6RK** on the left (Level 2, seizure, arrived 10:23) | "One of the morning's real arrivals. In the data pack's first-come-first-served queue, two doctors from 08:00, this patient started at **11:00:09**. In our simulator with Nexus priorities, the same morning starts them at **10:23:09**: seen **37 minutes earlier**. The first time is the pack's own; the second is simulated, and it's labelled so." |
| +1:25 | Timeline | Press **Replay** | "The journey again at ten times speed. The purple pill marks the acknowledgement made by the simulated responder during the replay; in a real shift that's a person." |

What is real and what is simulated here:
- **Real:** the triage level, flag and handover text (our pipeline); the arrival and FCFS start times
  (`arrival_log.csv`); every time from a click in the demo (the nurse's acknowledgement, call, seen).
- **Simulated:** the Nexus start and the minutes saved (`nexus.sim`, 2 doctors); acknowledgements during the
  replay (simulated responder, 20–150 s); the alert timeouts are team-chosen.

The board's waits keep growing during a replay: nobody calls or sees the replayed patients unless you do. The
minutes-saved figure comes from the simulator, not from the live queue.

## Feature packs, Laptop 1 tiers 2–3: form quality, follow-up questions, duplicates

Run this on the console after tier 1 (a replay may keep running). Each step is one new form.

| Time | Where | Do | Say |
|---|---|---|---|
| +0:00 | Console | Male, 34, walk-in, BP **80/120**, pulse 96, temp **36.4**, SpO2 98, "bukhar hai 3 din se, sar dard", **Triage** | "The level is unchanged, but the chip says **Form quality 80 · 2 to check**: the diastolic is above the systolic, and the complaint says fever but the thermometer doesn't." Open the chip, press **Show on form**: the three fields ring amber. "It never changes the level; it tells the nurse what to re-check." |
| +0:25 | Console | Male, 32, walk-in, BP 118/76, pulse 98, temp **39.3**, SpO2 98, "bukhar hai 4 din se, body pain", **Triage** | "Level 3. The card offers **Ask 1 quick question**: the question bank knows a fever of four days needs the dengue warning signs." |
| +0:35 | Dialog | Tick **Bleeding from gums or nose**, **See updated triage** | "**Level 3 → Level 2: RF_DENGUE_WARNING**. The answer only adds a phrase the lexicon already reads; the same pipeline decides. Nothing is queued yet." Switch the language to తె to show the dialog in Telugu if asked. |
| +0:50 | Dialog | **Use updated triage** | "Now it's a normal re-triage of the same visit: Level 2 in the queue, and the audit log has a `followup_apply` entry." |
| +1:00 | Console | **Demo cases → Inject duplicate** (simulated) | "The same patient registered again at another desk with small spelling changes. The data pack has no patient IDs, so this is a heuristic: same sex, age within a year, a similar complaint within two hours." |
| +1:10 | Queue | Find the pair: both rows show **Possible duplicate of OPD-…** | Hover for the reasons. Press **Same patient**: "the more urgent visit stays, the other is marked seen as 'duplicate of …', and the decision is audited." |

What is real and what is simulated here:
- **Real:** the quality checks, the follow-up re-triage (our pipeline) and the duplicate check itself.
- **Simulated:** the injected second registration (purple pill in the menu).
- **Replays are not checked for duplicates:** every replayed visit is a different synthetic patient, so any match there would be false (on 10 Aug, 7 pairs among 1,165 visits would match).

## Feature packs, Laptop 1 tier 4: reference, risk and re-check, offline, ambulance pre-alert

Run this after tiers 2–3. Open **Ambulance pre-alerts** on a second tab or a phone before you start.

| Time | Where | Do | Say |
|---|---|---|---|
| +0:00 | Console | Click any red-flag pill or a rule banner on a result | "Every code links to the primer section it comes from (**Reference**): the nurse can check the rule, not trust us." |
| +0:10 | Console | Age **3**, Female, Family | "Under 12 the form switches to **paediatric mode**: normal ranges for this age beside each vital, BP behind **BP measured?** for under-5s, and 'Parent's words'." Type pulse **175**: the zone bar turns red. |
| +0:25 | Queue → Console | On a Level 3 visit, **Re-check**; enter SpO2 **91**, pulse **112**, **Triage** | "**Worse since <first triage time>: SpO2 96 → 91.** The sparklines show the trend; **Escalate** is one click and audited. A better re-check never lowers the level." |
| +0:45 | Pre-alert tab | ETA **8**, 45, M, "road accident, head injury", SpO2 93, **Demo pre-alert** ticked, **Send pre-alert** | "The crew or the phone desk sends this from the road." On the console a banner counts down: **Ambulance in 8 min: 45 M, road accident** (purple **Simulated** pill). |
| +1:00 | Banner | **Start triage** | "On arrival the form is already filled, arrival mode **Ambulance**; the nurse checks it and triages. Both steps are in the audit log (`prealert_create`, `prealert_arrived`)." |
| +1:15 | Terminal + Console | Stop the API (Ctrl+C), then triage Male 40, walk-in, SpO2 **88**, pulse 124 | "**Server offline: rule check only. Level at least 2.** Only the hard vital thresholds run in the browser, from rules cached while the server was up. The form waits in the outbox (bottom left)." |
| +1:30 | Terminal | Start the API again | Within about 15 s the outbox sends the form: toast "**Sent offline form OPD-…: Level 2 (offline floor 2)**". Its queue arrival time is when it was entered offline. |

What is real and what is simulated here:
- **Real:** the bands and zones (from `config/rules.yaml`), the deterioration check (the visit's own triage history), the offline rule check (agrees with `POST /api/rules/test` on 101 cases in CI) and the outbox.
- **Simulated:** the pre-alert (no real ambulance crew; purple pill).
- **Offline is a floor, not a triage:** no complaint text, no models. The full triage runs when the server answers.

## Feature packs, Laptop 1 tier 5: FHIR export, allergy and medicine checks, prescription photo

| Time | Where | Do | Say |
|---|---|---|---|
| +0:00 | Console | Male, 52, walk-in, "daant mein dard aur sujan 3 din se", Current medicines "Amoxicillin 500 mg TDS, ibuprofen 400, diclofenac gel", Allergies "penicillin (rash)", **Triage** | "The allergy is kept apart from the intake record and never goes to the models. The card says: **Allergy: penicillin. Amoxicillin is in the same class (penicillins). Check with the doctor.** It also notes two painkillers of the same class. It's a small class list, not an interaction database." |
| +0:20 | Result card | **Download FHIR JSON** | "The visit as a FHIR R4 Bundle: anonymous Patient, the Encounter, vitals with LOINC codes and UCUM units, the level and a Flag per red flag. **Export file only:** nothing is sent anywhere, and the export is in the audit log." |
| +0:35 | Console (LLM layer on only) | **Read prescription** next to Current medicines, pick a synthetic prescription photo | "The medicines come back as a draft, ringed amber for the nurse to check. With the LLM layer off the button isn't there." Only synthetic or blank prescriptions. |

## If something breaks

- **The web app won't start:** use `http://localhost:8000/docs` and run the same calls (`/api/demo-cases`,
  `/api/triage`, `/api/rules/test`, `/api/metrics`). Every screen above has an endpoint behind it.
- **The API won't start:** run the web app with `VITE_USE_MOCKS=true`; it plays recorded responses.
- **The replay is too slow:** stop it with `DELETE /api/queue/replay` and restart it at speed 120.
- **The printer is asked for:** open `GET /api/queue/{visit_id}/slip` and press Print.
- **No alert card appears:** check `GET /api/alerts?status=all&visit_id=OPD-4SS70U83`. The card is the
  overlay on every page; it does not show on the full-screen pages (`/display`, `/kiosk`).
- **The board shows no comparison for a case:** the timeline's `comparison_note` says why (a live visit, a
  day over 1,000 arrivals past the simulator's sample, or no data pack).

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

## L2: patient flow (predicted wait, re-check reminders, tokens, display)

Spine steps 1, 2 (token call) and 5 from `docs/specs/features/00-OVERALL-SPEC.md` Section 8. Checked on
the real backend on 18 Dec (`feat/l2-tier1` with the scaffold merged).

1. **Waiting-area display** (second screen, full screen): open `/display`.
   - It rotates "Now calling: Token 47 → Room 2" through English, Telugu and Hindi every 8 s.
   - It shows the next ten tokens, and keeps "Emergency patients are seen first. If you feel worse, tell
     the nurse now." in all three languages.
   - Tap "Turn on announcements" once so the browser allows the chime and speech.
   - Screenshots: `docs/screenshots/l2-display-en.jpg`, `l2-display-te.jpg`.
2. **Queue page: replay 2026-08-25 at 60×.**
   - Each row shows the token, "~N min" (F4 expected wait) with the p10–p90 band in the tooltip, and the
     header shows the average wait and the backtest MAE (Simulated tag).
   - Say: "On two simulated holdout days the estimate is within 0.2 min for Levels 1–3. Level 5 is
     under-estimated because later emergencies jump ahead, and the estimate says so."
3. **Token call (step 2):** after the chest-pain-as-"gas" Level 2 arrives, press "Call next → Room 1".
   - The Level 2 is called ahead of earlier Level 4s; the display shows its token and plays the chime.
   - The display has no clinical detail, by design.
   - "Seen" on the called row ends the consult.
4. **Re-check (step 5):** a Level 3 passes 60 min queue time.
   - Its row shows the amber "Re-check vitals"; the tooltip says "Waited 64 min, Level 3 target is
     60 min (primer Section 2)".
   - Click it: the console opens with the form loaded and the vitals cleared and ringed.
   - Enter worse vitals and triage. The level goes up and the reminder clears.
   - A calmer re-check never lowers it; only a doctor override with a reason can.
   - The bottom-left counter and the "Due for re-check" chip filter the queue to these patients.

**Before the demo:** nothing sees patients during a replay unless someone presses Call next and Seen,
so a long replay piles up waiting patients and re-check prompts. Either call patients every few seconds
while it runs, or start the replay with `limit` and run it for about 10 minutes before step 5.

**Simulated, and labelled so:**
- room names;
- re-check repeat intervals and the Level 5 courtesy check (team-chosen);
- the ABSTAIN 5 min target (ours);
- the backtest day.

**Real:**
- arrival times, token numbers and consult minutes from the pack;
- our pipeline's levels;
- the primer's Level 2–4 targets;
- times from real clicks.

### L2 tiers 2–3: doctor view, browser dictation, kiosk, sign-in

Checked on the real backend on 18 Dec (`feat/l2-tier23`).

5. **Kiosk** (a tablet or a third window): open `/kiosk`.
   - Tap తెలుగు, enter age 58 on the number pad, then pick sex and "Family member".
   - Tap జ్వరం (fever) and దగ్గు (cough), type "since 3 days", tick consent and finish. The code
     K-1 shows in huge type with "Please wait. A nurse will check your pulse and BP."
   - Start over in English and tap **Chest pain**. The kiosk skips the rest of the form and shows a red
     full screen, "Go to the nurse desk now", with the code. Every staff screen gets a red banner.
   - Say: "The kiosk never triages and never shows a level. The urgent chips are exactly the problems
     that raise a red flag in our pipeline on their own."
   - Screenshots: `docs/screenshots/l2-kiosk-problems-te.jpg`, `l2-kiosk-urgent.jpg`, `l2-kiosk-code-te.jpg`.
6. **Nurse loads the kiosk draft:** in the console, open "Kiosk drafts (2)". Urgent drafts are listed first.
   - Load K-1. The form fills in the complaint, age, sex and arrival mode. The vitals are empty and
     ringed: measure them and triage as normal.
   - Screenshot: `docs/screenshots/l2-console-kiosk-loaded.jpg`.
7. **Browser dictation:** under the complaint box, "Dictate (browser)" shows when the Whisper button
   doesn't (LLM layer off), in en-IN, hi-IN or te-IN from the UI language.
   - Chrome sends the audio to its online speech service, so dictate a synthetic case only.
8. **Doctor view** (`/doctor`): pick Room 1 and press "Call next to Room 1". The display shows the token.
   - The page shows the token, level, complaint, the triage reasons (L1's handover replaces them once
     merged), the rules fired and the vitals with their cleaning notes.
   - Type a consult note and save. The audit log records only "consult note saved, N chars".
   - "Change level" is the doctor override and needs a reason. Press "Seen". "My patients today" lists
     the consult with its measured length.
   - Doctor names are a simulated roster.
   - Screenshot: `docs/screenshots/l2-doctor-view.jpg`.
9. **Sign-in (optional, F18):** off by default, so steps 1–8 work with the role switch.
   - To show it, start the server with `AUTH_ENABLED=true` and `NURSE_PIN`/`DOCTOR_PIN`/`ADMIN_PIN` in
     `backend/.env`.
   - Opening any page goes to `/login`. Sign in as a nurse: the top bar shows the name and role instead
     of the switch.
   - Show a refused write: a nurse sending `role: doctor` to de-escalate gets 403, and so does an admin
     pressing Call next ("admin can read but cannot act on patients").
   - Five wrong PINs lock that role for 5 minutes. After 15 min without activity the session ends, with
     a "Session ends in 2 min" warning first.
   - Login, logout, timeout and lockout are audited, never the PIN.
   - Sessions live in server memory: a restart signs everyone out.
   - Screenshots: `docs/screenshots/l2-login.jpg`, `l2-console-signed-in.jpg`, `l2-queue-admin-refused.jpg`.

**Simulated:** the doctor roster, room names, and the kiosk patients (demo input).
**Real:** consult minutes from clicks, the kiosk's urgent check (backed by the pipeline's red flags), and
the sign-in rules.

### L2 tier 4: patient phone page, missed tokens, referrals, tasks, wait model v2

Checked on the real backend on 18 Dec (`feat/l2-tier4`).

10. **Patient status page:** scan the QR code on `/display` (it opens `/status/find`), or the one on the
    console result card (`/status/<token>`). Set `VITE_PUBLIC_URL` to the laptop's LAN address so a phone
    can reach it.
    - The page shows people ahead, the wait band, "Go to Room 2 now" once called, and the likely
      department with directions after the nurse accepts. Room and floor numbers are a simulated layout.
    - It switches between Telugu, Hindi and English, and asks for feedback after the visit.
    - Say: "No complaint, level or flag ever reaches this page; the API has no field for them."
11. **Missed token:** on `/doctor`, Call next, then "Not present". The display shows "Token N missed,
    please come to the desk". Call next skips that patient for 10 min; the 3rd miss closes the visit as
    "left without being seen".
    - "Move to Room 2" is audited. The Queue page marks the suggested room on Call next.
12. **Referral:** in the doctor view, Refer → Cardiology, urgent, with a reason. The note starts from the
    handover summary, or the stored triage until L1's endpoint is merged.
    - On `/referrals` a teammate (simulated department) presses Acknowledge. "Patient sent" stays
      disabled until all three checklist items are ticked.
13. **Tasks and notes:** in the doctor view, "Request re-check" puts a task in the nurses' `/tasks` inbox,
    due in 15 min and red once overdue. The nurse's re-check triage closes it.
    - Visit notes appear live on the console result card and in the doctor view.
14. **Wait model v2:** the Queue header shows the model in use ("v2 beat v1 on the holdout days (MAE 5.67
    vs 23.9 min)") and the live MAE from real calls.
    - Say: "v1 is as good for Levels 1–3, about 0.2 min. v2 learns that later emergencies jump ahead, so
      Level 5 drops from 75 to 17 min."
    - The console result card and the patient page say why the wait is long, for example "2 emergencies
      arrived ahead of you", "busier than a usual Monday at 10:00", or "Room 2 on break (simulated)".

**Simulated:** room/floor directions, the doctor roster and breaks, receiving departments, and the
backtest days behind v1 vs v2.
**Real:** the pack's arrival and consult times, the pipeline's levels, live accuracy from real calls, and
the audit trail.

### L2 T5: accessibility, consent, kiosk questions, consult template, thermal token

15. **Large text:** "A+" in the header sets the root font to 120%. The kiosk reads each prompt aloud ("Read aloud").
16. **Consent:** tick "Patient agreed to digital triage support" on the kiosk or in the console. It is stored and audited.
    - With sign-in on, opening a slip or record writes a `view` audit entry.
    - Five wrong PINs show a banner to the admin.
17. **Kiosk Questions:** OPD hours (from the pack README), tokens, feeling worse, and department locations (simulated).
18. **Consult template:** in the doctor view, Seen stays refused until complaint, findings, plan and "Identity checked" are filled.
19. **Print token:** "Print token" on the result card opens the 58 mm slip with a QR code.
