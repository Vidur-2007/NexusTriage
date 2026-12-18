# Laptop 2 spec: patient flow, front desk, doctor workflow

Read `00-OVERALL-SPEC.md` first. L2 starts while L1 builds the scaffold (only new files until the scaffold is on `main`), then builds:

| Tier | Packs |
|---|---|
| T1 | F4 predicted wait · F5 reassessment reminders · F6 tokens, call next, waiting-area display |
| T2/T3 | F12 browser voice · F17 doctor view · F16 kiosk · F18 sign-in with roles |
| T4 | F30 patient status page · F31 missed token and room balancing · F32 referral board · F33 tasks and visit notes · F34 wait model v2 |
| T5 | F42 large text, accessibility, announcements · F43 consent, access log, masking · F47 kiosk FAQ · F49 consult note template · F50 thermal token |

Backend code goes in `backend/nexus/features/l2/<feature>.py` and the L2 routers (`api/waits.py`, `tokens.py`, `doctor.py`, `kiosk.py`, `auth.py`, `status.py`, `referrals.py`, `tasks.py`). Web code in `web/src/pages/<Page>.tsx`, `components/slots/<slot>/l2-<feature>.tsx`, `api/features/l2-<feature>.ts`, `i18n/features/l2-<feature>.json`, `mocks/features/l2-<feature>.ts`. L2 owns `pages/Queue.tsx` and `pages/queue/QueueLanes.tsx` (not `SimPanel.tsx`/`Timeline.tsx`, which are L3's).

Pack facts L2 relies on: `arrival_log.csv` has `token_no` per day, `consult_minutes` (synthetic, independent of the patient's condition; median 0.7, mean 0.83, range 0.3–4.4) and FCFS start times for 2 doctors from 08:00. OPD hours 08:00–14:00 Monday–Saturday; 08:00–11:00 on Sundays and Independence Day (pack README). About 800 arrivals a day (38 days, 249 to 1,165).

---

## F4. Predicted wait per patient (T1)

Already there: `waited_min` and `overdue` per queue item; queue order in `nexus/db/queue.py` (lane rank, overdue first, arrival).

Backend
- `config/features/waits.yaml`:
  ```yaml
  # Owner: L2. Doctors = 2 per the problem statement. Consult minutes come from arrival_log.csv.
  enabled: true
  doctors: 2
  consult_minutes_fallback: 0.7     # used only when arrival_log.csv is missing
  draws: 300                        # Monte Carlo draws for the p10/p50/p90 band
  seed: 11
  exclude_status: [called, seen]
  ```
- `features/l2/waits.py`:
  - `consult_distribution(cfg)`: the empirical `consult_minutes` from `arrival_log.csv`, cached.
  - `predict_waits(items, now, cfg) -> dict[visit_id, WaitEstimate]` where `WaitEstimate = {position, ahead: {by_level counts}, minutes_p10, minutes_p50, minutes_p90, assumes: str}`. Walk the queue in priority order (excluding `called`/`seen`); for each patient, the work ahead is the sum of sampled consult times of everyone ahead, shared by `doctors` servers (simulate the two-server queue per draw, not just divide by 2). Draws are vectorised with numpy.
  - `assumes` says: "Assumes no new emergencies arrive; Level 3–5 waits grow if they do."
- `GET /api/waits` → all estimates; `GET /api/waits/{visit_id}`. Register a slip section (order 40): "Expected wait about 12 min (8–17), estimate".
- `features/l2/waits_backtest.py` + `tools/wait_backtest.py`: replay one holdout day (levels from the pipeline via `nexus.api.sim._levels`, read-only) through a priority queue with the day's real `consult_minutes`; at each arrival, predict with `predict_waits` from the queue state at that moment and compare with the simulated start. Output MAE and p10–p90 coverage by level to `backend/reports/wait_backtest.json`. This is the honest accuracy number for the demo.

Web
- `components/slots/queue-row/l2-wait.tsx`: "~12 min" (p50) after the waited time, tooltip with the band and position.
- `components/slots/result/l2-wait.tsx`: "Position 14 · expected wait about 12 min (8–17)".
- Queue page header: "Average expected wait now: 9 min · backtest MAE 2.1 min (simulated day)".

Tests: a fixed queue gives a known p50 with a seeded draw; called/seen excluded; ordering matches `list_queue`.

## F5. Reassessment reminders and the re-check flow (T1)

Already there: the `remeasure` action, `overdue` from `policy.yaml: queue_target_minutes` (primer Section 2: Level 2 ≤ 15 min, Level 3 ≤ 60, Level 4 ≤ 120, Level 5 routine; ABSTAIN 5 min is ours).

Backend
- `config/features/reassess.yaml`:
  ```yaml
  # Owner: L2. First reminder at the primer's target time; repeats are team-chosen.
  enabled: true
  first_due: from_policy               # policy.yaml queue_target_minutes
  repeat_min: {"ABSTAIN": 5, "2": 10, "3": 30, "4": 60}
  level5_courtesy_min: 180             # Level 5 has no target; a courtesy check after 3 h
  unattended_factor: 2.0               # waited > 2 x target with no staff action at all
  ```
- `features/l2/reassess.py`: `due_rechecks(db, items, now, cfg)` → `[{visit_id, level, waited_min, due_since_min, reason, unattended}]`. A re-check counts when `triage_history` has a `source=recheck` entry (or a `remeasure` action) after the due time. `reason` reads "Waited 64 min, Level 3 target is 60 min (primer Section 2)".
- `GET /api/reassess`; `GET /api/reassess/compliance?date=` → share of due re-checks done within `repeat_min` (L3's safety board reads it).
- The re-check itself uses the scaffold: the console opens `/console?load=<id>&recheck=1`, the nurse re-enters vitals, `POST /api/triage` with the same `visit_id` (source `recheck`). The scaffold keeps the more urgent level.

Web
- `components/slots/queue-row/l2-reassess.tsx`: amber "Re-check vitals" button when due; red "Unattended" when unattended. Click opens the console in re-check mode.
- `components/slots/overlay/l2-reassess.tsx`: a small counter "3 due for re-check" linking to the queue filtered to them.
- Queue page: a filter chip "Due for re-check".

Tests: due at target, repeat timing, Level 5 courtesy, unattended rule, re-check clears the due state.

## F6. Tokens, "call next", waiting-area display (T1)

Backend
- `config/features/tokens.yaml`: `rooms: ["Room 1", "Room 2"]` (two doctors per the brief; room names simulated), `display_next: 10`, `rotate_languages_s: 8`, `announce: true`.
- `features/l2/tokens.py`:
  - On `on_triaged`, assign a token if the visit has none: for pack visits use the pack's `token_no` from `arrival_log.csv`; otherwise the next number for that OPD date.
  - `call_next(db, room, role, cfg)`: the first queue item in priority order that is waiting (not called/seen) → `apply_action(..., "call", reason=room)`; set `tokens.room`, `called_at`; publish `tokens.called`. Returns the item and token.
- Endpoints: `POST /api/tokens/call-next {room, role}`, `POST /api/tokens/{visit_id}/seen {role}` (action `seen`), `GET /api/display` → `{now_calling: [{token, room, called_at}], next_tokens: [int], waiting: int, typical_wait_min, updated_at}`. The display shows tokens only, never complaints or levels.

Web
- Queue page: "Call next → Room 1 / Room 2" buttons above the lanes, and "Seen" on called rows. Token number shown on every row (`components/slots/queue-row/l2-token.tsx`).
- `pages/Display.tsx` (full screen, outside the app layout): big "Now calling: Token 47 → Room 2" in English, Telugu and Hindi, rotating every `rotate_languages_s`; the next tokens as a row; "Emergency patients are seen first. If you feel worse, tell the nurse now." in all three languages; clock; updates from `useFeed` plus a 5-second poll fallback. Dark, high contrast, readable at 5 m. Optional chime and `speechSynthesis` announcement (`announce: true`), English always, Hindi/Telugu when the browser has a voice.

Tests: token assignment from the pack and for live visits; call-next takes an L2 over an earlier L4; seen removes from the queue; display payload has no clinical fields.

---

## F12. Browser speech-to-text fallback (T2)

Already there: `VoiceButton.tsx` records audio and sends it to Whisper through the optional LLM layer; it hides itself when the layer is off.

- `components/slots/intake/l2-browser-voice.tsx`: when the Whisper button is hidden and `window.SpeechRecognition || window.webkitSpeechRecognition` exists, show "Dictate (browser)". Language from the UI: `en-IN`, `hi-IN`, `te-IN`. Interim text shown greyed; final text appended to the complaint for the nurse to edit. Hidden when offline (`useOnline`).
- Tooltip states that Chrome sends the audio to its online speech service; use synthetic speech only in the demo.
- `config/features/voice.yaml`: `enabled: true`, `max_seconds: 45`.

## F17. Doctor view (T3)

- `pages/Doctor.tsx`: pick a room (from `tokens.yaml`). Shows:
  - the current patient (called to this room, not seen): token, level, waited, handover summary from L1's `GET /api/queue/{id}/handover` (if the endpoint is not merged yet, show the stored result's reasons), rule hits, vitals, visit notes (F33);
  - buttons: "Call next" (F6 endpoint), "Seen", "Not present" (F31), "Refer" (F32), "Request re-check" (F33), and the existing override (doctor can de-escalate with a reason);
  - consult note: free text plus the F49 template later; saved as `feature_records(kind=consult_note)`; audited without the note text (audit reason "consult note saved, 214 chars");
  - "My patients today" list with consult start/end and measured consult minutes (call → seen).
- `config/features/doctor.yaml`: `roster: [{room: "Room 1", name: "Doctor A"}, {room: "Room 2", name: "Doctor B"}]`, `breaks: []` (simulated; shown with `SimulatedTag`).
- Endpoints in `api/doctor.py`: `GET /api/doctor/{room}/current`, `GET /api/doctor/{room}/today`, `POST /api/doctor/{visit_id}/note`.

## F16. Self-registration kiosk (T3)

The kiosk never triages and never shows a level. It collects what the patient can say, so the nurse can spend the 30-second triage window on vitals.

- `GET /api/kiosk/options` builds the choices from `config/intake_form.yaml` (the paper-form config already has problem items with English, Telugu and Hindi labels and the phrases the pipeline reads) plus age/sex/arrival choices.
- `config/features/kiosk.yaml`: `urgent_items: [chest_pain, breathing, fits, bleeding_pregnancy, snake_bite, poison, unconscious, weakness_one_side]` (ids from `intake_form.yaml`; check the real ids), `draft_ttl_min: 120`, `idle_reset_s: 60`.
- `POST /api/kiosk/drafts` → `{code: "K-17"}` stored as `feature_records(kind=kiosk_draft)`; `GET /api/kiosk/drafts?status=open`; `POST /api/kiosk/drafts/{id}/consume`.
- If any urgent item is picked: the kiosk shows a full-screen "Go to the nurse desk now" in the chosen language and publishes `kiosk.urgent`; `components/slots/overlay/l2-kiosk-urgent.tsx` shows a banner on staff screens.
- `pages/Kiosk.tsx` (full screen): language first (తెలుగు / हिन्दी / English, large buttons), then age (big number pad), sex, who is speaking (self/family), problem chips with icons, optional typed or dictated "anything else", consent line (F43), then the draft code in huge type with "Please wait. A nurse will check your pulse and BP." Resets after `idle_reset_s`.
- Nurse side: `components/slots/intake/l2-kiosk.tsx` "Kiosk drafts (3)" → pick one → `load(values)` into the form (vitals empty) → the nurse triages as normal.

## F18. Sign-in with roles, session timeout (T3)

Today the role is a client-side toggle and the server trusts the `role` sent in the body (`ActionRequest` says so). F18 makes it real, behind a switch so demos and tests keep working.

- `AUTH_ENABLED=false` by default (env or `config/features/auth.yaml`). PINs come from `backend/.env`: `NURSE_PIN`, `DOCTOR_PIN`, `ADMIN_PIN` (compare with `hmac.compare_digest`; never log them). `idle_timeout_min: 15`, `lockout: {failures: 5, window_min: 5, lock_min: 5}`.
- `POST /api/auth/login {name, role, pin}` → `{token, role, name, expires_at}`; `POST /api/auth/logout`; `GET /api/auth/me`. Tokens in memory (a restart signs everyone out; say so). Login, logout, timeout and lockout are audited.
- Middleware (registered with `events.add_middleware`): when enabled, every non-GET `/api/*` call except login needs `Authorization: Bearer`; `api/deps.py` takes the actor role from the session, and a body `role` that disagrees gets 403. Admin can read everything and cannot act on the queue.
- Web: `pages/Login.tsx` (full screen); `api/client.ts` adds the header; `AppLayout` shows the signed-in name and role instead of the role toggle when auth is on, and a "Session ends in 2 min" warning (`components/slots/overlay/l2-session.tsx`).

---

## F30. Patient status page with QR, directions, feedback (T4)

- `pages/Status.tsx` at `/status/:token` (full screen, no sign-in, mobile-first): token, "about 14 people ahead", expected wait (F4 band), "Now calling" for the rooms, the department the patient will most likely be sent to after the first consult (only when the nurse accepted the triage; never the level), directions from `config/features/status.yaml` (simulated room and floor numbers per department), language switch, and after `seen` a three-question feedback form (smileys, optional comment, "complaint" checkbox) stored as `feature_records(kind=feedback)`.
- QR: add the `qrcode` npm package; the printed token (F50) and the display page show a QR to `/status/<token>`. The URL host comes from `VITE_PUBLIC_URL` (the laptop's LAN address in the demo).
- `GET /api/status/{token}?date=` returns only non-clinical fields. `GET /api/status/feedback/summary` feeds L3's ops page.

## F31. Missed token, recall, room balancing (T4)

- "Not present" on a called patient: `tokens.missed_count += 1`, status back to waiting but skipped by call-next for `recall_after_min` (YAML, 10), display shows "Token 47 missed, please come to the desk". After `max_missed` (3) → `seen` with reason "left without being seen"; counted as abandonment (L3 reads it).
- "Move to Room 2" on a called patient (reassignment, audited).
- Call-next suggestion: highlight the room idle longest or with the fewest consults in the last hour.

## F32. Internal referral board (T4)

- `POST /api/referrals {visit_id, to_department, urgency, reason}`; the note is prefilled from L1's handover summary plus "Reason for referral". Stored as `feature_records(kind=referral)` with status `sent → acknowledged → completed | rejected(reason)`, each change audited and published (`referrals.updated`).
- `pages/Referrals.tsx`: a board per department (13 departments from `departments.csv`), filter by department, "not acknowledged after N min" highlight (`config/features/referrals.yaml: ack_warn_min: 15`), and a transfer checklist (identity checked, handover given, escort arranged) that must be ticked before "Patient sent".
- In a demo, the receiving department is a teammate clicking; label simulated.

## F33. Staff tasks and visit notes (T4)

- Tasks: `{visit_id, type: recheck|bring_report|escort|other, to_role, due_min, note}` as `feature_records(kind=task)`; `pages/Tasks.tsx` inbox per role with due/overdue, done (audited); overlay count of overdue tasks. The doctor's "Request re-check" creates a `recheck` task for nurses.
- Visit notes: a short message thread per visit (`kind=visit_note`), shown on the console result card (`components/slots/result/l2-notes.tsx`) and the doctor view, live via the feed.

## F34. Wait model v2, accuracy monitoring, delay reasons (T4)

- `tools/wait_model.py`: build training snapshots by simulating the training-period days (3–22 Aug) with the pipeline's levels and the pack's consult minutes; features per waiting patient at each arrival event: count ahead by level, own level, minutes since opening, weekday, Sunday/holiday flag, doctors, arrivals in the last 30 min; target: simulated wait. Train LightGBM quantile models (alpha 0.1, 0.5, 0.9). Evaluate on 23–29 Aug against F4's formula: MAE and p10–p90 coverage per level. Save to `models/wait_model.joblib` (gitignored) and the metrics to `backend/reports/wait_model.json`. If v2 doesn't beat v1 on MAE, keep v1 as default and say so.
- Live accuracy: on `call`, store predicted-at-triage vs actual wait (`kind=wait_check`); the queue page shows live MAE by level.
- Delay reasons on the result card and status page: "3 emergencies arrived ahead of you", "busier than a usual Monday at 10:00" (from L3's forecast if present), "Room 2 on break (simulated)".

---

## T5 packs

- F42 Large text and accessibility: a "Large text" toggle (root font 120%) in the header; check every new page for labels, focus order and contrast; the display and kiosk use `speechSynthesis` for announcements and prompts (English always; Hindi/Telugu when a voice exists).
- F43 Consent, access log, masking: a consent tick on kiosk and console ("Patient agreed to digital triage support"), stored and audited; with auth on, GETs of slip, handover and record are logged as `view` audit entries by the middleware; display, status and feedback never show complaints; 5 wrong PINs lock the role for 5 minutes and raise an admin banner.
- F47 Kiosk FAQ: `config/features/faq.yaml` with offline Q&A in en/hi/te: OPD hours (08:00–14:00 Monday–Saturday; 08:00–11:00 Sundays and Independence Day, from the pack README), how tokens work, what to do if you feel worse, where each department is (simulated). A "Questions" button on the kiosk.
- F49 Consult note template: SOAP-style fields (complaint, findings, plan, follow-up) prefilled from the handover; required fields checked before "Seen"; "Identity checked (token and age)" and "Handover read" ticks, audited.
- F50 Thermal token: `/status/:token?print=1` lays out a 58 mm slip (token in large type, time, QR, the three-language "you will be called" line) with print CSS; a "Print token" button after triage.

---

## L2 progress log and demo

Append to `docs/progress/feature-l2.md` after every phase. In the last phase, add an L2 section to `docs/demo-script.md` (display on a second screen, call next, kiosk, doctor view).
