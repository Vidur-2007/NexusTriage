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
