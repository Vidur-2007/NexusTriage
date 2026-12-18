# Feature build progress: Laptop 2 (patient flow, front desk, doctor workflow)

## Phase 1: F4 predicted wait (18 Dec, branch `feat/l2-tier1`)

**Landed**
- `features/l2/waits.py`: `predict_waits` walks the queue in `list_queue` order and skips called/seen
  patients. It simulates the two doctors for each Monte Carlo draw (300 draws, seed 11, numpy).
  A called patient keeps a doctor busy for a sampled remaining consult.
- Consult times come from the train split of `arrival_log.csv`, so the backtest days stay unseen.
- `api/waits.py`: `GET /api/waits`, `GET /api/waits/{visit_id}`, and a slip section (order 40).
- `tools/wait_backtest.py` → `reports/wait_backtest.json`.
- Web: the queue-row "~12 min" with the band in a tooltip, "Position N · expected wait" on the result
  card, and a header line with the average wait and the backtest MAE (Simulated tag).

**Backtest** (simulated day: 2026-08-25 and 2026-08-27, Nexus priority queue, pipeline levels, the
pack's consult minutes): MAE 0.21–0.24 min for Levels 1–3 and ABSTAIN, 1.39 min for Level 4, and
70.2 min for Level 5. p10–p90 coverage is 75–85% for Levels 1–3, 50% for Level 4 and 8% for Level 5.

**Known gaps**
- Level 5 is under-estimated because later emergencies jump ahead (the `assumes` text says so).
  F34 is the fix.

## Phase 2: F5 re-check reminders

**Landed**
- `features/l2/reassess.py`:
  - First reminder at the primer's target time (policy.yaml).
  - Repeats and the Level 5 courtesy check at 180 min are team-chosen (`reassess.yaml`).
  - "Unattended" is more than 2× the first reminder time with no staff action.
  - A `triage_history` row with source `recheck`, or a `remeasure` action, clears the reminder.
    Wall-clock stamps are mapped onto the replay clock first.
- Endpoints: `GET /api/reassess` and `GET /api/reassess/compliance?date=`.
- Web:
  - Amber "Re-check vitals" (→ `/console?load=<id>&recheck=1`) and red "Unattended" on queue rows.
  - An overlay counter linking to `/queue?filter=recheck`.
  - A "Due for re-check" chip on the Queue page.

**Checked live** (60× replay of 25 Aug): a Level 3 that had waited 118 min was re-checked with worse
vitals and went to Level 2, and the reminder cleared. A calmer re-check kept it at 2; the audit says
"kept current 2 (more urgent)".

**Simulated**
- The repeat intervals, the Level 5 courtesy check and the ABSTAIN 5 min target are ours.
- Level 1 gets no re-check: it is F1's alert.

## Phase 3: F6 tokens, call next, display

**Landed**
- `features/l2/tokens.py` + `api/tokens.py`:
  - A token on `on_triaged`: the pack's `token_no` for pack visits, otherwise the next number above
    the pack's numbers for that date. A replay clears old calls.
  - `POST /api/tokens/call-next` (queue action `call`, audited with the room).
  - `POST /api/tokens/{id}/seen` (action `seen`; consult minutes timed on the wall clock in
    `feature_records` kind `consult`).
  - `GET /api/tokens`.
  - `GET /api/display`: tokens and rooms only; the model forbids extra fields.
- Web:
  - "Call next → Room 1 / Room 2" on the Queue page.
  - Token, room and "Seen" on queue rows.
  - `/display`: full screen, rotating en/te/hi, the next ten tokens, the safety line in all three
    languages, a clock, the feed plus a 5 s poll, and an optional chime and speech.

**Simulated:** room names.

## Phase 4: tier 1 wrap-up

**Checked live**
- A 60× replay of 25 Aug with real-mode web.
- Three calls: the nurse-now lane goes first, then by level.
- The display updates.
- Waits and re-checks are live.

**Screenshots:** `docs/screenshots/l2-*.jpg`.

**Known gaps**
- Nothing sees patients during a replay unless staff press Call next/Seen. So in a long replay the queue
  only grows and most rows end up due for a re-check (121 due by 10:45 on 25 Aug). For the demo, call
  patients while it runs, or replay a short window.
- The 4 `tests/scan/test_phrases.py` failures were on `main` before this branch.
- Every Telugu and Hindi string in `i18n/features/l2-*.json` needs a native speaker's proofread.

## Phase 5: F12 browser voice, F17 doctor view (branch `feat/l2-tier23`)

Branched from `feat/l2-tier1`, not `main`: tier 1 and the scaffold (PR #12) are not on `main` yet.

**F12: browser dictation**
- `components/slots/intake/l2-browser-voice.tsx`: "Dictate (browser)" with the Web Speech API, in
  `en-IN`/`hi-IN`/`te-IN` from the UI language.
  - Interim words show greyed next to the button. Each final phrase is appended to `#chief_complaint`
    through a native input event, so react-hook-form sees an ordinary edit and L1's form stays untouched.
  - Stops after 45 s (`voice.yaml max_seconds`). The web uses a constant because `/api/config` does not
    expose feature configs.
  - Hidden when the Whisper button shows, when offline, or when the browser has no SpeechRecognition.
  - The tooltip says Chrome sends audio to its online speech service: use synthetic speech in the demo.
- 7 vitest tests with a fake SpeechRecognition.

**F17: doctor view**
- API in `api/doctor.py` and `features/l2/doctor.py`:
  - `GET /api/doctor/{room}/current`: token, item, complaint, stored reasons, rule hits, vitals, notes.
  - `GET /api/doctor/{room}/today`: consults since midnight, minutes measured from call to seen.
  - `POST /api/doctor/{visit_id}/note`: audited as `doctor_note` "consult note saved, N chars", never
    the text.
- Consult tracking hardened in `tokens.py`:
  - A doctor override on a called patient no longer lets call-next call them again (open consults are
    skipped).
  - Calls and seen made through the plain queue action now open and close the consult timing too.
- `/doctor`:
  - Room picker; the simulated roster is shown with `SimulatedTag`.
  - Call next, Seen, and Change level (the existing override, role doctor, reason required).
  - Placeholders for Not present, Refer and Request re-check (F31–F33).
  - Handover from L1's `GET /api/queue/{id}/handover`, falling back to the stored reasons on 404 (the
    endpoint is not merged yet).
  - Rule hits, vitals with cleaning chips, consult note, and "My patients today".
- 8 backend tests in `tests/features/test_doctor.py`; 2 vitest tests for the handover fallback.

**Fix:** the L2 backend tests passed `complaint_text`, which `make_record` ignores. They now pass
`chief_complaint`, and every test still passes with the real complaints.

**Live run:** 60× replay of 25 Aug, with `/doctor` and `/display` open.
- Call next three times: Room 1 got tokens 22 and 26, with a note and a Seen in between; Room 2 got
  token 67.
- The display showed 67 → Room 2 and 26 → Room 1.
- Today listed token 22 at 2 s, call to seen.
- The audit had `doctor_note` with the length only.
- Screenshot: `docs/screenshots/l2-doctor-view.jpg`.

**Simulated:** the doctor names, rooms and breaks.

## Phase 6: F16 self-registration kiosk (branch `feat/l2-tier23`)

**Urgent items** (`kiosk.yaml`): `chest_pain`, `breathing`, `fits`, `snake_bite`, `weak_side`, `poison`,
`preg_bleed`.
- These are exactly the problem items whose phrase alone, with no vitals, makes the pipeline raise a red
  flag at Level 2 (RF_CHEST_PAIN_CARDIAC, RESP_DISTRESS, SEIZURE, SNAKEBITE, STROKE_SIGNS, POISONING,
  PREGNANCY_BLEEDING).
- Every other item triages Level 3–5 with no flag. `test_kiosk.py` re-checks this split against the
  pipeline.
- The spec's `unconscious` has no item: an unconscious patient can't use a kiosk. `fainting` alone triages
  Level 4 with no flag, so it is not urgent.

**Backend** (`api/kiosk.py`, `features/l2/kiosk.py`):
- `GET /api/kiosk/options` builds the problem chips (keys, en/te/hi labels) and sex options from
  `intake_form.yaml`, with an urgent flag per chip.
- `POST /api/kiosk/drafts` returns `{id, code: "K-n", urgent}`, never a level.
  - The complaint is worded by the paper-form reader's `build_draft`: Hindi phrases only where triage reads
    them like English, and English for Telugu.
  - "Who is answering: family" suggests the arrival mode "brought by family".
  - Audited as `kiosk_draft` with the code and problem keys.
  - Publishes `kiosk.draft`, plus `kiosk.urgent` when an urgent item was picked.
- `GET /api/kiosk/drafts?status=open` lists urgent drafts first; drafts expire after `draft_ttl_min`.
- `POST .../consume` loads a draft once (a second load gets 409) and is audited.
- Nothing calls the pipeline or the queue.

**Web**
- `/kiosk`, full screen:
  - Language first, then a big number pad for the age, sex, who is answering, problem chips with icons,
    "anything else" (typed, or dictated with the F12 hook `useDictation`), and the consent line
    (F43 placeholder, recorded but not required).
  - The code shows in huge type, and the kiosk starts over after `idle_reset_s` untouched.
  - An urgent chip skips the rest of the form: a full-screen "Go to the nurse desk now" in the patient's
    language, with the code.
- Console slot "Kiosk drafts (n)": loads a draft into the form with empty vitals and rings the vitals and
  the arrival mode.
- Overlay: a red staff banner while an urgent draft is open, until a nurse loads it or dismisses it.

**Tests**
- 10 backend tests: options from the YAML, the urgent split against the pipeline, publish, wording per
  language, consume and 409, expiry, no triage or queue rows.
- 5 vitest tests, run through the real mock handlers: the Telugu flow, the urgent flow, the age limit,
  idle reset, and that the kiosk never requests `/api/triage`.

**Live run** (kiosk tab and console tab):
- A Telugu patient got K-1; chest pain got K-2 with the urgent screen.
- The console banner appeared, and the drafts list put K-2 first.
- Loading K-1 filled "fever, cough; since 3 days" with empty, ringed vitals.
- The kiosk made 0 triage requests.
- Screenshots: `docs/screenshots/l2-kiosk-*.jpg` and `l2-console-kiosk-loaded.jpg`.

**Known issue (not L2's):** in Hindi, the kiosk writes the Hindi phrases for vomiting, headache and injury.
The failing `tests/scan/test_phrases.py` cases show those triage differently from the English phrases.
That is the existing paper-form wording, and it should be fixed in `intake_form.yaml` or the lexicon.

## Phase 7: F18 sign-in with roles (branch `feat/l2-tier23`)

**Config**
- `auth.yaml`: `enabled: true` marks the pack as installed. Sign-in itself is `sign_in: false` by default.
  - L1's scaffold test requires `enabled: true` in every feature config, so the on/off switch is a
    separate key.
  - `AUTH_ENABLED` in the environment or `backend/.env` overrides `sign_in`. Restart after changing it.
- Other settings: `idle_timeout_min` 15, `warn_before_min` 2, lockout 5 / 5 / 5, `public_posts` (login
  and the patient kiosk), and `admin_blocked` paths.
- `.env.example` has empty `AUTH_ENABLED`/`NURSE_PIN`/`DOCTOR_PIN`/`ADMIN_PIN` lines.

**Backend**
- `features/l2/auth.py` `SessionStore`: in-memory sessions; PINs compared with `hmac.compare_digest` and
  never logged or stored.
  - A role with no PIN set cannot sign in.
  - Lockout is per role.
  - Idle expiry: non-GET calls and `/auth/ping` refresh a session, reads don't (pages poll constantly).
- `api/auth.py`:
  - Endpoints: login, logout, ping, me.
  - `AuthMiddleware` (`events.add_middleware`): non-GET `/api/*` calls need a Bearer token (401), except
    the public posts; admin gets 403 on patient-acting paths.
  - Audit entries `auth_login`, `auth_logout`, `auth_timeout` and `auth_lockout`, without the PIN.
- `api/deps.py` `actor()`:
  - With a session, a human role comes from the session, and a request role that disagrees gets 403.
  - Server roles (system, kiosk, replay) pass through.
  - The L2 request models now have an optional `role` (default from the session, or nurse/doctor as
    before).

**Web**
- `api/features/l2-auth-token.ts` keeps the token in sessionStorage, and `api/client.ts` adds the header.
- `pages/Login.tsx` is a full-screen page with name, role and PIN.
- AppLayout shows `SessionBadge` (name, role, sign out) instead of the role switch when sign-in is on.
  Signing in sets the UI role, so the queue buttons send a matching role.
- `slots/overlay/l2-session.tsx`:
  - sends a signed-out tab to `/login?next=…`;
  - pings on user activity, at most once a minute;
  - warns 2 min before the end, with "Stay signed in";
  - goes to `/login?expired=1` once the server has ended the session.

**Tests**
- 10 backend tests, with sign-in on and off. They cover: a nurse claiming `role: doctor` to de-escalate
  gets 403; the role comes from the session when the body omits it; admin reads but can't act; the kiosk
  needs no sign-in; lockout, logout and timeout are audited; reads don't extend a session; no PIN means
  no sign-in.
- 5 vitest tests.
- With sign-in off the whole suite passes unchanged.

**Live run** (8010/5181; port 8000 was the user's own server):
- `/queue` went to `/login`. A wrong PIN showed an error. Nurse "Asha" signed in and triaged demo case 1.
- Sign out, then admin "Ops": the queue reads fine, and Call next got 403.
- The audit log has the login and logout entries. The server log has no PINs.

**Known gaps**
- Triage is still audited as `system`, not as the signed-in nurse: `api/triage.py` is core and passes
  "system".
- The core `ActionRequest` role defaults to nurse, so with sign-in on a doctor must send `role: doctor`
  on queue actions. The web does this; other clients must too.

## Phase 8: F30 patient status page, F31 missed tokens and room balancing (branch `feat/l2-tier4`)

Branched from `feat/l2-tier23`, not `main`: #12, #13 and #16 are not merged yet.

**F30 patient status page**
- `npm install qrcode` and `@types/qrcode` (the one allowed addition). npm reported no vulnerabilities.
- `status.yaml`: simulated room/floor and en/te/hi directions for all 13 departments, `poll_s` and the
  comment limit.
- API (`api/status.py`, `features/l2/status.py`):
  - `GET /api/status/{token}?date=`. The date defaults to the queue clock's day.
  - `PatientStatus` forbids extra fields and has none for a complaint, level, flag or vital.
  - It gives the state (waiting / called / missed / seen / left), people ahead, the F4 band, the room
    once called, and now calling.
  - The department and directions appear only after a nurse **accept**.
  - `POST /api/status/{token}/feedback`: once, after the visit; stored as `feature_records(kind=feedback)`.
  - `GET /api/status/feedback/summary` (counts and averages) feeds L3's ops page.
  - Status posts are public when sign-in is on (`auth.yaml public_posts` now takes `/api/status/*`
    prefixes).
- `/status/:token` page:
  - Mobile-first, with a remembered en/te/hi switch.
  - Feedback: three smiley questions, an optional comment and a complaint tick.
  - `/status/find` asks for the token number.
- QR codes are drawn locally on `VITE_PUBLIC_URL`, or this origin if unset:
  - on `/display` (it opens `/status/find`: one screen can't carry a QR per patient);
  - on the console result card (`slots/result/l2-status-qr.tsx`, opening `/status/<token>`).

**F31 missed tokens and room balancing** (`features/l2/recall.py`, `tokens.yaml` `recall_after_min` 10,
`max_missed` 3)
- `POST /api/tokens/{id}/not-present`:
  - adds one to `missed_count`, clears the call, puts the patient back to waiting, and closes the consult
    as `missed`;
  - audited as `token_missed`, e.g. "Token 47 not present in Room 1 (1 of 3); recall after 10 min";
  - call next skips the patient for 10 min (queue clock);
  - the display shows "Token 47 missed, please come to the desk" and leaves it off the Next row;
  - the 3rd miss is queue `seen` with reason "left without being seen" (L3's abandonment).
- `POST /api/tokens/{id}/move {room}`: audited as `token_move` ("Token 2: Room 1 -> Room 2"); the token,
  display, open consult and doctor view follow the move.
- `GET /api/tokens` now has `loads` and `suggested_room` (the free room idle longest, then the fewest
  consults in the last hour). The Queue page marks the suggested room's button.
- Not present also appears on called queue rows. The Doctor page wires Not present and "Move to Room 2";
  Refer and Request re-check wait for Phase 9.

**Tests:** 9 backend tests in `test_status_recall.py`:
- the status payload has no clinical fields;
- the department appears only after accept;
- feedback once, after the visit;
- 404s;
- feedback is public with sign-in on;
- the full missed cycle to "left without being seen";
- the move audit and the room suggestion.

Plus 9 vitest tests: the status page states, language, feedback, find; and the display's missed line and
QR.

**Live run** (8010/5181):
- Token 1: Not present. Call next skipped it and took token 2, which was then moved to Room 2.
- The display showed "Token 1 missed…" and a QR code. The phone showed "missed" for 1, "Go to Room 2
  now" with Ophthalmology directions for 2 (accepted), and Telugu people-ahead and wait for 4.
- Feedback in Hindi after seen; the summary counted it.

**Bugs found and fixed in the live run**
- The thank-you message vanished after sending (the refetch closed the form); the test now covers it.
- A missed token also showed in the Next row.
- Missed consults showed only "–" in "My patients today".

**Known gaps**
- Token numbers are sequential, so anyone can open another token's page or post its feedback. The page
  shows no more than the display does, plus the wait band and directions.
- Department names on the status page are in English.

## Phase 9: F32 referral board, F33 tasks and visit notes (branch `feat/l2-tier4`)

**F32 referrals**
- `referrals.yaml`: `ack_warn_min` 15, urgencies, the transfer checklist (identity checked, handover
  given, escort arranged), `receiving_simulated: true`.
- API (`api/referrals.py`, `features/l2/referrals.py`):
  - Board settings (13 departments).
  - Prefill: L1's handover lines via `nexus.api.handover.build` when #17 is merged; until then the
    stored triage (complaint, level and department, red flags, first reasons). "Reason for referral"
    comes last.
  - Create, list (today, by department) and status changes, stored as `feature_records(kind=referral)`.
  - Transitions: sent → acknowledged → completed, or rejected with a reason from sent or acknowledged.
    Anything else gets 409.
  - "Patient sent" (completed) gets 422 until every checklist item is ticked; the server enforces it too.
  - Every change is audited (`referral_<status>`) and published as `referrals.updated`.
- `/referrals` board: grouped by receiving department, with a department filter and open counts.
  - A referral still "sent" after 15 min is highlighted.
  - The checklist must be ticked before "Patient sent".
  - It carries a Simulated tag: in the demo the receiving department is a teammate.
- Doctor "Refer": a dialog with department, urgency and reason, and the note prefilled and editable.

**F33 tasks and visit notes**
- `tasks.yaml`: default due minutes per type (recheck 15, bring_report 30, escort 10, other 30),
  `due_soon_min` 5, the note limit, and `close_recheck_on_triage`.
- API (`api/tasks.py`, `features/l2/tasks.py`):
  - Tasks are `kind=task` with wall-clock due times, `overdue`/`due_soon`, and created/done audited.
  - `/api/tasks/summary` feeds the overlay.
  - A re-check triage (source `recheck`) closes the visit's open re-check tasks.
  - Visit notes are `kind=visit_note` under `/api/visits/{id}/notes`, audited with the length only, and
    published as `notes.added`.
- Admin is blocked on `/api/visits` as well.
- `/tasks` inbox:
  - per role, overdue first, with due-in / overdue / due-soon labels;
  - Done; a re-check task links to the console in re-check mode;
  - "Show done".
- Overlay "N overdue tasks" for the current role.
- The visit-notes thread (`pages/tasks/VisitNotes.tsx`), live via the feed, shows on the console result
  card (`slots/result/l2-notes.tsx`) and in the doctor view.
- Doctor "Request re-check" creates a `recheck` task for nurses.

**Tests**
- 11 backend tests:
  - prefill from the triage, and from the L1 handover when present;
  - status transitions audited and published;
  - the checklist enforced;
  - a rejection needs a reason;
  - the board filter and ack warning;
  - task due logic;
  - inbox, done and summary;
  - a re-check triage closes the task;
  - the notes thread audited without the text.
- 4 vitest tests: the checklist gates Patient sent; overdue highlight and reject reason; the inbox order
  and labels; posting a note.

**Live run** (8010/5181):
- Doctor called a Level 2 chest pain, added a visit note and referred to Cardiology (urgent). The note
  was prefilled from the triage plus the reason.
- Request re-check put a nurse task in the inbox, due in 15 min.
- Board: Acknowledge; "Patient sent" stayed disabled with 2 of 3 ticks, then completed.
- A re-check triage closed the task.
- The audit has `visit_note` (length only), `referral_sent`/`acknowledged`/`completed`, `task_created`
  and `task_done`.
- Screenshots: `docs/screenshots/l2-refer-dialog.jpg`, `l2-referral-board.jpg`, `l2-tasks-nurse.jpg`,
  `l2-doctor-refer-recheck-notes.jpg`.

**Fixed during the run:** the Refer dialog's department select was wrapped in its label, so its
accessible name included every option. It now uses explicit `htmlFor` labels.

**Known gaps**
- Department names are English only.
- Task due times use the wall clock, also during a fast replay.

## Phase 10: F34 wait model v2 and accuracy monitoring (branch `feat/l2-tier4`)

**Model** (`tools/wait_model.py`, `features/l2/wait_model.py`)
- Data: the 20 train days (3–22 Aug) and the 7 holdout days run through the F4 backtest's queue:
  Nexus policy, 2 doctors, pipeline levels, the pack's consult minutes.
- Snapshots: each arrival's newcomer plus 3 other waiting patients in training (57,619 rows); each
  newcomer on the holdout (5,533).
- Features: patients ahead by level, own level, minutes waited, minutes since 08:00, weekday, a
  short-day flag (Sundays and 15 Aug), doctors, arrivals in the last 30 min, patients with a doctor now.
- LightGBM quantile models (0.1/0.5/0.9) in `models/wait_model.joblib` (gitignored); report in
  `backend/reports/wait_model.json`.

| level | n | v1 MAE | v2 MAE | v1 p10–p90 cov | v2 cov |
|---|---|---|---|---|---|
| 1 | 34 | 0.17 | 0.20 | 88.2% | 94.1% |
| ABSTAIN | 125 | 0.20 | 0.21 | 87.2% | 97.6% |
| 2 | 233 | 0.19 | 0.22 | 87.1% | 92.7% |
| 3 | 931 | 0.21 | 0.24 | 85.9% | 89.7% |
| 4 | 2527 | 2.36 | 1.23 | 48.6% | 80.3% |
| 5 | 1683 | 74.86 | 16.61 | 15.1% | 51.2% |
| all | 5533 | 23.90 | 5.67 | 47.4% | 74.0% |

- v2 wins overall. v1 is as good for Levels 1–3, within 0.03 min. v2 learns that later emergencies jump
  ahead of Levels 4–5.
- **Simulated days, not measured waits.** Train-day levels are in-sample for the triage models.

**When v2 is used:** only if the model file exists and the report, written for that exact file (sha256),
says v2 won. Otherwise v1. `GET /api/waits` reports `model {version, reason}`, and the Queue header
shows it.
- Live, each v2 band is raised to at least the band of the patient ahead, so the estimates never go down
  along the queue.
- The F4 backtest always runs v1.

**Live accuracy**
- The estimate at triage is stored as `feature_records(kind=wait_check)`; a re-check keeps the first one,
  a replay re-run resets it.
- A call closes it with the real wait on the queue clock.
- `GET /api/waits/accuracy` gives MAE and coverage by level, shown in the Queue header.

**Delay reasons** (`features/l2/delays.py`, `GET /api/waits/{id}/reasons`, also in `PatientStatus`):
- "N emergencies arrived ahead of you" (Levels 1, nurse-now and 2 who arrived later and are ahead).
- "Busier than a usual Monday at 10:00": last-hour arrivals against the train days' median for that
  weekday and hour. L3's forecast endpoint is still a stub on their branches, so this uses the pack.
- "Room 2 on break (simulated)" from the `doctor.yaml` breaks.
- Shown on the console result card and the status page, in all three languages.

**Tests:** 8 backend tests (fallback to v1 with no file, no report, a loss or a sha mismatch; v2 when it
won; dispatch and the running max; live accuracy, re-check keep and replay reset; the three reasons) and
4 vitest tests. The feature tests pass with and without the model file.

**Live run** (8010/5181):
- `/api/waits` reported v2.
- Two calls were scored, MAE 0.15 min. A Level 5 behind two later Level 2s had the reason
  "emergencies_ahead n=2".
- The Queue header line rendered.
- Screenshot: `docs/screenshots/l2-queue-wait-model-live.jpg`.
- Fixed in the run: v2 estimates could go down along the queue (waited time); the running max fixes it.

`git merge origin/main`: already up to date.

## Phase 11: T5 packs – F42, F43, F47, F49, F50 (branch `feat/l2-tier5`)

Branched from `feat/l2-tier4`, not `main`: #12, #13, #16 and #18 are not merged yet.

**F42 large text and accessibility**
- "Large text" toggle in the header (root font 120%, remembered on the device).
- The kiosk reads each prompt aloud: in Hindi or Telugu when the browser has that voice, else in English. There is a "Read aloud" toggle.
- Accessibility pass: a scripted Playwright audit of `/queue`, `/doctor`, `/referrals`, `/tasks`, `/console`, `/login`, `/display`, `/kiosk` and `/status`, checking labels, accessible names, image alt text, positive tabindex and text contrast.
  - Fixed: the display's "Room names are simulated" footnote (neutral-500 on black, about 4.2:1) is now neutral-400.
  - Fixed: the kiosk Questions screen is a labelled modal dialog with focus on its close button.
  - Fixed: the consult template marks its required fields with `aria-required`.
  - Fixed earlier, in Phase 9: the Refer dialog's labels.
  - The script reported no unlabelled controls, unnamed buttons or links, images without alt, or positive tabindex. Its display contrast hits were false positives (Tailwind's oklch colours), checked by hand.

**F43 consent, access log, masking**
- Consent tick on the kiosk (stored with the draft) and in the console (intake slot `l2-consent`).
  - A loaded kiosk draft pre-ticks the console tick.
  - The result slot records the answer for the triaged visit: `feature_records(kind=consent)`, audited as `consent`.
  - `POST /api/consent` and `GET /api/consent/{visit_id}`.
- With sign-in on, GETs of a visit's slip, handover and stored record are audited as `view` entries by the middleware, once per person, visit and page every 5 min.
- A test confirms the display, status page and feedback summary never contain the complaint.
- Lockout: `GET /api/auth/lockouts`, published as `auth.lockout`. An admin banner shows "Doctor sign-in locked after 5 wrong PINs, until 10:37".

**F47 kiosk Questions**
- `faq.yaml`: OPD hours from the pack README (08:00–14:00 Monday–Saturday; 08:00–11:00 Sundays and Independence Day), how tokens work, what to do if you feel worse, and where each department is.
- Department locations come from `status.yaml` and are marked simulated.
- `GET /api/kiosk/faq`; a "Questions" screen on the kiosk that reads the answer aloud.

**F49 consult template**
- The doctor view has complaint, findings, plan and follow-up fields; the complaint is prefilled from the handover's C/O line or the stored complaint.
- Ticks: "Identity checked (token and age)" (required) and "Handover read".
- `POST /api/doctor/{id}/finish` refuses with 422 until complaint, findings, plan and the identity tick are in (`doctor.yaml note_required`, `required_checks`).
  - It saves the note (audited with its length) and audits the ticks as `consult_checks`, then marks the patient seen.
  - The top "Seen" button submits the template.

**F50 thermal token**
- `/status/<token>?print=1`: a 58 mm slip with print CSS. It shows the token in large type, the date and time, a QR code to the status page, and "you will be called" in Telugu, Hindi and English. The print dialog opens on its own.
- "Print token N" button on the console result card.

**Tests:** 8 backend tests in `test_t5.py` (FAQ, kiosk and console consent, view log on and off, the lockout list, no complaint on public pages, the template's required fields and ticks) and 4 vitest tests in `t5.test.tsx`.


**Translations to proofread.** A native speaker should check every Telugu and Hindi string L2 added in all phases before real patients see them:
- `web/src/i18n/features/l2-*.json`: a11y, auth, consent, doctor, kiosk, referrals, reassess, status, tasks, tokens, voice and waits.
- `backend/config/features/faq.yaml`, `consent.yaml` and `status.yaml` (directions).
- The kiosk's problem labels come from `intake_form.yaml` (Part D, not L2).

### Phase 11 follow-up: live check, department names, full rehearsal

**Department names** in Telugu and Hindi (`i18n/features/l2-departments.json`, `deptName()`): on the status page, the kiosk Questions table, the referral board, referral cards and the Refer dialog. The API keeps the English names. These need a proofread too.

**Full L2 rehearsal on the real backend** (8010, `vite preview --mode real` on 5181): all 13 scripted steps passed, with no page errors.
1. The display loads with its QR code.
2. The Queue header shows wait model v2.
3. A Level 3 waiting 70 min has a "Re-check vitals" link in re-check mode.
4. Large text sets the root font to 120%.
5. Kiosk: Questions shows the hours; Read aloud is present; a Telugu draft got a code; chest pain gave the urgent screen.
6. Console: the kiosk draft loaded with the consent pre-ticked; Dictate (browser) is shown; after triage the result card had "Consent recorded", Print token and Visit notes.
7. Doctor: the template kept Seen disabled until findings, plan and the identity tick were in; then the patient was seen.
8. Not present put the token on the display's missed line.
9. Refer → acknowledge → the three ticks → patient sent. Request re-check put a task in the nurses' inbox.
10. The status page opened in Telugu; the 58 mm print slip showed the QR code.
11. The audit had consent, kiosk_draft, kiosk_consume, call, doctor_note, consult_checks, seen, token_missed, referral_sent, referral_completed and task_created.

**Fixed:** the header "A+" stacked the "+" under the "A" (the button was a grid; it is now inline flex).

**Screenshots:** `docs/screenshots/l2-kiosk-questions.jpg`, `l2-consult-template.jpg`, `l2-console-consent-print-notes.jpg`, `l2-print-token-58mm.jpg`, `l2-status-dept-te.jpg`.

**Not rehearsed in the browser:** sign-in (step 9). Its API tests pass, and it was checked live in Phase 7.

### Gap review against the L2 spec (all features)

**Checked**
- Every spec item for F4–F6, F12, F16–F18, F30–F34 and the T5 packs is built.
- Every L2 endpoint has a summary and a response model.
- State-changing staff actions are audited.
- Display speech uses Hindi and Telugu voices when the browser has them.

**Fixed**
- **Queue page and lanes:** these L2-owned pages still had English-only text (title, replay controls, toasts, lane headings, statuses, "Nobody waiting"). It now goes through i18n (`l2-queue.json`, en/hi/te). Level names and targets use the core labels.
- **Patient-facing labels:** the kiosk number pad, the print button and the status page's language switch had English-only labels. They are translated now.
- **F49:** the template prefilled only the complaint. Findings now start from the vitals, using the handover's "Vitals:" line or the stored readings. Plan stays empty and required, so the doctor still writes something before Seen.

**Left as documented:** the display QR opens `/status/find`, not a per-token page; the console card and printed slip carry the per-token QR. The new hi/te strings in `l2-queue.json` join the proofread list.
