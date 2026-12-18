# Laptop 1 prompts: scaffold, emergency coordination, clinical input safety

How to use:
- Open Claude Code in `NexusTriage/FULL_CODE` on the laptop with the clone and the data pack. Run `/clear` before each phase and paste the whole block.
- Before Phase 0a, copy `00-OVERALL-SPEC.md`, `01-LAPTOP-1-SPEC.md`, `02-LAPTOP-2-SPEC.md` and `03-LAPTOP-3-SPEC.md` into `FULL_CODE/docs/specs/features/`.
- Phase 0a and 0b come first: L2 and L3 wait for 0a (5 minutes) and work around 0b. Tell them in chat when the scaffold PR is merged.
- One branch per tier, one PR per tier. You merge PRs on GitHub; Claude Code never merges.
- If the previous tier's PR isn't merged yet when you start the next tier, branch from the previous tier branch instead of `main` and run `git merge origin/main` once it lands.
- Never touch the model bundle, `models/`, `data/`, `submission/H1_predictions.csv`, `nexus/ml/**`, `nexus/text/**`, `rules.py`, `decide.py`, `vitals.py`, `config/rules.yaml`, `config/costs.yaml`, `config/lexicon/**`.

Checks used below:
- backend (from `FULL_CODE/backend`): `ruff check . && ruff format --check . && mypy && pytest`
- web (from `FULL_CODE/web`): `npm run lint && npm run typecheck && npm test && npm run build`

---

## Phase 0a: put the specs on main (5 min)

```
We are adding many features to Nexus Triage (Zenith '26, HC-01 OPD triage) with three laptops in parallel. I copied four spec files into docs/specs/features/. Read FULL_CODE/CLAUDE.md and docs/specs/features/00-OVERALL-SPEC.md.

1. git checkout main && git pull.
2. Create docs/progress/feature-l1.md, feature-l2.md and feature-l3.md, each with a one-line heading.
3. Commit only docs/specs/features/* and those three files ("docs: feature build specs") directly on main and push.
Report the commit hash.
```

---

## Phase 0b: the scaffold (45–60 min)

```
Branch: git checkout main && git pull && git checkout -b feat/scaffold.

Read FULL_CODE/CLAUDE.md, docs/specs/features/00-OVERALL-SPEC.md fully (Section 4 is your task; Section 5 is the ownership you are setting up), then: backend/nexus/config.py, db/models.py, db/__init__.py, db/queue.py, api/__init__.py, api/deps.py, api/schemas.py, api/triage.py, api/replay.py, api/queue.py, api/slip.py, config/policy.yaml; web/src/router.tsx, layouts/nav.ts, layouts/AppLayout.tsx, api/ws.ts, api/hooks.ts, api/types.ts, api/client.ts, i18n/index.ts, mocks/handlers.ts, mocks/browser.ts, pages/Console.tsx, pages/console/IntakeForm.tsx, pages/console/ResultCard.tsx, pages/queue/QueueLanes.tsx.

Build exactly the scaffold in Section 4 of the overall spec. Key points:

Backend
1. config.py: add "features" to _DICT_DIRS and `features: dict[str, Any]` to Settings. Create backend/config/features/<name>.yaml for every config file listed in Section 5 (L1, L2 and L3 columns), each with "# Owner: Lx" and "enabled: true".
2. db/models.py: add tables intake_records, triage_history, alerts, tokens, feature_records exactly as in 4.1. New tables only; do not alter existing ones. db/records.py with add_record, get_record, list_records(kind, visit_id=None, status=None, since=None), update_record (payload stored as JSON text, returned as dict).
3. db/queue.py: ActionName += "call", "seen"; _STATUS maps them to "called", "seen"; they never change the level; list_queue leaves out "seen". api/schemas.py ActionRequest mirrors it. In record_triage, when the visit is already queued, keep the more urgent of the new pipeline level and the current level and say which in the audit reason.
4. api/events.py: on_triaged, on_action, on_startup, on_shutdown, add_middleware, emit_triaged(app, record, result, row, source), emit_action(app, row, action, actor). emit_triaged saves intake_records (upsert) and appends triage_history first, then runs handlers; handler exceptions are logged and swallowed. Wire the emitters into api/triage.py (source "console", or the request's optional source field), api/replay.py ("replay") and api/queue.py (actions; for action "seen" also publish {"type":"remove"}). The lifespan runs startup/shutdown hooks; create_app applies registered middlewares.
5. GET /api/queue/{visit_id}/record → stored IntakeRecord or 404.
6. Empty package files nexus/features/__init__.py and nexus/features/{l1,l2,l3}/__init__.py.
6b. api/slip_extras.py: register(order, fn) and a render helper; slip.py renders the sections after "Decision".
7. Stub routers for every name in 4.1 (L1, L2, L3 lists), each `router = APIRouter(tags=[...])` with a docstring naming the owner laptop; register all in ROUTERS and TAGS.
8. policy.yaml roles: [nurse, doctor, admin]. Admin is not a valid role for queue actions (keep the action Role literal nurse|doctor).
9. Tests in tests/features/test_scaffold.py: tables exist on an existing DB file; intake_records and triage_history written on triage; re-triage keeps the more urgent level; call/seen; seen leaves the queue; a failing event handler doesn't break triage; slip renders a registered section; GET record.

Web
10. api/feed.ts useFeed(handler, types?) with reconnect like ws.ts; ws.ts ignores event types other than upsert/remove.
11. Slot hosts with import.meta.glob eager, sorted by exported `order`: components/slots/{result,queue-row,intake,overlay}/ with a host component each; mount ResultSlots in ResultCard, QueueRowSlots at the end of each QueueLanes row, IntakeSlots in the IntakeForm toolbar (props getValues() and load(values, opts) – reuse the load the scan feature added), OverlaySlots once in AppLayout. Put one example file in each folder only if needed for tests, then delete it.
12. components/SimulatedTag.tsx.
13. i18n: i18n/features/*.json ({en,hi,te}) merged by index.ts; MessageKey also accepts `f.${string}`; add an i18n test.
14. MSW: mocks/features/*.ts exporting handlers, spread by mocks/handlers.ts.
15. api/types.ts QueueAction += 'call' | 'seen'; QueueLanes STATUS adds called.
16. router.tsx: every route in 4.2 with a stub page (in-app ones inside AppLayout; /display, /kiosk, /login, /status/:token outside it). nav.ts: entries with a group field (Clinical, Flow, Operations, Governance) and grouped rendering in the sidebar if simple; keep mobile nav to the existing four.
17. Console.tsx: ?load=<visit_id>&recheck=1 loads GET /api/queue/{id}/record into the form keeping visit_id and arrival_ts; recheck clears and rings the vitals.
18. Tests: slot host renders files from a glob (mock), feed ignores in queue cache, console load param.

Run backend and web checks. Start the API once against the existing backend/nexus.db to confirm the new tables are added without errors. Commit ("L1: scaffold for feature packs"), push, open a PR feat/scaffold → main listing every frozen file. Don't merge. Append a Phase 0 entry to docs/progress/feature-l1.md. Report the PR link and anything you could not wire.
```

After you merge the scaffold PR: tell L2 and L3 to run `git fetch && git merge origin/main`.

---

## Phase 1: F1 emergency alert, acknowledgement, escalation (T1)

```
Branch: git checkout main && git pull && git checkout -b feat/l1-tier1.
Read FULL_CODE/CLAUDE.md, docs/specs/features/00-OVERALL-SPEC.md Sections 4–7, docs/specs/features/01-LAPTOP-1-SPEC.md section F1, then backend/nexus/api/events.py, api/deps.py (QueueClock), db/models.py (alerts), audit.py, api/replay.py; web api/feed.ts, components/slots/overlay/, components/SimulatedTag.tsx, design/levels.ts.

Implement F1 exactly as specified:
- config/features/alerts.yaml (values from the spec).
- nexus/features/l1/alerts.py (raise, ack, escalate_due, stats) using the queue clock.
- api/alerts.py: GET /api/alerts, POST /api/alerts/{id}/ack, GET /api/alerts/stats, with summaries and response models.
- event handlers: on_triaged raises; on_action escalate/override to 1/2 raises, seen closes; on_startup starts the escalation loop (and the simulated auto-ack during replays, simulated=True); cancel it on shutdown.
- every ack/escalation audited; feed events alerts.raised / alerts.acked / alerts.escalated.
- web: components/slots/overlay/l1-alerts.tsx (stacked cards, countdown, Acknowledge with current role, escalated red bar, Web Audio beep for critical with mute, reduced-motion aware), components/slots/result/l1-alert.tsx, api/features/l1-alerts.ts, i18n/features/l1-alerts.json (en/hi/te), mocks/features/l1-alerts.ts.
- tests from the spec (backend with a fake clock; vitest for the overlay).

Then run it for real: python -m nexus serve and npm run dev:real; replay 2026-08-25 at 60x from the Queue page and confirm alerts appear, escalate and get auto-acknowledged (simulated); triage the chest-pain demo case from the console and acknowledge it by hand. Report the stats endpoint output.
Checks green, commit ("L1: F1 emergency alerts with acknowledgement and escalation"), push. Append to docs/progress/feature-l1.md.
```

## Phase 2: F2 handover summary and F3 emergency board with timeline (T1)

```
Branch feat/l1-tier1. Read 01-LAPTOP-1-SPEC.md sections F2 and F3, 00-OVERALL-SPEC.md Section 7, backend/nexus/api/slip.py, api/slip_extras.py, api/sim.py, sim/__init__.py, db/models.py, contracts.py (TriageResult, Explanation), and data/PACK_README.md (arrival_log columns).

F2: nexus/features/l1/handover.py (pure template, the seven lines in the spec), GET /api/queue/{visit_id}/handover, a slip section (order 50), web components/slots/result/l1-handover.tsx with Copy. Snapshot tests for the chest-pain and ABSTAIN demo cases and the Fahrenheit case; HTML escaping on the slip.

F3: nexus/features/l1/emergency.py (emergency_cases, case_timeline, fcfs_comparison), api/emergency.py (GET /api/emergency/cases?date=, GET /api/emergency/{visit_id}/timeline), config/features/emergency.yaml. FCFS start is real (arrival_log.fcfs_consult_start_ts); Nexus start is simulated from nexus.sim for that day (call api/sim's cached function, read-only) and must be labelled simulated in the API and UI. pages/Emergencies.tsx: live board + timeline with Replay animation + the "seen N min earlier than FCFS" card; a "Journey" link from the console result card (result slot) and from each queue row (queue-row slot l1-journey.tsx) opening /emergencies?visit=<id>.
Test minutes saved for one pack visit against a value you compute by hand from arrival_log.csv and the simulation; null comparison for a live visit.

Run the app, replay 2026-08-25, open the board, pick an emergency, check the timeline and minutes saved. Checks green, commit ("L1: F2 handover summary, F3 emergency board and timeline"), push. Append progress. Report the minutes-saved figure for the case you checked and its two source times.
```

## Phase 3: Tier 1 wrap-up and PR

```
Branch feat/l1-tier1. git fetch && git merge origin/main (resolve only in files you own; if a conflict is in a frozen scaffold file, stop and tell me).
1. Run both checks.
2. Walk the demo spine steps 2 and 4 from 00-OVERALL-SPEC.md Section 8 on the real backend and list anything broken.
3. Add the L1 Tier 1 steps to docs/demo-script.md.
4. Commit, push, open PR feat/l1-tier1 → main ("L1: tier 1 – alerts, handover, emergency timeline") with what is real and what is simulated, and screenshots of the alert overlay and the timeline in docs/screenshots/. Don't merge. Report the link.
```

---

## Phase 4: F10 input quality, OOD warning, contradiction checker (T2)

```
After the tier 1 PR is merged: git checkout main && git pull && git checkout -b feat/l1-tier23.
Read 01-LAPTOP-1-SPEC.md section F10, backend/nexus/contracts.py (CleanVitals, GateResult, TextAnalysis, SimilarCase), nexus/explain/similar.py, nexus/gate.py, config/paths.yaml (holdout split), config/vitals.yaml.

1. config/features/quality.yaml with the weights, bands, child-words list and the contradiction rules from the spec (valid YAML).
2. tools/quality_reference.py: run the pipeline over the holdout split, record the top-1 similar-case similarity per row, write backend/reports/quality_reference.json (percentiles) and print the 1st-percentile value; put it in quality.yaml as ood_similarity_threshold and report how many holdout rows fall below it.
3. nexus/features/l1/quality.py assess_quality(...) and GET /api/quality/{visit_id}. It never changes a level.
4. web components/slots/result/l1-quality.tsx (chip, expandable list, amber contradictions, ring the fields via load(values, {check})).
5. Tests: every contradiction rule fires and doesn't fire; gibberish is flagged OOD; score bands.
Checks, commit ("L1: F10 input quality, OOD and contradictions"), push, progress entry. Report the OOD threshold and 3 example holdout rows below it.
```

## Phase 5: F13 adaptive follow-up questions (T3)

```
Branch feat/l1-tier23. Read 01-LAPTOP-1-SPEC.md section F13, backend/nexus/api/triage.py (/whatif), nexus/text/__init__.py (public function), config/lexicon/ (read only), config/intake_form.yaml (its te/hi wording style).

1. config/features/followup.yaml with the starter question bank (en/hi/te text and options, each option with an append phrase or a field change, max 3 questions per visit).
2. Phrase check: a throwaway script runs every append phrase through the text reader in the context the question targets (e.g. "fever 4 days" + "bleeding gums" → RF_DENGUE_WARNING; chest pain + "sweating" → RF_CHEST_PAIN_CARDIAC). If a phrase doesn't fire what it should, change the phrase in followup.yaml, never the lexicon. Print the table, delete the script.
3. nexus/features/l1/followup.py (pick_questions, apply_answers), api/followup.py (POST /questions, POST /preview via the what-if path; nothing queued).
4. web components/slots/result/l1-followup.tsx: dialog in the screen language, preview "Level 3 → Level 2: RF_DENGUE_WARNING", "Use updated triage" posts /api/triage with the same visit_id and source "followup".
5. Tests for picking and applying; vitest for the dialog on mocks.
Checks, commit ("L1: F13 adaptive follow-up questions"), push, progress. Report the phrase → flag table.
```

## Phase 6: F22 duplicate registrations, then the tier 2/3 PR

```
Branch feat/l1-tier23. Read 01-LAPTOP-1-SPEC.md section F22, nexus/db/records.py, pages/console/DemoMenu.tsx.

1. config/features/duplicates.yaml, nexus/features/l1/duplicates.py (on_triaged handler, difflib similarity, feature_records kind=duplicate, feed duplicates.suspected), api/duplicates.py (GET open, POST decision audited; "same patient" keeps the more urgent visit and marks the other seen with reason).
2. web components/slots/queue-row/l1-duplicate.tsx; DemoMenu "Inject duplicate (simulated)".
3. Tests.
4. git fetch && git merge origin/main; both checks; add L1 tier 2/3 steps to docs/demo-script.md; commit ("L1: F22 duplicate detection"), push, open PR feat/l1-tier23 → main. Don't merge. Report the link.
```

---

## Phase 7: F25 reference panel and F26 structured complaint (T4)

```
After the tier 2/3 PR is merged: git checkout main && git pull && git checkout -b feat/l1-tier4.
Read 01-LAPTOP-1-SPEC.md sections F25 and F26, nexus/llm/qa.py (primer section parser), data/red_flag_codes.csv, data/departments.csv, contracts.py (TextAnalysis, ModelOutput.dept_probs, candidate_flags), components/FlagPill.tsx, pages/console/RuleBanner.tsx.

F25: api/reference.py (primer sections, red flags, departments; offline), pages/Reference.tsx (search, anchors like /reference#3B), glossary in config/features/reference.yaml (mark Telugu/Hindi as needing proofreading), and make primer refs and flag pills link there from the console.
F26: nexus/features/l1/structure.py, GET /api/quality/{visit_id}/structure, components/slots/result/l1-structure.tsx (symptom chips, duration, severity words, negations struck through, top-3 departments with probabilities, "possible, not confirmed" candidate flags).
Tests for structure splitting (commas, and, aur, mariyu) and the endpoints. Checks, commit ("L1: F25 reference panel, F26 structured complaint"), push, progress.
```

## Phase 8: F27 risk badges, paediatric mode, pregnancy prompts and F28 visit history (T4)

```
Branch feat/l1-tier4. Read 01-LAPTOP-1-SPEC.md sections F27 and F28, contracts.py (ContextFlags), config/vitals.yaml and config/rules.yaml (read only, for ranges and thresholds), pages/console/IntakeForm.tsx, components/VitalChip.tsx, db/models.py (triage_history).

F27: result-card badges slot; paediatric mode in IntakeForm (age < 12: age-specific ranges beside vitals, BP behind "BP measured?" for under-5s, "Parent's words" label); pregnancy checklist prompts that append phrases (check they fire, as in Phase 5); vital zone bars under VitalChip. UI only, no pipeline change.
F28: GET /api/visits/{visit_id}/history in api/emergency.py; nexus/features/l1/deterioration.py with thresholds in config/features/emergency.yaml; result slot with "Worse since 10:12: SpO2 96 → 91", sparklines and a one-click escalate (existing action, audited).
Test with a re-check flow: triage, then re-triage the same visit with worse vitals via /console?load=&recheck=1 and confirm the deterioration finding and that the level never goes down. Checks, commit ("L1: F27 risk badges and paediatric mode, F28 visit history and deterioration"), push, progress.
```

## Phase 9: F29 offline fallback and F40 ambulance pre-alert, then the tier 4 PR

```
Branch feat/l1-tier4. Read 01-LAPTOP-1-SPEC.md sections F29 and F40, web lib/useOnline.ts, components/OfflineBanner.tsx, lib/pwa.ts, mocks/fixtures/rules_test.json, backend api/rules.py and config.

F29: web/src/lib/offline/ (IndexedDB cache of /api/rules and /api/config; TypeScript port of the hard vital thresholds only; outbox with ordered sync on reconnect; outbox count in the offline banner via an overlay slot); console fallback message "Server offline: rule check only…"; form autosave with restore prompt. Test that the TS port agrees with POST /api/rules/test on every rules_test.json case (run the backend tests' fixture through both).
F40: api/prealert.py (POST/GET /api/prealerts, POST /api/prealerts/{id}/arrived), pages/Prealert.tsx, overlay countdown banner, "Start triage" loads the console with arrival mode ambulance-referred. Label simulated.
Then: git fetch && git merge origin/main; checks; demo-script steps; commit, push, PR feat/l1-tier4 → main. Don't merge. Report the link and the offline test result (kill the backend while the console is open and triage a case).
```

---

## Phase 10: T5 – F44 FHIR export, F46 allergy and medicine checks, F48 prescription photo

```
After the tier 4 PR is merged: git checkout main && git pull && git checkout -b feat/l1-tier5.
Read 01-LAPTOP-1-SPEC.md sections F44, F46, F48, nexus/llm/vision.py, pages/console/ScanFormButton.tsx.

F44: api/interop.py GET /api/visits/{visit_id}/fhir building an R4 Bundle by hand (codes and UCUM units from the spec); "Download FHIR JSON" in a result slot; UI text says export file only. Tests check resourceType fields and that every reference resolves inside the bundle.
F46: allergy extra field (feature_records kind=intake_extra, never sent to the models), config/features/meds.yaml class dictionary, highlights for allergy–class match and duplicate class; endpoints in api/quality.py. Wording "Check with the doctor".
F48: "Read prescription" button (hidden when the LLM layer is off) that fills current_medications as a draft via llm/vision.py.
Checks, commit, push, PR feat/l1-tier5 → main. Don't merge. Report the link.
```

## Phase 11: final demo pass (after all merges, during the freeze)

```
On main after everything is merged: git pull.
1. Run backend and web checks; fix only failures (no new features).
2. Run the full demo spine in docs/specs/features/00-OVERALL-SPEC.md Section 8 on the real backend with the network off, then with it on. List every step that fails or is slow (> 2 s).
3. Put docs/demo-script.md in final order (L1 owns the order; keep L2/L3 sections), with the exact clicks and the case IDs to use.
4. Update FULL_CODE/README.md with a "Features" section: one line per pack that landed, marking simulated parts, and a "Roadmap" section copied from overall spec Section 9.
Commit ("L1: final demo pass"), push to a branch fix/demo-pass, open a PR. Report the link and the failure list.
```
