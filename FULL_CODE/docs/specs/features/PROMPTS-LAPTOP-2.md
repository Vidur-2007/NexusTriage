# Laptop 2 prompts: patient flow, front desk, doctor workflow

How to use:
- Open Claude Code in `NexusTriage/FULL_CODE`. Run `/clear` before each phase and paste the whole block.
- Wait for Laptop 1's Phase 0a (specs on `main`, about 5 minutes), then `git pull` and start Phase 1. Phase 1 steps 1–3 only touch new files, so they run while L1 builds the scaffold. Do step 4 onwards after L1 says the scaffold PR is merged.
- One branch per tier, one PR per tier. You merge PRs on GitHub; Claude Code never merges. If the previous tier's PR isn't merged yet, branch from that tier's branch and `git merge origin/main` once it lands.
- After any PR lands on `main` (from any laptop), run `git fetch && git merge origin/main` on your branch before the next phase.
- Never touch the model bundle, `models/` (except the new `models/wait_model.joblib` in F34, gitignored), `data/`, `submission/`, `nexus/ml/**`, `nexus/text/**`, `rules.py`, `decide.py`, `vitals.py`, `config/rules.yaml`, `config/costs.yaml`, `config/lexicon/**`, or any scaffold-frozen file (overall spec Section 5).

Checks used below:
- backend (from `FULL_CODE/backend`): `ruff check . && ruff format --check . && mypy && pytest`
- web (from `FULL_CODE/web`): `npm run lint && npm run typecheck && npm test && npm run build`

---

## Phase 1: F4 predicted wait (T1)

```
We are adding features to Nexus Triage (Zenith '26, HC-01 OPD triage) with three laptops in parallel; this is Laptop 2. Read FULL_CODE/CLAUDE.md, docs/specs/features/00-OVERALL-SPEC.md (Sections 3–7) and docs/specs/features/02-LAPTOP-2-SPEC.md (intro and F4), then backend/nexus/db/queue.py, nexus/sim/__init__.py, nexus/sim/queue_model.py, nexus/api/sim.py, config/sim.yaml, config/policy.yaml, data/PACK_README.md (arrival_log).

Branch: git checkout main && git pull && git checkout -b feat/l2-tier1.

Steps 1–3 work before the scaffold is merged (new files only):
1. Empty files backend/nexus/features/__init__.py and backend/nexus/features/l2/__init__.py if they don't exist yet (the scaffold adds the same empty files; identical adds merge cleanly). nexus/features/l2/waits.py: consult_distribution(cfg) from arrival_log.csv (cached), predict_waits(items, now, cfg) as in the spec: walk the queue in list_queue order excluding called/seen, simulate the two-server queue per Monte Carlo draw with numpy, return position, ahead counts by level, p10/p50/p90 minutes and the "assumes" text. Read doctors, draws and seed from config/features/waits.yaml once it exists; until then from a module default that matches the spec.
2. nexus/features/l2/waits_backtest.py + tools/wait_backtest.py: replay 2026-08-25 and 2026-08-27 through a priority queue with the pipeline's levels (import nexus.api.sim._levels, read-only) and the real consult_minutes; at each arrival predict with predict_waits from the queue state at that moment; compare with the simulated start. Write backend/reports/wait_backtest.json (MAE and p10–p90 coverage per level) and print it.
3. tests/features/test_waits.py: seeded p50 for a fixed queue, called/seen excluded, order matches list_queue.

After L1's scaffold is merged (git fetch && git merge origin/main):
4. config/features/waits.yaml with the spec values; api/waits.py: GET /api/waits, GET /api/waits/{visit_id} (summaries, response models); a slip section (order 40) via api/slip_extras.py.
5. web: api/features/l2-waits.ts, components/slots/queue-row/l2-wait.tsx (~12 min with a band tooltip), components/slots/result/l2-wait.tsx (position and band), the queue header line with average expected wait and the backtest MAE (label: simulated day), i18n/features/l2-waits.json (en/hi/te), mocks/features/l2-waits.ts. Vitest for the row slot.

Run the app (python -m nexus serve, npm run dev:real), replay 2026-08-25 at 60x and watch the estimates. Checks green, commit ("L2: F4 predicted wait with backtest"), push. Append to docs/progress/feature-l2.md. Report the backtest table.
```

## Phase 2: F5 reassessment reminders and the re-check flow (T1)

```
Branch feat/l2-tier1. Read 02-LAPTOP-2-SPEC.md section F5, config/policy.yaml (queue_target_minutes), data/triage_primer.md Section 2, db/models.py (triage_history), db/queue.py, pages/Console.tsx (the ?load=&recheck=1 flow from the scaffold).

1. config/features/reassess.yaml (spec values; comment that repeats are team-chosen and first reminders come from the primer).
2. nexus/features/l2/reassess.py due_rechecks(...) and compliance; api/waits.py gets GET /api/reassess and GET /api/reassess/compliance?date= (keep them in L2's waits router).
3. web: components/slots/queue-row/l2-reassess.tsx (amber "Re-check vitals" → /console?load=<id>&recheck=1; red "Unattended"), components/slots/overlay/l2-reassess.tsx (counter linking to the queue filtered), a "Due for re-check" filter chip on pages/Queue.tsx.
4. Tests: due at target, repeat timing, Level 5 courtesy check, unattended rule, a re-check (triage_history source "recheck") clears the due state.
Run: replay a day, wait for a Level 3 to pass 60 min queue time, do the re-check with worse vitals, confirm the level rises and never drops. Checks, commit ("L2: F5 reassessment reminders"), push, progress.
```

## Phase 3: F6 tokens, call next, waiting-area display (T1)

```
Branch feat/l2-tier1. Read 02-LAPTOP-2-SPEC.md section F6, db/models.py (tokens), db/queue.py (call/seen), api/events.py, pages/Queue.tsx, pages/queue/QueueLanes.tsx, i18n/te.json and hi.json for tone.

1. config/features/tokens.yaml (rooms simulated, display_next, rotate_languages_s, announce).
2. nexus/features/l2/tokens.py: token on on_triaged (pack token_no from arrival_log.csv for pack visits; next number per OPD date otherwise), call_next(...).
3. api/tokens.py: POST /api/tokens/call-next, POST /api/tokens/{visit_id}/seen, GET /api/display (tokens only: no complaint, level or flags).
4. web: Queue page "Call next → Room 1 / Room 2" and "Seen" on called rows; components/slots/queue-row/l2-token.tsx; pages/Display.tsx full screen: rotating en/te/hi "Now calling", next tokens, the "emergency patients are seen first; if you feel worse tell the nurse" line in all three languages, clock, useFeed + 5 s poll, optional chime and speechSynthesis (English always; hi/te only when a voice exists). High contrast, readable from 5 m.
5. Tests: token assignment, call-next takes an L2 over an earlier L4, seen leaves the queue, display payload has no clinical fields.
Open /display in a second window during a replay and call a few patients. Checks, commit ("L2: F6 tokens, call next and waiting-area display"), push, progress.
```

## Phase 4: Tier 1 wrap-up and PR

```
Branch feat/l2-tier1. git fetch && git merge origin/main (resolve only in files you own; stop and tell me if a conflict is in a scaffold-frozen file).
1. Both checks.
2. Walk demo spine steps 1, 2 (token call) and 5 from 00-OVERALL-SPEC.md Section 8 on the real backend; list anything broken.
3. Add an L2 section to docs/demo-script.md.
4. Screenshots of the display page and the queue with waits and re-check buttons into docs/screenshots/.
5. Commit, push, open PR feat/l2-tier1 → main ("L2: tier 1 – predicted wait, re-check reminders, tokens and display") stating what is real and what is simulated. Don't merge. Report the link.
```

---

## Phase 5: F12 browser voice and F17 doctor view (T2/T3)

```
Branch: git checkout main && git pull && git checkout -b feat/l2-tier23.
Read 02-LAPTOP-2-SPEC.md sections F12 and F17, pages/console/VoiceButton.tsx, lib/useOnline.ts, components/slots/intake/ host, api/queue.py, db/records.py, api/tokens.py (yours), and L1's api/handover.py if it is on main.

F12: components/slots/intake/l2-browser-voice.tsx (Web Speech API, en-IN/hi-IN/te-IN from the UI language, interim text greyed, final text appended, hidden when the Whisper button shows or when offline), config/features/voice.yaml, tooltip about Chrome's online speech service. Vitest with a mocked SpeechRecognition.
F17: config/features/doctor.yaml (simulated roster), api/doctor.py (GET current, GET today, POST note audited without the note text), pages/Doctor.tsx (room picker, current patient with handover from GET /api/queue/{id}/handover – fall back to the stored result's reasons if that endpoint returns 404 – rule hits, vitals, buttons Call next / Seen / existing doctor override; "My patients today" with measured consult minutes call → seen). Placeholders for Not present, Refer, Request re-check (wired in Phases 8–9).
Tests for the doctor endpoints. Run: replay a day, open /doctor in one window and /display in another, call next three times. Checks, commit ("L2: F12 browser voice, F17 doctor view"), push, progress.
```

## Phase 6: F16 self-registration kiosk (T3)

```
Branch feat/l2-tier23. Read 02-LAPTOP-2-SPEC.md section F16, backend/config/intake_form.yaml (items, ids, te/hi labels, phrases), nexus/scan/models.py (draft shape), pages/console/scanDraft.ts and the IntakeForm load() handle.

1. config/features/kiosk.yaml: urgent_items using the real ids from intake_form.yaml (list which ids you chose and why), draft_ttl_min, idle_reset_s.
2. api/kiosk.py: GET /api/kiosk/options (built from intake_form.yaml), POST /api/kiosk/drafts (code K-nn; feature_records kind=kiosk_draft), GET open drafts, POST consume; urgent picks publish kiosk.urgent.
3. pages/Kiosk.tsx full screen: language first, big number pad for age, sex, who is speaking, problem chips, optional "anything else" (typed or the F12 dictation), consent line placeholder for F43, the code in huge type, idle reset. Urgent pick → full-screen "Go to the nurse desk now" in the chosen language.
4. components/slots/overlay/l2-kiosk-urgent.tsx; components/slots/intake/l2-kiosk.tsx "Kiosk drafts (n)" → load into the form, vitals empty.
5. Tests: options built from the YAML, urgent detection, draft consume; vitest for the kiosk flow on mocks. Kiosk never calls /api/triage (assert it in a test).
Checks, commit ("L2: F16 self-registration kiosk"), push, progress.
```

## Phase 7: F18 sign-in with roles, then the tier 2/3 PR

```
Branch feat/l2-tier23. Read 02-LAPTOP-2-SPEC.md section F18, api/deps.py, api/events.py (add_middleware), api/schemas.py (ActionRequest note about self-declared role), api/client.ts, layouts/AppLayout.tsx (RoleSwitch), backend/.env.example.

1. config/features/auth.yaml (enabled false by default, idle_timeout_min, lockout); .env.example gets NURSE_PIN, DOCTOR_PIN, ADMIN_PIN placeholders (no real values).
2. api/auth.py: login, logout, me; in-memory sessions with idle expiry; hmac.compare_digest; lockout; every login/logout/timeout/lockout audited; PINs never logged.
3. Middleware via events.add_middleware: when enabled, non-GET /api/* (except login) needs a Bearer token; api/deps.py takes the actor role from the session and returns 403 when a body role disagrees; admin can read but not act on the queue.
4. web: pages/Login.tsx; api/client.ts adds the Authorization header when signed in; AppLayout shows name and role instead of RoleSwitch when auth is on; components/slots/overlay/l2-session.tsx warns 2 min before timeout.
5. Tests with auth on and off: existing tests still pass with auth off; with auth on, a nurse cannot de-escalate even by sending role=doctor in the body.
6. git fetch && git merge origin/main; both checks; demo-script L2 steps; commit ("L2: F18 sign-in with roles"), push, PR feat/l2-tier23 → main. Don't merge. Report the link.
```

---

## Phase 8: F30 patient status page and F31 missed token / room balancing (T4)

```
Branch: git checkout main && git pull && git checkout -b feat/l2-tier4.
Read 02-LAPTOP-2-SPEC.md sections F30 and F31, api/tokens.py, api/waits.py, web/package.json, vite env usage in api/client.ts.

F30: npm install qrcode (and its types); config/features/status.yaml (simulated directions per department); api/status.py: GET /api/status/{token}?date= (non-clinical fields only), POST feedback, GET /api/status/feedback/summary; pages/Status.tsx mobile-first with language switch, wait band, now calling, directions (only after the nurse accepted), feedback after seen; QR on /display pointing to /status/<token> using VITE_PUBLIC_URL.
F31: "Not present" on called patients (missed_count, recall_after_min, max_missed → seen with "left without being seen"), display line "Token 47 missed, please come to the desk", "Move to Room 2" (audited), call-next room suggestion. Wire the Doctor page buttons.
Tests: status payload has no clinical fields; missed-token cycle; reassignment audit. Checks, commit ("L2: F30 patient status page, F31 missed tokens and room balancing"), push, progress.
```

## Phase 9: F32 referral board and F33 tasks and visit notes (T4)

```
Branch feat/l2-tier4. Read 02-LAPTOP-2-SPEC.md sections F32 and F33, data/departments.csv, db/records.py, L1's handover endpoint.

F32: config/features/referrals.yaml; api/referrals.py (create with note prefilled from the handover + reason, status transitions audited and published referrals.updated, list by department); pages/Referrals.tsx (board per department, "not acknowledged after N min" highlight, transfer checklist required before "Patient sent"); Doctor page "Refer" button. Label demo referrals simulated.
F33: config/features/tasks.yaml; api/tasks.py (tasks and visit notes as feature_records kinds task and visit_note); pages/Tasks.tsx inbox per role with due/overdue; overlay count of overdue tasks; components/slots/result/l2-notes.tsx thread on the console result card and the doctor view, live via the feed; Doctor "Request re-check" creates a recheck task.
Tests for status transitions, checklist enforcement, task due logic. Checks, commit ("L2: F32 referral board, F33 tasks and visit notes"), push, progress.
```

## Phase 10: F34 wait model v2, then the tier 4 PR

```
Branch feat/l2-tier4. Read 02-LAPTOP-2-SPEC.md section F34, your features/l2/waits.py and waits_backtest.py, config/paths.yaml (splits), how LightGBM is imported in nexus/ml/zoo/base.py.

1. tools/wait_model.py: simulate the train days (3–22 Aug) with the pipeline's levels and the real consult minutes, build snapshots with the spec's features, train LightGBM quantile models (0.1, 0.5, 0.9), evaluate on 23–29 Aug against the F4 formula (MAE and p10–p90 coverage per level). Save models/wait_model.joblib (make sure it is gitignored) and backend/reports/wait_model.json. Print the comparison.
2. waits.py uses v2 when the model file exists and it beat v1 on MAE in the report; otherwise v1. GET /api/waits reports which one is in use.
3. Live accuracy: on call, store predicted-at-triage vs actual (feature_records kind=wait_check); Queue page shows live MAE by level.
4. Delay reasons on the result card and status page (emergencies ahead, busier than usual if L3's forecast endpoint exists, room on break from the simulated roster).
5. Tests for model fallback and reasons.
6. git fetch && git merge origin/main; checks; demo-script; commit ("L2: F34 wait model v2 and accuracy monitoring"), push, PR feat/l2-tier4 → main. Don't merge. Report the link and the v1 vs v2 table.
```

---

## Phase 11: T5 – F42, F43, F47, F49, F50, then the tier 5 PR

```
Branch: git checkout main && git pull && git checkout -b feat/l2-tier5.
Read 02-LAPTOP-2-SPEC.md "T5 packs", pages/Kiosk.tsx, Display.tsx, Doctor.tsx, Status.tsx, api/auth.py.

F42: "Large text" toggle in the header (root font 120%); an accessibility pass on every L2 page (labels, focus order, contrast; fix what you find and list it); speechSynthesis prompts on the kiosk.
F43: consent tick on kiosk and console (an intake slot), stored and audited; with auth on, GETs of slip, handover and record logged as view audit entries by the middleware; confirm display, status and feedback never show complaints; failed-PIN lockout raises an admin banner.
F47: config/features/faq.yaml (OPD hours from the pack README: 08:00–14:00 Monday–Saturday, 08:00–11:00 Sundays and Independence Day; tokens; feeling worse; department locations marked simulated) and a "Questions" screen on the kiosk.
F49: consult note template on the Doctor page (complaint, findings, plan, follow-up, prefilled from the handover), required fields before Seen, "Identity checked" and "Handover read" ticks audited.
F50: /status/:token?print=1 58 mm token layout with QR and print CSS; "Print token" after triage (result slot).
Mark every Telugu/Hindi string you added in docs/progress/feature-l2.md as needing a native speaker's proofread.
Checks, commit, push, PR feat/l2-tier5 → main. Don't merge. Report the link.
```
