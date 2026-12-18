# Feature build progress: Laptop 3 (operations, analytics, simulation, governance)

## Phase 1 (18 Dec): sim regression pin, shared ops precompute, F7 staffing what-if

**Landed (branch `feat/l3-tier2`)**
- Regression pin `backend/tests/features/test_sim_regression.py` + `sim_pins.json`: headline numbers and a SHA-256 of the whole `SimResult` (FCFS and Nexus). Cases: synthetic fixture with true levels (every day, 25 Aug, and a busy day with all 200 visits on one date so patients queue), always run; real pack 25 Aug with true levels (skipped without `data/`); `GET /api/simulation` defaults for the fixture and the pack, pinned per `versions.models` (pinned here with `stub`; a laptop with the real bundle skips until it pins, `NEXUS_UPDATE_SIM_PINS=1`).
- Shared precompute: `backend/tools/ops_precompute.py` → `backend/reports/ops_visits.csv` (gitignored), `nexus/features/l3/opsdata.py` (`load_visits` cached by mtime, on-demand day fallback). Run here: 30,327 visits over 38 days in 20.4 s with the stub models (no model binaries on this laptop; expect slower with the real bundle).
- F7: `GET /api/simulation?doctors=1..5` (default 2, in the cache key, passed through `cfg.sim`); `queue_model.run_queue` adds an `end_ts` column and `utilisation(served, doctors)` (busy / available minutes, opd_start to the last consult); `nexus/sim/staffing.py`; `GET /api/simulation/staffing?date=` (Nexus at 1–5 doctors, FCFS at 2 as reference). SimPanel: 1–5 doctors control, Recharts line chart (emergency p90, all p90, FCFS reference), utilisation line, "2 doctors is the brief; other counts are what-if" + simulated pill.

**Real vs simulated**: arrivals and consult minutes from the pack; levels from our pipeline; order and start times from the simulator; any staffing other than 2 doctors is a what-if (`simulated: true` in the API).

**Known gaps**
- `SimulatedTag` and `i18n/features/` don't exist until the scaffold lands: the panel uses a plain "simulated" pill and English text; swap to `SimulatedTag` and `i18n/features/l3-staffing.json` after merging the scaffold. `mocks/features/l3-staffing.ts` is wired by the scaffold's glob.
- Levels here come from stub models (no Level 5 at all, so `level5_median` is null); rerun the staffing table and re-pin the API case on a laptop with the real model bundle.
- Utilisation counts the OPD as open until the last consult ends (the pack has no closing time).

## Phase 2 (18 Dec): F8 OPD operations dashboard

**Landed (branch `feat/l3-tier2`)**
- `nexus/features/l3/ops.py` + `api/ops.py`: `GET /api/ops/day?date=` (arrivals, arrivals by hour, peak hour, level mix, department load, top flags, language mix, age bands, arrival modes, emergencies, abstains, FCFS vs Nexus emergency median and all-patient p90) and `GET /api/ops/overview` (38 days with split and session, weekday averages, weekday x hour heatmap). Every section carries `source`: `pack`, `pipeline` or `simulation`. `config/features/ops.yaml` (holidays, top flags, age bands).
- Precompute now writes `ops_visits.meta.json` (data dir + config hash); `load_visits` only trusts a file built from the running settings and otherwise computes the day on demand (gitignored too).
- `pages/Ops.tsx` + `pages/ops/` (day strip for all 38 days, KPI row, arrivals by hour, level mix, department load, heatmap, flags, languages, age bands, arrival modes; a source chip with a tooltip on every panel), `api/features/l3-ops.ts`, `i18n/features/l3-ops.json` (en/hi/te), `mocks/features/l3-ops.ts`.
- 25 Aug: 907 arrivals, peak 10:00 with 214; overview: 38 days, Sundays (5) and Independence Day marked; Mon average 1,142, Sun 264.

**Real vs simulated**: arrivals, hours, ages and arrival modes from the pack; levels, departments, flags and languages from our pipeline (stub models on this laptop: no Level 5); the wait KPI from the simulator (2 doctors).

**Known gaps (waiting for the scaffold)**
- `api/ops.py` is not registered in `create_app` and `/ops` has no route yet: the scaffold adds both (stub files); on merging, keep this branch's `api/ops.py` and `pages/Ops.tsx`.
- `pages/ops/useOpsT.ts` reads `i18n/features/l3-ops.json` directly; switch to `useT()` once the scaffold merges feature dictionaries. The simulation chip becomes `SimulatedTag` then.
- Hindi and Telugu text needs a native speaker's proofread.

## Phase 3 (18 Dec): F9 department load and overload alerts

**Landed (branch `feat/l3-tier2`)**
- `config/features/overload.yaml`: `window_min: 60`, `busy_at: 0.8`, `overloaded_at: 1.0`, `check_every_s: 15`, team-chosen `capacity_per_hour` for all 13 departments (set near each department's 90th-percentile hourly load in the pack, so a normal day trips it only at its busiest hours; General Medicine 85/h), and one suggestion line per department (default: another desk or a doctor from a quieter department; casualty: call the on-call doctor).
- `nexus/features/l3/overload.py`: `department_load` (per department: routed in the window of queue time, capacity, load, ok/busy/overloaded, waiting, overdue, oldest wait, suggestion + `suggestion_key`); `OverloadWatcher.check` publishes `{"type": "overload.changed", "changes", "load"}` on the queue hub and audits each change as `overload_changed` (actor `system`, reason e.g. "General Medicine: ok -> busy (73 in 60 min, capacity 85, simulated)"); `OverloadWatcher.run` is the startup loop. `nexus/features/l3/config.py` reads `config/features/<name>.yaml` until the scaffold's `cfg.features` exists.
- `GET /api/ops/live` → `LiveLoad` (`capacity_simulated: true`).
- Web: `components/slots/overlay/l3-overload.tsx` (banner: "General Medicine overloaded: 91 in the last hour (capacity 85, simulated)", suggestion line, "suggestion only; nothing happens automatically", hide until the alert set changes, link to /ops past two departments); live panel `pages/ops/LivePanel.tsx` at the top of /ops (all 13 departments, load bar, status, waiting, overdue, oldest wait); `api/features/l3-overload.ts` (polls every 15 s), `i18n/features/l3-overload.json` (en/hi/te, department names included), `mocks/features/l3-overload.ts`.
- Tests: `tests/features/test_overload.py` (14: thresholds at 67/68/84/85, window edges, ordering, watcher publishes and audits only changes, casualty suggestion, endpoint, run loop, pack sanity: GM at 85/h is reached in 0–25% of hours over four train weekdays); vitest banner (5) and live panel (1).
- Checked live with a 25 Aug replay (preview server on a scratch DB, watcher started by hand): banner and panel follow the replay; 10 `overload_changed` audit rows between 08:00 and 13:00 queue time.

**Real vs simulated**: patient counts, waits and overdue flags come from the live queue (real triage or a pack replay through our pipeline); department capacities are team-chosen and labelled simulated everywhere (`capacity_simulated: true`, banner and panel tags, audit reasons).

**Known gaps (waiting for the scaffold)**
- Not wired yet: the scaffold registers `api/ops.py`, starts `OverloadWatcher().run(app, stop)` through `events.on_startup`, adds the `/ops` route and the overlay slot host (the banner exports `default` + `order = 30`).
- **Check after merging**: today's `api/ws.ts` treats every socket message as a queue item, so an `overload.changed` event crashes the queue page (`event.item` undefined; seen in the preview). The scaffold's typed feed must ignore or route unknown types; verify with the watcher running before opening the PR. Then the banner can listen for `overload.changed` instead of polling.
- Counts come from queue rows of any status; switch to `triage_history` once the scaffold adds it (patients removed from the queue then still count).
- At replay speeds above about 60x one 15 s check spans several queue minutes, so short spikes can be missed between checks (the live panel still shows the current state).

## Phase 3b (18 Dec): scaffold merged into `feat/l3-tier2` (origin/feat/scaffold, PR #12), F9 wired

- Kept this branch's `api/ops.py`, `pages/Ops.tsx`, `config/features/{ops,overload}.yaml` over the scaffold stubs (`enabled: true` kept).
- `api/ops.py` registers `events.on_startup` (starts `OverloadWatcher.run`, unless `overload.enabled` is false) and `on_shutdown` (stops it). The DB work runs in a worker thread; publishing stays on the event loop.
- The window count now comes from `intake_records` (arrival time) + the latest `triage_history` entry (department), so patients seen and gone from the queue still count; queue rows still give waiting/overdue/oldest wait. New test for it.
- Web: `useT()` replaces the local ops/overload translators (deleted `pages/ops/useOpsT.ts`); `SimulatedTag` on the banner, the live panel and the staffing what-if; `useOpsLive` refetches on the `overload.*` feed event and still polls every 15 s (the replayed queue clock moves the window without events). The overlay host picks up `l3-overload.tsx` by its `order = 30`; the scaffold's typed feed means `overload.changed` no longer reaches the queue cache (the crash seen in Phase 3 is gone).
- Earlier "waiting for the scaffold" gaps for F7, F8 and F9 are closed except the native-speaker proofread of hi/te.

## Phase 4 (18 Dec): F23 full-day side-by-side replay (branch `feat/l3-tier3`, from `feat/l3-tier2`)

- `config/sim.yaml`: `timeline.max_rows: 1500` (busiest day 10 Aug has 1,165 arrivals), `timeline.include_end: false`; `GET /api/simulation?include_end=true` adds `end_min` per row. Default calls are byte-identical (regression pins unchanged; test compares with and without).
- `pages/ReplayCompare.tsx` + `pages/replay/`: FCFS and Nexus panels from one timeline, one `requestAnimationFrame` loop drawing two canvases (waiting room as dots in level lanes, one desk per doctor with the patient's level and consult progress), React counters refreshed every 120 ms; 60x/120x/300x, play/pause, restart, scrubber 08:00 → last consult; 1–5 doctors (F7; anything but 2 carries `SimulatedTag`); counters per panel: seen/arrived, emergencies waiting now, longest current emergency wait, Level 1–2 seen within 15 min (among those whose outcome is known: seen, or still waiting past 15 min), Level 5 median so far (orange on Nexus when worse than FCFS). Caption with sources. Reduced motion: time moves in one-second steps.
- `pages/replay/counters.ts` (pure: counters, lanes, doctor assignment that never double-books, day end) + vitest (5) and a page test (4). en/hi/te in `i18n/features/l3-replay.json`.
- Frame rate on 10 Aug at 300x, headless Chromium on this laptop: 60.1 fps, worst frame 16.8 ms. Screenshot `docs/screenshots/l3-replay.jpg` (10:30 on 10 Aug: FCFS 11 emergencies waiting, longest 38 min, 60% within 15 min; Nexus 1 waiting, 100%).
- Stub models here: no Level 5 patients, so the Level 5 counter shows "—"; with the real bundle it shows the cost.

## Phase 5 (18 Dec): F20 trends with spike alert, F21 daily briefing

- `config/features/trends.yaml`: seven series (fever: pipeline fever duration or fever words in en/Hinglish/hi/te; dengue warning `RF_DENGUE_WARNING`; diarrhoea/vomiting words + `RF_SEVERE_DEHYDRATION`; snakebite; scorpion; dog bite words; heat `RF_HEAT_STROKE`), the spike rule (`baseline_days: 7, sd: 2.0, min_count: 5, min_sd: 0.25`) and the synthetic outbreak (dengue, +3/6/10/15/20 over the last five days).
- `nexus/features/l3/trends.py` + `GET /api/trends?from=&to=&simulate_outbreak=`: daily counts, rates per 100 arrivals, band (baseline → threshold), spike days. Sundays and Independence Day are shown but neither judged nor used as baseline (their case mix differs: before this rule the "spikes" were almost all Sundays); spike days are left out of later baselines so an outbreak does not raise its own bar. Complaints are read from the intake files (the precompute keeps no free text).
- **Honest result on the pack (stub-model flags):** no outbreak. The rule flags borderline days only: fever on 3, 5 and 8 Sep (about 30 per 100 vs a band top of about 29.5) and diarrhoea/vomiting on 12 and 18 Aug (about 7.1 per 100 vs about 7.0 and 6.0). Dengue, snakebite, scorpion, dog bite and heat: none. The panel says "Above the band" with a line that these are borderline days, not an outbreak; "Simulate outbreak" adds the labelled synthetic dengue counts (alert on the last three days).
- `nexus/features/l3/briefing.py` + `GET /api/briefing?date=` (A4 HTML, slip style, every value escaped): KPIs, FCFS vs Nexus wait (simulated), level mix, top departments, overload episodes by queue time (the watcher now also stores each status change as `feature_records` kind `overload_episode`), trend spikes that day, alert stats (L1 `alerts`), re-check compliance (L2's `/api/reassess/compliance` through ASGI when that route exists), model monitoring (F24, when present), open at close (waiting patients with complaint, open referrals, pending tasks, unacknowledged alerts). Empty sections are left out; one failing section never loses the rest. "Print briefing" on /ops.
- Precompute stamp now uses a pipeline-only hash (everything but `config/features/*.yaml`), so tuning a feature YAML does not force a 20 s recompute.
- Tests: spike rule on synthetic series (jump, busy Monday, small counts, reduced sessions, outbreak bar), endpoint rates and simulated outbreak, briefing escaping a `<script>` complaint, empty sections left out, sections appearing when their tables fill, 404. Web: trends panel (7 multiples, toggle, simulated line), briefing link. The overload test app keeps the lifespan's watcher idle (it raced the test's watcher).

## Phase 6 (18 Dec): F24 model monitoring, F15 staff vs AI

- `config/features/monitor.yaml` (window 200, min_live 30, psi_watch 0.10, psi_drift 0.25, abstain band ±0.05, 10 p_emergency bins, holdout reference). `tools/monitor_reference.py` → `reports/monitor_reference.json` (gitignored; aggregate shares of the 5,533 holdout visits; recomputed on demand when missing or built from another pipeline).
- `nexus/features/l3/monitor.py`: level mix, abstain rate, p_emergency histogram, language, junk rate, arrival mode, age band and missing rate per vital; PSI per input, status ok/watch/drift/too few; a plain line for each drifted input ("Missing SpO₂ shifted: missing 100% vs 12% in holdout"). `GET /api/monitor` (last N triages from `triage_history` + `intake_records`), `POST /api/monitor/file` (a CSV triaged and compared, not stored: the Batch page does not write `triage_history`, so this is the "odd file" check), `briefing_rows` feeds the daily briefing.
- `nexus/features/l3/disagreement.py` + `GET /api/monitor/disagreement?date=`: each visit's last accept/escalate/override against its triaged level: agreement rate, 6x6 matrix, by role, grouped top reasons, list with direction and links to `/emergencies?visit=`. Real actions only.
- `pages/Monitor.tsx` + `pages/monitor/`: tab "Model" (paired holdout/live bars per input, PSI, status chips, the line, live window vs checked file, CSV upload) and tab "Staff vs AI" (live matrix next to the holdout AI-vs-label matrix from `/api/metrics`). en/hi/te.
- Checked on the real pack (stub models): replaying 26 Aug (holdout) at 3600x leaves every input green (all PSI < 0.04, abstain 10% vs 11%); a 120-row file with every patient ambulance-referred and BP, pulse and SpO₂ blank turns arrival mode, missing vitals, level mix and emergency probability red (abstain 89%: the vitals gate). Staff tab with 4 real actions: 3 of 4 agreed, one doctor override L1 → L4 listed.
- Precompute and reference stamps now include the model files present (names and sizes), so a laptop with the real bundle does not trust stub-model outputs.

## Phase 7 (18 Dec): F19 natural-language analytics

- `config/features/analytics.yaml`: 12 templates (arrivals by hour, busiest hour, level mix, department load, emergencies, median wait FCFS/Nexus, complaint trend, abstain rate, top red flags, compare two days, alert stats, overload episodes), keywords in matching order (department before "busiest"), range words (holdout, train, test, August, September; clamped to the pack's 3 Aug – 9 Sep), default day 25 Aug, max question 300 chars, and 12 example questions with their expected template.
- `nexus/features/l3/analytics.py` + `POST /api/analytics/ask`: with an LLM provider on, `providers.complete_json` maps the question to `{template, dates, policy, series}`, validated against the template enum and the pack's days; any failure (no key, bad JSON, unknown template, a day outside the pack) falls back to the offline keyword matcher. The server runs the template and writes one fixed sentence from the numbers, so the LLM never writes numbers, SQL or code. Every answer says how it was read ("I read this as …"), who mapped it (keywords / AI), its sources (pack / our pipeline / simulation / queue) and whether it is simulated. 422 when nothing maps, 404 for an unknown day, 503 without the pack.
- Checked on the real pack (stub models): all 12 examples map offline and answer (e.g. 25 Aug: General Medicine 346, 43%; 10 Aug busiest hour 10:00 with 278; FCFS emergency median 37.8 min vs 0.2 under Nexus, simulated; diarrhoea/vomiting spike days 12 and 18 Aug in the train weeks).
- Web: "Ask the data" panel on /ops (`pages/ops/AskPanel.tsx`): six example chips (shown translated, sent in English), read-as line, mapping chip, source chips, `SimulatedTag`, bar or line chart, table with translated headers and departments. en/hi/te in `i18n/features/l3-analytics.json`. Tests: 18 backend (12 examples, date words, validation, invalid LLM output falls back, a valid LLM mapping still gets its numbers from the data, offline answers), 4 web. Screenshot `docs/screenshots/l3-analytics.jpg`.

## Phase 8 (18 Dec): F35 digital-twin scenario lab (branch `feat/l3-tier4`, from `feat/l3-tier3`)

- `nexus/sim/twin.py`: `Scenario` (day, policy, base doctors 1–8, roster blocks, break window, arrival multiplier with seeded resampling and ±5 min jitter, mass-casualty surge of N Level 1–2 patients copied from the day's emergencies over 10 min, consult multiplier, doctors' start shift, nurse triage desk with 1–2 nurses at 0.5 min, aging, policy) and `run_scenario`: the `queue_model` calling rule with a doctors-on-duty step function (non-preemptive: a consult in progress finishes before a break or shift end). Outputs: SimResult, Level 5 median, doctor-hours, utilisation per doctor, nurse-desk vs doctor waits with the bottleneck, queue length every 15 min, surge patients' waits. **The default scenario reproduces `nexus.sim.simulate` exactly**: tested against the pinned fixture busy day and the pinned pack day (FCFS and Nexus SHA-256 equal).
- `optimise`: 36 rosters (1–4 doctors all day, plus 1–2 extra doctors in 08–11, 09–11, 09–12 or 10–12) in about 0.9 s; fewest doctor-hours meeting emergency p90 ≤ 15 min and the all-patient p90 limit (`config/features/twin.yaml`).
- `api/twin.py`: `GET /twin/config`, `POST /twin/run`, `GET/POST /twin/scenarios` (`feature_records` kind `scenario`, audited `twin_save`), `POST /twin/scenarios/{id}/delete` (audited `twin_delete`, record kept), `POST /twin/optimise`.
- `pages/Twin.tsx` + `pages/twin/`: form, Run (only on click), result (6 stats, bottleneck line, queue chart with doctors on duty, utilisation bars), saved list with compare up to three side by side, optimiser with "Use this roster". `SimulatedTag` on every card. en/hi/te `i18n/features/l3-twin.json`.
- **Interesting results on 25 Aug (stub-model levels):**
  - **Mass casualty, 30 Level 1–2 arrivals at 10:00:** surge patients waited 36 min median (43 p90) under FCFS vs 3.1 (4.4) under Nexus. All-patient p90 is 76 vs 92 min: the price is paid by the mild patients.
  - **One triage nurse at 30 s per patient** becomes the bottleneck at the 10:00 peak (214 arrivals an hour, over the desk's 120 an hour): desk p90 117 min, doctor wait 0.5 min. Two nurses: desk p90 1.2 min.
  - **Optimiser on the surge day, all p90 ≤ 60:** 2 doctors all day plus a third 09:00–11:00 gives 14.0 doctor-hours, emergency p90 1.1 min, all p90 25 min. The brief's 2 doctors give 13.5 doctor-hours and an all p90 of 92 min.
- Tests: default equals pinned (fixture and pack), one doctor worse than two, surge raises FCFS emergency waits and Nexus protects the surge patients, more doctors / slower consults / fewer arrivals move waits the right way, seeded resampling repeats, nurse desk adds 30 s, duty step function, API run/save/list/delete/optimise with audit rows. Web: 4 page tests. Screenshot `docs/screenshots/l3-twin.jpg`.

## Phase 9 (18 Dec): F36 forecasts, remaining capacity, staffing recommendation

- `config/features/forecast.yaml`: holidays use the Sunday (reduced-session) profile, hours 8–13, close 14:00, `casualty_beds: 6` (simulated), staffing targets (emergency p90 ≤ 15, all p90 ≤ 60) and the roster grid (2–3 doctors plus 1–2 extra in a morning window).
- `nexus/features/l3/forecast.py`:
  - Weekday × hour profiles from the train days only.
  - Holdout evaluation vs "same weekday last week" → `reports/forecast.json` (gitignored; recomputed when the pipeline hash changes).
  - Emergency share, department mix and age groups per weekday from our pipeline's levels.
  - Live remaining capacity: a minute-by-minute fluid model; after closing with nobody waiting it says so instead of counting the wall clock as overrun.
  - Staffing recommendation: the last train day of each weekday, scaled to the forecast and run through the F35 twin under the grid.
- `api/forecast.py`: `GET /forecast?date=`, `/forecast/evaluation`, `/forecast/capacity`, `/forecast/staffing?weekday=`.
- **MAPE on the holdout week:** weekday profile **6.9%** vs same weekday last week **8.4%**.

  | Day | Actual | Profile | Last week | Profile APE | Last-week APE |
  |---|---|---|---|---|---|
  | Sun 23 Aug | 257 | 264 | 274 | 2.7% | 6.6% |
  | Mon 24 Aug | 1142 | 1148 | 1156 | 0.5% | 1.2% |
  | Tue 25 Aug | 907 | 912 | 905 | 0.5% | 0.2% |
  | Wed 26 Aug | 942 | 833 | 806 | 11.6% | 14.4% |
  | Thu 27 Aug | 867 | 823 | 776 | 5.1% | 10.5% |
  | Fri 28 Aug | 656 | 827 | 821 | 26.1% | 25.1% |
  | Sat 29 Aug | 762 | 751 | 768 | 1.4% | 0.8% |

  By hour (profile / last week): 08 9.8/14.2, 09 11.2/14.0, 10 14.1/14.3, 11 7.4/7.4, 12 9.4/11.8, 13 14.3/19.2 %. Friday 28 Aug is an unusually quiet day that neither method expects.
- **Staffing (simulated, stub-model levels):**
  - Mondays: 2 doctors plus 2 more 10:00–12:00 (16.0 doctor-hours, all p90 47 min vs 162 with 2 doctors).
  - Tuesdays: a third doctor 09:00–11:00.
  - Wednesday–Saturday: the brief's 2 doctors meet the targets.
- `pages/Forecast.tsx` + `pages/forecast/Panels.tsx`: day forecast (bars, with the pack's actual as a line on pack days), departments and ages, accuracy tables, live capacity sentence with simulated casualty beds, staffing per weekday; source chips and `SimulatedTag`. en/hi/te.
- Tests: capacity maths on a fixed queue (clears 14:20, keeping up, after close, empty after close), Sundays/holidays share a profile, holdout Monday within the reported MAPE and profiles from train days only, API (5 endpoints, 422 for Sunday staffing). Web: 3 page tests. Screenshot `docs/screenshots/l3-forecast.jpg`.

## Phase 10 (18 Dec): F37 data-quality dashboard, F38 safety board and incidents

- **F37** `nexus/features/l3/dataquality.py` + `GET /api/dataquality`: per vital the missing / implausible / fixed shares from the real cleaner's states (ops precompute), BP recorded as 0, junk complaints, the language mix, and the same by day. "What the cleaner fixed" re-runs `nexus/vitals.py` on five real visits per kind, so the note is the cleaner's own.
  - **Pack numbers:** BP missing 22.4% (fixed 1.4%, swapped pairs), pulse implausible 0.9%, SpO₂ implausible 1.2%, temperature fixed 4.5%.
  - **Fixes found:** 1,270 °F read as °C and 79 decimal slips (3.86 → 38.6). BP 0 on 374 visits (1.2%), junk complaints on 993 (3.3%).
  - The "Data quality" tab on `/monitor` shows the per-vital table, languages, problems by day and the examples.
- **F38** `nexus/features/l3/safetyboard.py` + `GET /api/safetyboard?date=`: seven sections, each naming its source.
  - The sections are alerts, Level 1–2 time to first assessment, overdue now, unattended Level 1–2 (no staff action after 10 min), re-check compliance, missed tokens / left without being seen, and rule hits per 100 triages vs the holdout run.
  - Sources: L1's `alerts`; `tokens` + `actions`; the live queue; L2's `/api/reassess/compliance` through ASGI when installed; `tokens` with ≥ 3 missed calls and never seen; `triage_history` vs `rule_hits.json`.
  - A section whose source has no rows is `available: false` with a reason, never zeros. Alerts acknowledged by the demo carry `SimulatedTag`.
- **Incidents:** `POST /api/incidents` (type / severity validated against `safetyboard.yaml`, optional visit, anonymous option) → `feature_records` kind `incident`, audited `incident_report`; anonymous reports are audited as role `anonymous`. `GET /api/incidents` returns the list, a daily trend by severity and counts. `POST /api/incidents/{id}/review` sets open / reviewing / closed, audited `incident_review`.
- `pages/SafetyBoard.tsx` + `pages/safetyboard/Incidents.tsx`: section cards, report form, trend chart, list with review status and visit links to `/emergencies?visit=`. en/hi/te.
- Checked live: a console triage today shows in rule hits, first assessment, overdue and unattended; alerts, tokens and re-check say "no data yet" because L1's and L2's packs are not on this branch. The anonymous incident is in the audit log and the chain verifies.
- Tests: data quality on the pack (counts, °F example maths, swapped BP, BP 0, five examples per kind), safety board with empty tables (every section "no data", no metrics) and filled tables (exact alert, first-assessment, overdue, unattended, token and rule-hit numbers), incidents (anonymous audit, invalid type/severity/status 422, review 404, list order, trend). Web: 4 tests. Screenshots `l3-safetyboard.jpg`, `l3-dataquality.jpg`.

## Phase 11 (18 Dec): F39 system status, backup and retention

- `nexus/features/l3/system.py` + `GET /api/system`: pipeline / config / model versions, package versions, models loaded, SQLite journal mode, DB and WAL size, uptime, request latency p50/p95 over the last 2000 requests (a pure ASGI timing middleware), disk free, last backup and the startup integrity check (`PRAGMA integrity_check`).
- **Backups:** SQLite's online backup API (safe while the server writes, WAL included) into `backups/nexus-<time>.db`, every 60 min from a startup task and on demand with `POST /api/system/backup` (admin only once sign-in is installed; audited `system_backup`). The newest 24 are kept. Restore is a manual, documented step with the server stopped: `docs/backup-restore.md`.
- **System events** (start, stop, integrity, backup, backup_failed) are `feature_records` kind `system_event`. Downtime is the gap between a stop (or the last event, if the server was killed) and the next start; clean vs unclean is shown.
- **Retention:** `tools/purge.py --older-than-days N [--dry-run] [--backup]` deletes queue, actions, triage history, intake, alerts, feature records and tokens older than N days. It never deletes audit rows (the hash chain would break) and appends a `purge` audit entry with the counts. Checked on a copy of a live DB: rows removed, `verify_chain` still true.
- `pages/System.tsx`: status tiles, "Back up now", downtime and events lists. en/hi/te. Screenshot `docs/screenshots/l3-system.jpg`.
- Tests: status fields, backup file row counts match the live DB, restart → downtime, 403 for non-admin when auth routes exist, keep-newest pruning, clean/unclean downtime, purge keeps the audit chain verifiable. Web: 4 tests.

## Phase 12 (18 Dec): F45 ops extras, F51 visit search and audit filters

- **F45** `nexus/features/l3/opsextra.py`:
  - `GET /api/ops/flow?date=`: Sankey nodes and links, arrival mode (pack) → level → department (our pipeline). ABSTAIN visits have no department and show as "No department (nurse decides)". 25 Aug: 809 walk-in, 87 family, 11 ambulance; 710 Level 4, 93 nurse now.
  - `GET /api/ops/summaries`: Monday-start weeks and calendar months over the pack days, partial ones marked. Weeks of 3, 10, 17, 24 and 31 Aug have 5,496 / 5,194 / 5,489 / 5,532 / 5,652 arrivals. August (29 days, partial) has 22,845, about 788 a day.
  - `GET /api/ops/times`: registration → call (token `called_at` or the first `call` action) and call → seen (the `seen` action), median and p90, and consults and median consult minutes per room. All of it comes from the live database (real clicks), and the endpoint says "no calls recorded yet" until there are some.
  - CSV download on every ops table: days, hours, levels, departments, weekday × hour, flags, languages, ages, arrival modes, live departments, trends, flow links, rooms, summaries. Quoting follows RFC 4180, with a UTF-8 BOM for Excel, and text starting with = + - @ is kept as text (formula-injection guard).
- **F51** `nexus/features/l3/search.py`:
  - `GET /api/ops/search?q=`: visits on today's queue-clock date, matched by visit-id substring (3+ characters), token number (`3`, `#3`, `T3`) or complaint words (all of them, any order). Newest first; each hit links to `/emergencies?visit=`.
  - `GET /api/ops/audit?action=&role=&visit=&date=&tz_offset_min=`: the filtered audit log. The chain check runs over the whole log, so a filter never hides a broken chain.
  - `pages/Audit.tsx` has action / role / visit / date filters, reads `?visit=` from links, and is now translated (en/hi/te).
- `api/audit.py` is not an L3 file, so the filtered query lives in `api/ops.py`.
- Checked live: three console triages, two calls and one seen. Times, search ("chest pain") and the audit role filter all match, and the chain is valid.
- Tests: flow links add up at both stages; weeks and months cover every day; measured times on a fixed queue (7.5 / 8.0 min, rooms); search by id / token / words / other day; audit filters plus tampering still reported; local-date offset. Web: CSV quoting, times, summaries, flow, search (Hindi), audit filters (3), CSV buttons on the Ops page.
- Screenshots `l3-flow.jpg`, `l3-summaries.jpg`, `l3-search.jpg`, `l3-audit-filters.jpg`.
