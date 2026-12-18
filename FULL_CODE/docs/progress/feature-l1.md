# Feature build progress: Laptop 1 (scaffold, emergency coordination, clinical input safety)

## Phase 0: scaffold (18 Dec, branch `feat/scaffold`)

**Landed** (00-OVERALL-SPEC.md Section 4):
- Backend:
  - `config/features/*.yaml`: 36 files with owners L1/L2/L3, loaded as `Settings.features`.
  - New tables: `intake_records`, `triage_history`, `alerts`, `tokens`, `feature_records`.
  - Helpers in `db/records.py`.
  - Queue actions `call`/`seen`, which change only the status; `seen` leaves the queue.
  - Re-triage keeps the more urgent of the new and the current level, and says so in the audit reason.
  - Event bus `api/events.py`, wired into triage, replay and queue actions, plus the API lifespan and a middleware registry.
  - `GET /api/queue/{visit_id}/record`.
  - Slip sections (`api/slip_extras.py`).
  - 27 stub routers with OpenAPI tags.
  - `roles: [nurse, doctor, admin]`. Queue actions stay nurse|doctor.
- Web:
  - `api/feed.ts` (`useFeed`): one shared socket; `alerts.*` matches every event of a feature.
  - `ws.ts` ignores events other than upsert/remove.
  - Slot hosts for result, queue-row, intake and overlay. Each slot sits inside an error boundary.
  - `SimulatedTag`.
  - Feature i18n merge (`f.*` keys).
  - Feature MSW handlers.
  - `call`/`seen` types.
  - 17 stub routes, including the full-screen `/display`, `/kiosk`, `/login` and `/status/:token`.
  - Grouped sidebar. Mobile tabs are unchanged.
  - Console `?load=<id>&recheck=1`.

**Checks:**
- Backend: ruff, ruff format and mypy are clean.
- pytest: 853 passed. The 4 failures are in `tests/scan/test_phrases.py`. They already fail on `main` when the real model bundle is present, and CI runs without it.
- `tests/features/test_scaffold.py` adds 12 tests.
- Web: lint, typecheck, 76 vitest and the build all pass (10 new tests).
- Live check: the API was started on a copy of an existing `nexus.db`. The new tables were added, and the 260 queue items and 4,274 audit entries were kept; the audit chain is valid.

**Simulated:** nothing yet. `SimulatedTag` is ready for the packs.

**Known gaps and decisions:**
- **Intake slot:** `getValues()` returns `null` while the form is invalid (for example, no age yet).
- **Event handlers:** they run on the event loop, not in a thread pool, because the WebSocket hub's queues aren't thread-safe. Keep plain handlers quick, or make them async.
- **Triage without enqueue:** `POST /api/triage?enqueue=false` stores nothing and emits no event.
- **Hindi and Telugu:** the new strings (nav, groups, stub page, "Simulated", console load messages) need a native speaker to proofread them.

## Phase 1: F1 emergency alerts (18 Dec, branch `feat/l1-tier1`, based on `feat/scaffold` until PR #12 merges)

**Landed:**
- `config/features/alerts.yaml` with the values from the spec.
- `nexus/features/l1/alerts.py`: raise, ack, escalate_due, the simulated responder, close and stats.
- `api/alerts.py`:
  - `GET /api/alerts?status=open|all&visit_id=`, which returns each open alert's queue-clock `remaining_s`.
  - `POST /api/alerts/{id}/ack`, audited as `alert_ack`.
  - `GET /api/alerts/stats`.
  - Event handlers: a Level 1/2/ABSTAIN triage raises an alert; escalate/override to 1/2 raises one; `seen` closes it.
  - A background loop escalates overdue alerts (audited as `alert_escalate`) and runs the replay auto-ack.
  - Feed events: `alerts.raised`, `.acked`, `.escalated`, `.closed`.
- Web:
  - Overlay: stacked cards with a countdown and Acknowledge sent as the current role; a red bar for escalated alerts; a Web Audio beep for critical alerts, with mute; respects reduced motion.
  - Result-card alert state, with `SimulatedTag` on simulated acknowledgements.
  - en/hi/te strings and a mock API.

**Live run** (API on a fresh database, `vite --mode real`, replay of 25 Aug at 60×):
- 45 alerts in the first three replayed hours.
- First alert `OPD-HRPWA4WW` (Level 2): raised 08:09:21, escalated 08:11:21 (+120 s), simulated acknowledgement 08:11:49.
- Demo case `OPD-4SS70U83` (chest pain described as "gas"): Level 2, a high alert, acknowledged by a nurse after 5 s, audited.
- Stats: 51 alerts, 50 acknowledged, 30 escalated. Median time to acknowledge 88.6 s (p90 129 s); 96% of acknowledgements were simulated.

**Simulated:** acknowledgements during a replay (seeded delay of 20–150 queue seconds, `simulated=True`, `acked_role="simulated"`). The timeouts are team-chosen, and the overlay says so.

**Decisions:**
- **`raise_alert` signature:** it takes `(db, visit_id, level, now, cfg)` rather than the spec's `(db, result, now)`, because escalate/override raise alerts from a queue row, which has no `TriageResult`.
- **Times are when they were due:** `escalated_at` and simulated `acked_at` record when the timeout or delay ran out, not when the 2 s check noticed. Times stay correct at 60×.
- **Alerts follow queue membership:** when a visit leaves the queue (seen, or cleared by a replay), its alerts close in one synchronous step on the event loop, so replaying the same day again raises fresh alerts.
- **Countdown comes from the server:** the overlay shows the server's queue-clock `remaining_s` and refreshes every second while alerts are open, so the browser never guesses the replay speed.
- **Stream test changed:** `tests/core/test_api.py::test_queue_stream` now skips feature events on the shared stream (Part A file, minimal change).

**Known gaps:**
- **After stopping a replay** (this branch, without PR #11), the clock returns to wall time, so a replay alert left open escalates at once and stays until someone acknowledges it. PR #11 freezes the clock instead.
- **"Real" in the stats** counts every alert not acknowledged by the simulated responder. That includes replay alerts still open when the replay stopped.
- **Hindi and Telugu** strings need proofreading.

## Phase 2: F2 handover summary, F3 emergency board and timeline (18 Dec, branch `feat/l1-tier1`)

**F2, handover summary:**
- `nexus/features/l1/handover.py`: `handover_summary(record, result, item, actions)`. A pure template (no model, no LLM) with the spec's seven lines: who, waiting and token; the complaint in the patient's words and language; red flags with their phrase; cleaned vitals with notes (`102.7 read as °F → 39.3 °C`) or `missing`; rules fired; the suggestion and any staff change (`Now: Level 1 after nurse escalation ("looks worse")`); known conditions and medicines.
- API: `GET /api/queue/{visit_id}/handover`. A slip section (order 50) prints the lines HTML-escaped.
- Web: a collapsible "Handover" block on the console result card, with Copy.
- Config: `config/features/handover.yaml`.

**F3, emergency board and timeline:**
- `nexus/features/l1/emergency.py`:
  - `emergency_cases` lists the day's Level 1/2 and nurse-now visits.
  - `case_timeline` gives arrived, triaged, alert raised/escalated/acknowledged, staff actions, called (token room when F6 has one) and seen, with minutes from arrival.
  - `fcfs_comparison`: the real FCFS start from `arrival_log.fcfs_consult_start_ts` against the simulated Nexus start, taken from `api/sim.py`'s cached `simulation()` (read-only, 2 doctors).
- API: `GET /api/emergency/cases?date=` and `GET /api/emergency/{visit_id}/timeline`. For a live visit, `comparison` is null with a `comparison_note` saying why.
- Web:
  - `/emergencies`: the live board (feed-driven, "not yet seen" filter); the timeline with Replay at 10× (a gap is capped at 3 s; reduced motion shows all steps); the card "Seen N min earlier than first-come-first-served (FCFS time from the pack; Nexus time simulated, 2 doctors)" with `SimulatedTag`.
  - "Journey" links from the console result card and every queue row open `/emergencies?visit=<id>`.
- Config: `config/features/emergency.yaml`.

**Live run** (fresh database, holdout models, replay of 25 Aug at 60×):
- **Board:** 34 cases by 10:30.
- **Case `OPD-LECPT6RK`** (Level 2, RF_SEIZURE, "inko jhatke aaye the"):
  - Arrived 10:23:01, triaged 10:23:06, high alert raised 10:23:06.
  - First replay: escalated 10:25:06, simulated acknowledgement 10:25:10, called 10:42:45, seen 11:02:47.
- **Minutes saved: 37.0.** FCFS start 11:00:09 (from `arrival_log.csv`, real); Nexus start 10:23:09 (simulated: start_min 143.15 after 08:00).
- **Second replay of the same day:** only the new journey is shown.
- **Live patient typed in during the replay:** comparison null ("live visit: not in the data pack").
- **Handover and slip** for the case: the seven lines, escaped on the slip.

**Tests:**
- Handover snapshots for the chest-pain, ABSTAIN and Fahrenheit cases (explanation pinned, so they don't depend on the model binaries); the staff-change line; slip escaping.
- Minutes saved by hand on a five-patient morning: 5.0 min earlier for the Level 2 patient, 5.0 min later for a Level 5 patient.
- The pack visit above, pinned at 37.0; runs only when the holdout bundle and data are installed.
- Null comparison for a live visit; timeline ordering; board contents; replay episodes; a live visit during a replay.
- Web: board, saved card, null note, replay steps and the handover block.

**Simulated:** the Nexus start and the minutes saved, labelled in the API (`*_simulated`, `simulated: [...]`) and in the UI. Acknowledgements by the simulated responder in a replay.

**Real:** the FCFS start, the arrival time and every step from a real click.

**Decisions:**
- **Journey events in queue-clock time:** each triage and staff action is stored as a `journey` record in `feature_records`, in queue-clock time. The audit log and actions table use wall-clock time, which can't be lined up with a replayed August day. The audit log stays the record of truth; visits triaged before this feature fall back to it.
- **One episode per replay:** replaying a visit starts a new episode, and only the latest is shown.
- **Live patient during a replay:** the core gives them a wall-clock arrival, so their journey uses wall time.
- **Comparison window:** a pack visit typed in live on another day gets no comparison; the FCFS time applies only to the pack's day.

**Known gaps:**
- **Sample cap:** days with more than 1,000 arrivals (24 Aug, 31 Aug and 7 Sep) are beyond `sim.yaml: timeline.max_rows` for their later visits, so those visits show no comparison. That file is Part C's.
- **Live journey vs simulation:** the live replay's called and seen times come from real clicks, not the simulation, so they are a different measure from minutes saved.
- **Language label:** the pipeline labels some Hinglish as "English" (`text.language`, Part C).
- **Hindi and Telugu** strings need proofreading.

## Phase 3: tier 1 wrap-up and PR (18 Dec, branch `feat/l1-tier1`)

- `git merge origin/main`: already up to date. PR #12 (scaffold) is not merged yet, so this branch still carries the scaffold commits. Merge #12 first; then this PR's diff is tier 1 only.
- Checks:
  - **Backend:** ruff, format and mypy clean; 876 passed. The 4 known failures in `tests/scan/test_phrases.py` fail only when real model binaries are installed; CI has none.
  - **Web:** lint, typecheck, 89 tests and the build pass.
- **Walk-through of demo spine steps 2 and 4** on the real backend: headless Chrome (Playwright) driving `vite --mode real`, 25 Aug replayed at 60× from the Queue page.
  - **Step 2 was broken; fixed.** The chest-pain case typed in on the console during the replay got its alert timed on the replayed clock. It escalated within 2 real seconds and the simulated responder acknowledged it, so the presenter never got to click.
    - Rule now: an alert whose visit did not arrive on the queue clock's day (a live patient typed in during a replay) counts down in wall-clock seconds and is never auto-acknowledged. This is the rule F3's journey already uses.
    - Changed in `features/l1/alerts.py` (`time_for`) and `api/alerts.py`, with a test.
    - After the fix: "Escalates in 2:00", still 1:57 four seconds later, acknowledged by the nurse click after 4.2 s (`simulated: false`), audited.
  - **Step 2, the rest:** Level 2, Emergency/Casualty, RF_CHEST_PAIN_CARDIAC; the handover copied seven lines; the Journey link opened the live visit's timeline with "no comparison" and its reason.
  - **Step 4:** the board listed 34–50 cases. `OPD-LECPT6RK`: "Seen 37 min earlier than first-come-first-served" (FCFS 11:00:09 from the pack, Nexus 10:23:09 simulated). Journey through to seen; Replay animated 1 → 6 steps; the "not yet seen" filter and the queue-row Journey links work. No browser console errors.
  - **Display fix:** the timeline's "+N s" gaps were computed from minutes rounded to 0.1, so 4 s showed as "+6 s". They now come from the timestamps.
- **Still not working in the demo spine:**
  - The token display call in step 2 needs F6, which is L2's.
  - The doctor view's "call next" in step 3 is L2's (F17). Here, call and seen were sent through the API.
  - The live chest-pain case can't show minutes saved: its pack day is 12 Aug, and it was typed in live. The demo script uses a replayed emergency (`OPD-LECPT6RK`) for the card.
- `docs/demo-script.md`: added the L1 tier 1 section (steps, lines, real vs simulated, troubleshooting).
- `docs/screenshots/`: `alert-overlay.jpg`, `handover.jpg`, `emergency-timeline.jpg`.

## Phase 4: F10 input quality, unusual-input warning, contradictions (18 Dec, branch `feat/l1-tier23`)

**Branch:** branched from `feat/l1-tier1`, because the tier 1 PR (#17) and the scaffold (#12) aren't merged yet. Run `git merge origin/main` once they land.

**Built:**
- **`config/features/quality.yaml`:**
  - Weights: 10 per vital not usable (of 4); 10 per implausible reading; 35 junk or empty complaint; 10 complaint under 3 words; 10 unknown language; 20 unusual input; 10 per contradiction.
  - Bands: good ≥ 80, check 50–79, poor < 50.
  - Fever and child word lists. Ambiguous words are left out: "papa" (father), "babu" (also "sir"), "jor".
  - The seven declarative contradiction rules from the spec, each with the form fields to ring.
- **`tools/quality_reference.py`:** runs the pipeline over the holdout (23–29 Aug, 5,533 rows). It takes the top-1 similar fitting case per row (Part B's `similar_cases`, without SHAP, about 30 s) and writes `reports/quality_reference.json`: percentiles plus the 20 lowest visit IDs, with no complaint text. With `--write` it sets the threshold in `quality.yaml`.
  - **Threshold `ood_similarity_threshold`:** 0.442 (the 1st percentile; median 0.759).
  - **Rows below it:** 56 of 5,533 (1.0%).
- **`nexus/features/l1/quality.py` `assess_quality(record, result, cfg)`:** score, band, items (code, severity, message, penalty, fields), contradictions, and the unusual-input check (`similarity`, `threshold`, `unusual`).
  - A poor band with Level 3–5 puts "Check the form before accepting…" first.
  - It never changes a level.
  - With stub models or no explanation there is nothing to compare with, so unusual is false and a note says why.
- **API:** `GET /api/quality/{visit_id}`, from the stored record and result.
- **Web (`slots/result/l1-quality.tsx`):** a chip with score and band; click to expand; contradictions in amber. "Show on form" fires an event that `slots/intake/l1-quality-ring.tsx` turns into `load(values, { check })`, so the fields are ringed amber like a paper-form scan.

**Live check** (real backend, headless Chrome on the console):
- **A form with BP 80/120, "bukhar hai 3 din se" and 36.4 °C:** "Form quality 80 · good · 2 to check". C.BP_ORDER and C.FEVER_NO_TEMP show in amber; "Show on form" ringed `bp_systolic`, `bp_diastolic` and `temp_c`; the level stayed 4.
- **The complaint "xqzv blorpt kkkk wwww":** "Form quality 70 · check" with "Unusual input".
- **Fixed:** the swapped-BP note was printed twice (once per BP reading).

**Holdout rows below the threshold:**

| Visit | Top-1 similarity | True label | Our pipeline | Unusual |
|---|---|---|---|---|
| `OPD-I3WK8A76` | 0.168 | Level 5, O&G | Level 4, O&G | yes |
| `OPD-5MWREJFG` | 0.277 | Level 2, RF_SUICIDAL | Level 2, RF_SUICIDAL | yes |
| `OPD-JPNZZ2YX` | 0.302 | Level 2, RF_TRAUMA_MAJOR | Level 2, RF_TRAUMA_MAJOR | yes |

Many of the 56 rows are rarely-worded emergencies (anaphylaxis, poisoning). The warning means "read it yourself", not "low risk".

**Tests:**
- Each of the seven rules fires and stays quiet.
- Every configured rule is covered; messages fill in.
- An unknown condition is a configuration error.
- Bands: good 100, check 70, poor 15 (ABSTAIN, so no "check before accepting" line). A poor Level 4 puts that line first.
- Fahrenheit is noted without a penalty; swapped BP is noted once and still counts as a contradiction.
- Gibberish is unusual: in a unit test, and with the real models (skipped without them); a normal complaint is not.
- The API leaves the queue level alone.
- Web: chip, expand, amber contradictions, "Show on form" rings the fields; no ring while the form is invalid.

**Known gaps:**
- Item messages come from the server in English; the codes are stable, so they can be translated by code later. The chip's own strings are in en/hi/te and need proofreading.
- The 0.442 threshold is tied to the holdout model bundle's fitted vocabulary. Rerun `tools/quality_reference.py --write` after a retrain.

## Phase 5: F13 adaptive follow-up questions, then re-triage (18 Dec, branch `feat/l1-tier23`)

**What was built:**
- **The question bank (`config/features/followup.yaml`):** 8 questions in en/hi/te: chest, fever duration, fever signs, child under 5 with diarrhoea, headache, pregnancy, injury, bite. At most 3 per visit, in bank order.
- **When a question is asked:** `when` blocks use the spec's keys (`complaint_category`, `candidate_flag`, `fever_days_missing_with_fever`, `age_below`, `level_in`), plus `words_any`, `not_flag`, `fever`, `sex`, `pregnant` and `any`. A question is skipped once its flag is already raised, and Level 1, Level 2 and ABSTAIN visits get no questions.
- **What an answer does:** each option appends a phrase the lexicon reads, changes a field (the pregnancy options set `pregnant: Y`), or does nothing ("None of these", "Not sure", "No injury").
- **The module (`nexus/features/l1/followup.py`):**
  - `pick_questions(result, record, cfg)` chooses the questions.
  - `apply_answers(record, answers, cfg)` appends the phrases in bank order and skips any already in the complaint. Unknown ids, or two answers to a single-choice question, raise ValueError.
  - `preview(before, after, record, current_level)` builds the comparison.
  - `bank(cfg)` validates the YAML: `when` keys, form fields, all three languages.
- **The API (`nexus/api/followup.py`):**
  - `POST /api/followup/questions {visit_id}`.
  - `POST /api/followup/preview {visit_id, answers}` goes through `/api/whatif`, so nothing is queued. It returns `{before, after, changed, summary, new_flags, kept_level, record}`; a bad answer is a 422.
  - Using the update is `POST /api/triage` with `source=followup`. An `on_triaged` handler then writes a `followup_apply` audit entry with the before and after levels, next to the scaffold's triage entry.
- **Web:**
  - `slots/result/l1-followup.tsx` shows "Ask N quick questions". The dialog is in the screen language, with tap targets at least 48 px tall, checklists or single choice, and "None of these" clears the other ticks.
  - The preview reads "Level 3 → Level 2: RF_DENGUE_WARNING", shows the updated complaint and says when the queue keeps a more urgent current level. "Use updated triage" and "Keep" follow.
  - `pages/Console.tsx` listens for `nexus:result-replaced`, so the card shows the re-triaged result. The card keeps the more urgent level, as the queue does.

**Phrase check:** a throwaway script, since deleted, ran every append phrase in the context its question targets (2–3 base complaints each, 57 rows), with the holdout models loaded. Three phrases missed at first and were changed in the YAML only; the lexicon was not touched:
- "vomiting again and again" became "vomiting everything" (the lexicon's persistent-vomiting concept).
- "road traffic accident" did not fire: the lexicon only counts high-energy accidents or ones with a head injury. It is now two options, "hit by car" and "road accident with head injury".
- "scorpion sting" alone is correctly not a flag in an adult. It is now two options: "scorpion sting with sweating" fires RF_SCORPION_STING; "scorpion sting" alone does not, except in a child, where it does.

All 57 rows now fire what they should; the table is in the commit report.

**Live check** (real backend with the holdout models, headless Chrome):
- **The form:** male, 32, 39.3 °C, "bukhar hai 4 din se, body pain". It triaged to Level 3 and showed "Ask 1 quick question" (fever signs).
- **The preview:** ticking "Bleeding from gums or nose" gave "Level 3 → Level 2: RF_DENGUE_WARNING". The queue still showed Level 3 during the preview.
- **"Use updated triage":** the card and the queue went to Level 2 with the flag. The audit log had `triage 3→2` and `followup_apply 3→2`, and the button went away because the flag is now raised.
- **The Telugu screen:** "bukhar hai, kuch ne kaat liya pair pe" gave "3 చిన్న ప్రశ్నలు అడగండి", and the dialog was in Telugu. No console errors.

**Tests:**
- Backend (19): the bank is complete in three languages, and bad YAML is rejected. Each starter question is picked for its case. Nothing is asked once the flag is raised, for an adult with diarrhoea, or for a man. The fever-duration question appears only when the duration is missing. At most 3 questions, in bank order.
- `apply_answers`: phrase order, fields set, the input record left unchanged, "None of these", no repeated phrases, an empty complaint, and bad answers.
- Answers raise their target flag. The preview handles "No change" and the kept level.
- The endpoints, end to end: a 404, a 422, the preview queues nothing, and "Use" lands at Level 2 with one `followup_apply` entry.
- These pass with and without the model binaries.
- Vitest (5): nothing shown with no questions; the screen language and tap targets; preview, then "Use" posts `/triage` with `source: followup` and replaces the card; "Keep" posts nothing and shows the kept-level note; and the toggle rules.

**Known gaps:**
- **Mock mode:** the mock bank (3 questions) simulates the flag in its preview. The mock engine reads vitals only, so after "Use" the card shows the mock engine's level. The real server raises the same flag in `/triage` as in its preview.
- **Translation:** the summary's flag codes and the "Complaint now reads" text are not translated. The Hindi and Telugu wording needs a native speaker's proofreading.

## Phase 6: F22 duplicate-registration detection, tier 2–3 PR (18 Dec, branch `feat/l1-tier23`)

**Built:**
- **Config:** `config/features/duplicates.yaml` has the spec values (120 min, ±1 y, ratio 0.75, same sex). I added two settings: `min_complaint_chars: 6`, because a bare "fever" matches too many people, and `sources: [console, recheck, followup]`.
- **Checking (`features/l1/duplicates.py`):** an `on_triaged` handler compares each new form with the same day's visits still in the queue. It normalises the complaints (letters, digits and Devanagari/Telugu vowel signs kept) and scores them with difflib. A match is stored once per pair in `feature_records` (`kind=duplicate`) and published as `duplicates.suspected`.
- **API (`api/duplicates.py`):**
  - `GET /api/duplicates?status=open` lists the suspicions.
  - `POST /api/duplicates/{id} {decision, role}`. "Same patient" keeps the more urgent visit (the earlier one on a tie) and marks the other seen with "duplicate of …"; "different" only closes the suspicion. Both are audited as `duplicates_decide`. A second decision gets a 409 and an unknown id a 404.
- **Web:**
  - The queue-row badge "Possible duplicate of OPD-…" shows on both rows of the pair, with **Same patient** and **Different**. Hovering shows the reasons and says it is a heuristic.
  - One overlay listener refreshes the list on `duplicates.*` feed events.
  - The DemoMenu item **Inject duplicate** (simulated pill) re-registers the last case with small spelling changes as a new visit.

**Why replays are left out:** every replayed visit is a different synthetic patient, so any match there is false. On 10 Aug (a training day), 7 pairs among 1,165 visits pass the checks; examples are "came for pregnancy check up and iron tablets" twice, and two different girls with "bachchi ko … din se khansi hai".

**Tests:**
- Backend (12): normalisation (including Hindi) and similarity; each check can rule a pair out; the window and day limits; the feed event; a pair is stored only once; batch is not checked; "same patient" with the more urgent later visit and on a tie; "different"; 409 and 404. They pass with and without the models.
- Vitest (5): the badge on both rows; the decision is sent with the current role; no badge without a suspicion; the respelling; the DemoMenu item is disabled until a case was triaged.

**Not done:** a browser walk-through of F22. It is covered by the API and component tests; the demo-script steps are untested live.

## Phase 7: F25 reference panel, F26 structured complaint (18 Dec, branch `feat/l1-tier4`)

`feat/l1-tier4` is branched from `feat/l1-tier23`, because #19 isn't merged yet. It needs `git merge origin/main` once #12, #17 and #19 land.

**F25 reference panel:**
- **API (`api/reference.py`):** `GET /api/reference/{primer,red-flags,departments,glossary}`, read-only and offline. The primer comes from `nexus.llm.qa`'s section parser, with "Step A–D" as anchors `3A`–`3D`; the others come from the pack's CSVs. Without the data pack the endpoints return 503.
- **Glossary:** 9 terms in `config/features/reference.yaml`. Hindi and Telugu are marked as needing proofreading, on the page as well.
- **Page (`pages/Reference.tsx`):** search, primer rendered from markdown, flag rows with `id=RF_…`, departments and the glossary. It scrolls to the `#hash` in the link.
- **Console links:** every rule hit's "Primer 3B" label links to `/reference#3B`, and every flag pill on the result card links to its definition.
  - `components/RuleBanner.tsx` and `components/FlagPill.tsx` belong to Part D, so I didn't edit them. The console now uses an L1 copy, `pages/console/RuleBanner.tsx`, and `ResultCard` wraps the pills in links.
  - The landing and rules pages keep the unlinked versions.
  - The printed slip isn't linked: `api/slip.py` is a frozen scaffold file, and links don't work on paper.

**F26 structured complaint:**
- **Module (`features/l1/structure.py`):** splits the complaint on commas, full stops, "+", "&", "and", "aur" and "mariyu", using whole words only. Each part becomes a chip with its span, the flag whose phrase it contains, and whether the text reader marked it negated. It also extracts the duration ("3 din", "2 rojulu", "since morning"), the severity words (from the YAML), the top-3 `dept_probs`, and the candidate flags not raised.
- **API:** `GET /api/quality/{id}/structure`.
- **Web (`slots/result/l1-structure.tsx`):** red chips for parts that raised a flag, negated parts struck through, "Other possible departments" (excluding the chosen one) with percentages, and "Possible, not confirmed" flags greyed out with "ask the patient", each linking to its definition.

**Tests:**
- Backend (15): 8 splitting cases (commas, and, aur, mariyu, +, full stop; "sand" is not split); symptoms, duration, severity and negation; a flag placed on the part that raised it; departments and possible flags; the structure endpoint and its 404; the glossary; the reference endpoints on the pack (skipped without it); 503 without the pack.
- Vitest (4): anchors, hash scroll and search; the Hindi glossary with the proofreading note; the primer-ref link; the structure slot.

**Known gaps:**
- Candidate flags can look odd: for an adult with fever, RF_HIGH_FEVER_INFANT shows as "possible". It is the reader's own weak hit, shown as the spec asks.
- No browser walk-through this phase.

## Phase 8: F27 risk badges and paediatric mode, F28 visit history and deterioration (18 Dec, branch `feat/l1-tier4`)

**F27, UI only (no pipeline change):**
- **Bands (`features/l1/risk.py`):** red (steps A/B) and amber (step C) zones per vital at one age, plus the "normal for age" gap, derived from the `config/rules.yaml` thresholds with the same age windows as `nexus/rules.py`, inside the plausible ranges from `config/vitals.yaml`. Served at `GET /api/reference/vital-bands?age_years=&age_months=&pregnant=`.
  - `vitals.yaml` has no age ranges of its own, so the bands come from the rules.
  - Checked: infant temperature 36–38, 3-year-old pulse 60–140, 7-year-old systolic ≥ 84 (PALS), pregnancy BP up to 140/90.
- **Risk badges** at `GET /api/quality/{id}/risk`: infant < 3 months, child < 5, elderly ≥ 65 (thresholds in `reference.yaml`), pregnant, postpartum, insulin/sulfonylurea, chemotherapy, ambulance-referred. Shown by the result slot `l1-badges.tsx`.
- **Paediatric mode** in `IntakeForm`, for age < 12:
  - "for age 60–140" beside each vital that has a rule;
  - under 5, the BP pair sits behind "BP measured?";
  - the complaint label becomes "Parent's words".
- **Pregnancy prompts** (`PregnancyPrompts.tsx`) with pregnant = Y: headache, blurred vision, bleeding and "baby moving less" append phrases; the BP prompt rings and focuses the BP fields.
  - Phrase check (throwaway script, since deleted), three base complaints each: bleeding raises RF_PREGNANCY_BLEEDING and "baby movements reduced" raises RF_REDUCED_FETAL_MOVEMENT. Headache or blurred vision alone raises nothing; together they raise RF_ECLAMPSIA_SIGNS, which is the lexicon's own rule.
- **Zone bars** (`ZoneBar.tsx`) under every vital chip, in the form and on the result card, with a tick at the reading and the rule ID in the tooltip.

**F28:**
- **History:** `features/l1/deterioration.py` reads `triage_history` (time, source, level, flags, cleaned vitals) and compares the latest triage with the first. It flags a SpO2 drop ≥ 3, pulse rise ≥ 20, systolic drop ≥ 20, new fever ≥ 38 °C and new red flags; the thresholds are in `emergency.yaml`.
- **API:** `GET /api/visits/{id}/history` in `api/emergency.py`.
- **Result slot `l1-deterioration.tsx`:** "Worse since 10:12: SpO2 96 → 91", a sparkline per vital, and **Escalate**, which uses the existing queue action, so it is audited with the reason.

**Live re-check** (real backend and models, headless Chrome):
- A man of 45 with "khansi aur bukhar 3 din se", SpO2 96 and pulse 88 came out Level 3.
- `/console?load=…&recheck=1` cleared and ringed the vitals. SpO2 91 and pulse 112 gave "Worse since 22:27: SpO2 96 → 91, pulse 88 → 112", and the queue showed Level 2. **Escalate** took it to Level 1.
- A better re-check (SpO2 98, pulse 84) left the queue at Level 1. The audit shows `triage ->3 | triage 3->2 | escalate 2->1 | triage 1->1`: the level never went down.
- Paediatric mode for a 3-year-old showed the ranges, the BP button and "Parent's words". No console errors.

**Tests:**
- Backend (10): bands at each age; six badge cases; deterioration thresholds, including just-under values and a missing reading; the re-check flow through the API (findings, level never down, the escalate audit reason); the risk and band endpoints. They pass with and without models.
- Vitest (7): the under-5 form (ranges, BP gate and focus, "Parent's words", red zone); the adult form; the pregnancy prompts; the green zone; badges; deterioration with escalate; hidden with one triage.
- The existing IntakeForm and scan tests now render inside a QueryClientProvider, and the bands request is mocked so they still assert that nothing is sent.

**Known gaps:** the mock API keeps no triage history, so the deterioration block only appears with the real backend. The bands draw the rules, so a vital with no rule at an age (diastolic, unless pregnant) has no bar.

## Phase 9: F29 offline fallback, outbox and autosave; F40 ambulance pre-alert (18 Dec, branch `feat/l1-tier4`)

**F29:**
- **Cache:** `web/src/lib/offline/` keeps three responses in IndexedDB while the server answers: `GET /api/rules`, `GET /api/config`, and a new read-only `GET /api/reference/offline-rules`. The overlay refreshes them every 10 minutes.
  - The new endpoint is needed because `/api/rules` gives the rules in words, with no numbers. It serves the vital and age rules in machine form (steps A–D, without `red_flag`, `text_sign` or `requires_flag` rules), the `vitals.yaml` cleaning settings and `policy.escalate_on_doubt`.
- **TypeScript port** (`lib/offline/rules.ts`): it mirrors `nexus/vitals.py` (BP zero and swap, °F and decimal slips, plausibility, doubt) and the vital part of `nexus/rules.py`, down to the reason strings. It never runs the models or reads the complaint.
- **Agreement:** `python -m nexus.features.l1.offline` writes `lib/offline/agreement.json` with 101 cases:
  - values just under, at and just over every vital rule;
  - temperature slips, BP oddities and doubt cases;
  - all 5 `mocks/fixtures/rules_test.json` cases.

  The backend test posts every case to `POST /api/rules/test` and requires the same readings, level and hits. The vitest runs the port on the same cases, plus the 5 fixture responses directly. All agree. If someone edits `rules.yaml`, the backend test fails and names the command to rerun.
- **Console fallback:** when `/api/triage` fails and a `/api/health` probe also fails, the card reads "Server offline: rule check only. Level at least N. Full triage when back online." It lists the rules that fired and saves the form to the outbox with its entry time as `arrival_ts`.
- **Outbox:** the overlay chip (bottom left) shows how many forms wait. When health is back it sends them in entry order and toasts each result.
  - A 4xx refusal is reported and dropped; any other failure stops the run and keeps the rest.
  - The chip is a separate overlay because `OfflineBanner.tsx` is not L1's file.
- **Autosave:** every form change goes to localStorage, and on the next load the console asks "Restore unsaved form?". Not asked for `?load=` or `?prealert=`; cleared after a triage, after an offline save, or on Clear.

**F40:**
- **API** (`api/prealert.py`): `POST /api/prealerts` creates a `feature_records(kind=prealert)` row, publishes `prealert.created` and is audited as `prealert_create`. `GET /api/prealerts` lists the soonest ETA first (`status=en_route|all`); `GET /api/prealerts/{id}` returns one.
- **Arrival:** `POST /api/prealerts/{id}/arrived` is idempotent and audited once as `prealert_arrived`.
- **`pages/Prealert.tsx`:** the form (ETA, age, sex, what happened, vitals if known, a "Demo pre-alert" box ticked by default) and the on-the-way list with countdowns.
- **Overlay banner:** "Ambulance in 8 min: 45 M, road accident" counts down on the server's clock and carries the Simulated pill.
- **Start triage:** marks the pre-alert arrived, then opens `/console?prealert=<id>` with the form filled, arrival mode `ambulance-referred`, as a new visit.

**Live test** (real backend and models, headless Chrome, ports 8765/5174):
1. The console cached all three responses.
2. I killed my API process and triaged a man of 40, walk-in, SpO2 88, pulse 124. The card read "Level at least 2" with B.SPO2_LT_92 and C.HR_ADULT_111_130, and the chip showed 1 form waiting.
3. Autosave worked while offline: reload → "Restore unsaved form?" → Restore brought back the values.
4. I restarted the API. The outbox emptied 16 s later with the toast "Sent offline form OPD-G1WIE1UB: Level 2 (offline floor 2)". The queue row kept the offline entry time.
5. Pre-alert: the page and the banner showed "Ambulance in 8 min: 45 M, road accident, head injury" with the Simulated pill. **Start triage** filled the console (45, SpO2 93, pulse 118, ambulance-referred), which triaged to Level 2 (RF_TRAUMA_MAJOR). The audit has `prealert_create` and `prealert_arrived`, each marked [simulated].

No page errors.

**Tests:**
- Backend (5): the rule set is vital-only; the agreement file matches `POST /api/rules/test`; every fixture case is included; pre-alert create, list, arrive and audit; validation and 404.
- Web: 107 agreement checks, plus 6 tests for outbox order, refusal and stop, autosave restore and discard, the console with no server, pre-alert form mapping, and the banner countdown with Start triage.
- Totals: web 232 pass. Backend 929 pass, with `tests/scan/test_phrases.py` deselected (its 4 known failures happen only with the real models). The CI-like features run is 114 passed, 3 skipped.

**Merge:** `git fetch && git merge origin/main` changed nothing, because main is still f4c5a79. #12, #17 and #19 are not merged yet.

## Phase 10: F44 FHIR export, F46 allergy and medicine checks, F48 prescription photo (18 Dec, branch `feat/l1-tier5`)

PR #23 (tier 4) is not merged yet, so `feat/l1-tier5` branches from `feat/l1-tier4`, as the prompt file says.

**F44:**
- **Endpoint:** `GET /api/visits/{id}/fhir` in `api/interop.py`. `features/l1/fhir.py` builds a FHIR R4 Bundle (type `collection`) by hand:
  - an anonymous Patient (gender, and age as a UCUM `valueAge` extension; no name or identifier);
  - an Encounter (class AMB, arrival time with +05:30, arrival mode, complaint);
  - one vital-signs Observation per usable cleaned reading, with the LOINC codes and UCUM units from the spec (in `config/features/interop.yaml`);
  - an Observation for the level (the queue's current level);
  - a Flag per red flag.
- **References:** every reference is a `urn:uuid` that is another entry's `fullUrl`; ids are deterministic (uuid5 of the visit).
- **Response:** served as `application/fhir+json` with an attachment filename, and audited as `fhir_export`.
- **Result slot:** "Download FHIR JSON" plus "Export file only (FHIR R4): nothing is sent to any other system."

**F46:**
- **Allergies field** in the console form, outside the request schema. After a successful triage the console sends it to `PUT /api/visits/{id}/allergies`, which stores it as `feature_records(kind=intake_extra)` and audits it as `meds_allergies_save`.
- **Medicine check:** `GET /api/quality/{id}/meds` splits current_medications into items and finds each one's classes in `config/features/meds.yaml` (14 classes; whole-word matches). The fictional brands come from Part C's `config/text/medicines.yaml`: Glucochand, Glucochand-G1, Insuchand, Telmichand, Amlochand, Cardichand.
- **Highlights:** an allergy that matches a current medicine's class, and two items of the same class, both ending "Check with the doctor".
- **Result slot:** shows the allergies (editable) and the highlights.

**F48:**
- **Reader:** `features/l1/prescription.py` reuses `nexus.llm.vision`'s call, key handling, guard, cache and image shrinking with a prescription prompt. `vision.py` itself is unchanged.
- **Endpoint:** `POST /api/quality/prescription` returns a draft, or 503 when the LLM layer is off or doesn't answer in time.
- **Console:** a "Read prescription" link beside Current medicines, hidden unless `/api/intake-form/status` reports `any_form`. It appends the draft and rings the field amber.

**Live check** (real backend, headless Chrome):
1. A man of 52 with amoxicillin, ibuprofen and diclofenac and a penicillin allergy. The card showed the penicillin-class allergy match and the NSAID duplicate, both with "Check with the doctor".
2. **Download FHIR JSON** gave Patient, Encounter and 3 Observations (no BP entered), and all 7 references resolve. The live run found a bug: the API client returns `application/fhir+json` as text, so the first download was a quoted string. Fixed; the test now serves text.
3. The audit has `meds_allergies_save` and `fhir_export`. The Read prescription button was hidden with the LLM layer off. No page errors.

**Tests:**
- Backend (14):
  - the bundle's shape, codes and units (101.3 °F → 38.5 Cel), every reference resolving inside the bundle, and the audit;
  - missing vitals skipped, infant age in months, 404;
  - 8 medicine cases, including a whole-word check;
  - allergies stored apart and absent from the stored intake record; audit; 404s;
  - the prescription endpoint: off → 503, a Gemini MockTransport draft, a guard failure → 503.
- Web (5): the allergy field is not in the triage request; Read prescription hidden when off, and filling a ringed draft when on; result-card highlights and allergy edit; the FHIR download.
- Totals: web 239 pass; lint, typecheck and build clean. Backend 943 pass with `tests/scan/test_phrases.py` deselected (its 4 failures need real models). The CI-like features run is 128 passed, 3 skipped.

**Known gaps:**
- An allergy typed while the server is offline is not in the outbox (only the triage request is); enter it on the result card later.
- Prescription reading was tested against a mocked Gemini only (no key here).
