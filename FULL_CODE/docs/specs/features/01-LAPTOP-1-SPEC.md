# Laptop 1 spec: scaffold, emergency coordination, clinical input safety

Read `00-OVERALL-SPEC.md` first. L1 builds the scaffold (overall spec Section 4), then these packs:

| Tier | Packs |
|---|---|
| T1 | F1 alerts · F2 handover · F3 emergency board and timeline |
| T2/T3 | F10 input quality, OOD, contradictions · F13 follow-up questions · F22 duplicates |
| T4 | F25 reference panel · F26 structured complaint · F27 risk badges and paediatric mode · F28 visit history and deterioration · F29 offline fallback · F40 ambulance pre-alert |
| T5 | F44 FHIR export · F46 allergy and medicine checks · F48 prescription photo |

Backend code for L1 features goes in `backend/nexus/features/l1/<feature>.py` (logic, one public function per module) and `backend/nexus/api/<router>.py` (HTTP). Web code goes in `web/src/pages/<Page>.tsx`, `web/src/components/slots/<slot>/l1-<feature>.tsx`, `web/src/api/features/l1-<feature>.ts`, `web/src/i18n/features/l1-<feature>.json`, `web/src/mocks/features/l1-<feature>.ts`. L1 also owns the console (`pages/Console.tsx`, `pages/console/**`).

---

## F1. Emergency alert, acknowledgement, escalation timer (T1)

Problem: a Level 1/2 result today only changes a colour on the nurse's screen. Nothing makes sure somebody acted.

Already there: the level, `overdue` flag and the WebSocket queue stream.

Backend
- `config/features/alerts.yaml`:
  ```yaml
  # Owner: L1. Team-chosen timings (not from the primer); shown as such in the UI.
  enabled: true
  severities: {"1": critical, "2": high, "ABSTAIN": nurse}
  ack_timeout_s: {critical: 30, high: 120, nurse: 180}   # queue-clock seconds before escalation
  escalate_to: {critical: "doctor on duty", high: "doctor on duty", nurse: "senior nurse"}
  check_every_s: 2
  replay_auto_ack: {enabled: true, delay_s: [20, 150], seed: 7}  # simulated responder during replays
  ```
- `features/l1/alerts.py`: `raise_alert(db, result, now)`, `ack_alert(db, alert_id, role, now)`, `escalate_due(db, cfg, now)`, `alert_stats(db, since)`.
- On `on_triaged`: if the level is 1, 2 or ABSTAIN and there is no open alert for the visit, insert an `alerts` row (`status=open`, `raised_at=queue clock now`) and publish `{"type": "alerts.raised", "alert": …}`. A re-triage that makes the case more urgent raises a new alert; one that keeps it does not.
- On `on_startup`: a background asyncio task every `check_every_s` escalates open alerts past `ack_timeout_s` (`status=escalated`, `escalated_at`), publishes `alerts.escalated`, writes an audit entry `alert_escalate`. During a replay (`clock.replaying`) it also auto-acknowledges after a random delay drawn from `replay_auto_ack.delay_s` in queue time, with `simulated=True` and `acked_role="simulated"`.
- On `on_action` with escalate/override to 1/2 also raises; `seen` closes any open alert (`status=closed`).
- Endpoints (`api/alerts.py`): `GET /api/alerts?status=open|all` (newest first), `POST /api/alerts/{id}/ack` `{role}` → audited `alert_ack`, `GET /api/alerts/stats` → `{n, n_acked, n_escalated, ack_median_s, ack_p90_s, by_severity, simulated_share}` with real and simulated counted separately.
- Use the queue clock (`deps.now`) everywhere so replays at 60× behave like the replayed day.

Web
- `components/slots/overlay/l1-alerts.tsx`: listens with `useFeed`. Open alerts stack at the top right on every in-app page: level colour, visit id, flags, a countdown to escalation, "Acknowledge" (sends the current role). Escalated alerts turn into a full-width red bar with "Escalated to doctor on duty" until acknowledged. A short beep (Web Audio, no file) for critical; a mute toggle. Respect reduced motion.
- `components/slots/result/l1-alert.tsx`: on the console result card, the alert's state (open, acknowledged after N s by nurse, escalated).
- Simulated acknowledgements show `SimulatedTag`.

Tests: raise on L2, no duplicate on refresh, escalation after timeout with a fake clock, ack audited, stats split real/simulated, replay auto-ack marked simulated. Vitest: overlay renders an alert from a mocked feed event and the ack button posts.

Demo line: "Level 2 at 10:42. The alert is on every screen. Nobody acknowledged in 120 s, so it escalated to the doctor; the doctor acknowledged at 2 min 31 s. Median time to acknowledge today: 48 s."

## F2. Doctor handover summary (T1)

Backend
- `config/features/handover.yaml`: `max_complaint_chars: 160`, `include_similar_cases: false`.
- `features/l1/handover.py`: `handover_summary(record, result, item, actions) -> Handover {text, lines: list[str], generated_at}`. Pure template, offline, no LLM. Lines in order:
  1. `66 M, brought by family, waiting 12 min (token 47)` (token if F6 is present; read the `tokens` table, ignore if empty).
  2. `C/O: "<original complaint, trimmed>" (Hinglish)`.
  3. `Red flags: RF_CHEST_PAIN_CARDIAC (phrase "pasina")` or `Red flags: none`.
  4. `Vitals: BP 160/104, HR 88, T 36.9 °C, SpO2 97%` with cleaning notes in brackets (`102.7 read as °F → 39.3 °C`) and `missing` where missing.
  5. `Rules fired: B.SPO2_LT_92 (Primer 3B) …` or `No escalation rule fired`.
  6. `Suggested: Level 2, Emergency/Casualty (High confidence, 5 of 5 models)`; if staff changed it, `Now: Level 1 after nurse escalation ("looks worse")`.
  7. `Known: diabetes, hypertension · Meds: glimepiride, amlodipine` from the record.
- `GET /api/queue/{visit_id}/handover` → `Handover`. Register a slip section (order 50) that prints the summary box.

Web
- `components/slots/result/l1-handover.tsx`: collapsible "Handover" block with the lines and a "Copy" button (clipboard). The doctor view (L2 F17) calls the same endpoint.

Tests: snapshot of the lines for the chest-pain demo case and the ABSTAIN case; Fahrenheit note shown; escaping on the slip.

## F3. Emergency board, case timeline and replay (T1)

Problem: the judges need to see the time saved for one emergency, end to end.

Backend
- `features/l1/emergency.py`:
  - `emergency_cases(db, day)`: visits of that queue day whose triaged or current level is 1 or 2.
  - `case_timeline(db, visit_id, cfg)`: ordered events from `audit_log`, `alerts`, `tokens` and `actions`: arrived (arrival_ts), triaged, alert raised, acknowledged (who, after how long), escalated, called (room), seen. Each event `{ts, kind, label, minutes_from_arrival, simulated}`.
  - `fcfs_comparison(visit_id, cfg)`: for pack visits, the FCFS start comes from `arrival_log.fcfs_consult_start_ts` (real pack data). The Nexus start is the simulated start for that visit from `nexus.sim.simulate(..., policy="nexus")` for that day (reuse `api/sim.py`'s cache by calling its function; read-only). Returns `{fcfs_start, nexus_start_simulated, minutes_saved}`. For live visits not in the pack: `null` with the reason.
- Endpoints (`api/emergency.py`): `GET /api/emergency/cases?date=`, `GET /api/emergency/{visit_id}/timeline`.
- `config/features/emergency.yaml`: `levels: ["1", "2"]`, `show_abstain: true`.

Web: `pages/Emergencies.tsx` (+ `pages/emergencies/`)
- Left: emergency board for today (or the replayed day): level, waited, alert state, called/seen, filter "not yet seen". Live via `useFeed`.
- Right: selected case timeline as a vertical step list with times and gaps; "Replay" animates the steps at 10× (motion, reduced-motion aware). A highlighted card: "Seen 37 min earlier than first-come-first-served (FCFS time from the pack; Nexus time simulated, 2 doctors)".
- A "Journey" link from any queue row and the console result card opens this page on that visit (works for non-emergencies too: catalogue 497).

Tests: timeline ordering; minutes saved for a known pack visit against a hand-computed value from `arrival_log.csv`; null comparison for a live visit.

---

## F10. Input quality score, out-of-distribution warning, contradiction checker (T2, includes F14)

Already there: vital states (ok/recovered/implausible/missing), `usable_count`, the gate, `is_junk`, language detection, `similar_cases` with cosine similarity from the fitted char TF-IDF.

Backend
- `config/features/quality.yaml`: weights for the score (vitals usable of 4, implausible readings, junk/empty complaint, complaint shorter than 3 words, unknown language, OOD), bands (`good ≥ 80`, `check 50–79`, `poor < 50`), `ood_similarity_threshold` (filled by the tool below), and declarative contradiction rules:
  ```yaml
  contradictions:
    - {id: C.PREG_MALE, when: {sex: M, pregnant: Y}, say: "Pregnant marked for a male patient"}
    - {id: C.PREG_AGE, when: {pregnant: Y, age_outside: [10, 55]}, say: "Pregnant marked at age {age}"}
    - {id: C.MONTHS_AGE, when: {age_months_set: true, age_years_min: 2}, say: "Age in months given for a child aged {age_years}"}
    - {id: C.BP_ORDER, when: {diastolic_ge_systolic: true}, say: "Diastolic {dia} is not below systolic {sys}"}
    - {id: C.FEVER_NO_TEMP, when: {fever_in_text: true, temp_below: 37.5}, say: "Complaint says fever but recorded temperature is {temp} °C (antipyretic taken? re-measure)"}
    - {id: C.UNCONSCIOUS_WALK, when: {level1_sign: unresponsive, arrival_mode: walk-in}, say: "Complaint says unresponsive but the patient walked in"}
    - {id: C.CHILD_WORDS_ADULT, when: {child_words: true, age_years_min: 16}, say: "Complaint reads like a child's (baby/bachcha) but age is {age_years}"}
  ```
  `fever_in_text` uses `result.text.fever_days is not None` or a fever lexicon hit; child words come from a small list in this YAML.
- `tools/quality_reference.py`: runs the pipeline over the holdout split (23–29 Aug), records the top-1 similar-case similarity per row and writes `backend/reports/quality_reference.json` with percentiles; `ood_similarity_threshold` = the 1st percentile. Report how many holdout rows fall below it (should be about 1%).
- `features/l1/quality.py`: `assess_quality(record, result, cfg) -> QualityReport {score, band, items: [{code, severity, message}], contradictions, ood: {similarity, threshold, unusual}}`. It never changes a level. If the band is `poor` and the level is 3–5, add the item "Check the form before accepting: a low-quality form can hide an emergency".
- `GET /api/quality/{visit_id}` (stored record + result).

Web: `components/slots/result/l1-quality.tsx`: a quality chip (score and band) on the result card; click to expand the list; contradictions in amber with the field highlighted in the form when possible (use `load(values, { check: [...] })`).

Tests: each contradiction rule fires and does not fire; OOD flag on gibberish text; score bands.

## F13. Adaptive follow-up questions, then re-triage (T3)

Already there: `POST /api/whatif` re-triages a changed record without queueing.

Backend
- `config/features/followup.yaml`: a question bank. Each question: `id`, `when` (any of: `complaint_category`, `candidate_flag` (weak hits kept as features, never emitted alone), `fever_days_missing_with_fever`, `age_below`, `level_in`), `text` in en/hi/te, `options` each with en/hi/te labels and an `append` phrase (English or Hinglish that the lexicon reads) or a field change. Max 3 questions per visit. Starter set: chest pain details (sweating, pain to arm/jaw, breathless), fever duration and bleeding gums/rash (dengue warning), child under 5 with diarrhoea (drinking, passing urine, very sleepy), headache (sudden worst ever, neck stiffness), pregnancy (bleeding, baby movements, headache with blurred vision), injury (how it happened: fall from height, road accident), bite (snake, dog, scorpion).
- Phase check: run every `append` phrase through `nexus.text` and confirm the intended flag fires (chest pain + sweating → RF_CHEST_PAIN_CARDIAC; fever 4 days + gum bleeding → RF_DENGUE_WARNING, etc.). If one doesn't, change the phrase in the YAML, not the lexicon.
- `features/l1/followup.py`: `pick_questions(result, record, cfg)`, `apply_answers(record, answers, cfg) -> IntakeRecord`.
- `POST /api/followup/questions {visit_id}` → questions; `POST /api/followup/preview {visit_id, answers}` → `{before: TriageResult, after: TriageResult, changed: bool, summary}` via the what-if path (nothing queued).
- Using the new result is a normal `POST /api/triage` with the same `visit_id` (the scaffold's re-triage rule keeps the more urgent level), `source=followup`, audited.

Web: `components/slots/result/l1-followup.tsx`: "Ask 2 quick questions" button on the result card when questions exist → a dialog with large tap targets in the screen language → preview "Level 3 → Level 2: RF_DENGUE_WARNING" → "Use updated triage" or "Keep". Works on mocks.

## F22. Duplicate-registration detection (T3)

The pack has no patient identity, so this is a heuristic and is labelled as such.

- `config/features/duplicates.yaml`: `window_min: 120`, `age_tolerance: 1`, `min_text_similarity: 0.75`, `require_same_sex: true`.
- `features/l1/duplicates.py`: on `on_triaged`, compare with that day's `intake_records` inside the window: same sex, age within tolerance, `difflib.SequenceMatcher` ratio of normalised complaints ≥ threshold. A match stores a `feature_records` row (`kind=duplicate`, payload: both ids, score, reasons) and publishes `duplicates.suspected`.
- `GET /api/duplicates?status=open`, `POST /api/duplicates/{id}` `{decision: same_patient|different, role}` (audited). "Same patient" keeps the more urgent of the two visits in the queue and marks the other `seen` with reason "duplicate of …".
- Web: `components/slots/queue-row/l1-duplicate.tsx` badge "Possible duplicate of OPD-…" with the two decisions; console `DemoMenu` gets "Inject duplicate (simulated)" that re-submits the last case with small spelling changes.

---

## F25. Primer and red-flag reference panel (T4)

- `GET /api/reference/primer` → sections `[{number, title, markdown}]` parsed from `data/triage_primer.md` (reuse the parser in `llm/qa.py`; read-only, offline). `GET /api/reference/red-flags` → `red_flag_codes.csv` rows. `GET /api/reference/departments` → `departments.csv`.
- `pages/Reference.tsx`: searchable primer sections and red-flag definitions, with en/hi/te glossary hints for common terms (from `config/features/reference.yaml`, proofread later).
- Every rule hit's "Primer 3B" label in the console and slip becomes a link to `/reference#3B`; every flag pill opens its definition.

## F26. Structured complaint view, alternative departments, "possible" flags (T4)

- `features/l1/structure.py`: from `TextAnalysis` build `{symptoms: [{phrase, span, flag?}], duration, severity_words, negated, parts}`. `parts` splits multi-complaint text on commas, "and", "aur", "mariyu", "+". Severity words list in `config/features/reference.yaml` (`bahut`, `tez`, `thoda`, `severe`, `chala`…).
- `GET /api/quality/{visit_id}/structure` in `api/quality.py`.
- Result-card slot `l1-structure.tsx`: chips per symptom (red if it raised a flag), duration, severity, negated items struck through; "Other possible departments": the top 3 of `model.dept_probs` with probabilities; "Possible, not confirmed": `candidate_flags` shown greyed with "ask the patient".

## F27. Risk badges, paediatric mode, pregnancy prompts (T4)

- Badges from `ContextFlags` and the record: infant < 3 months, child < 5, elderly ≥ 65 (threshold in YAML), pregnant, postpartum, diabetic on insulin/sulfonylurea, on chemotherapy, ambulance-referred. Result-card slot.
- Paediatric mode: when age < 12, the intake form shows the age-specific vital ranges from `config/vitals.yaml` beside each field, hides the BP pair behind "BP measured?" for under-5s, and labels the complaint box "Parent's words". Pure UI, no pipeline change.
- Pregnancy prompts: when pregnant = Y, show a checklist prompt (headache, blurred vision, bleeding, reduced baby movement, BP ≥ 140/90) that appends phrases like F13. Prompts only.
- Vital risk visual (catalogue 100): a zone bar under each vital chip (green/amber/red bands from `vitals.yaml` and `rules.yaml` thresholds, read-only).

## F28. Visit history, vitals trend, deterioration check (T4)

- `GET /api/visits/{visit_id}/history` (in `api/emergency.py`; no new router files after the scaffold) from `triage_history`: each triage with time, source, level, vitals.
- `features/l1/deterioration.py`: compares the latest vitals with the first: SpO2 drop ≥ 3, pulse rise ≥ 20, systolic drop ≥ 20, new fever, new red flag (thresholds in YAML). Returns findings; the result-card slot shows "Worse since 10:12: SpO2 96 → 91" and a sparkline per vital; it suggests escalation (one click, audited, uses the existing escalate action).

## F29. Offline fallback triage, outbox, autosave (T4)

- `web/src/lib/offline/`: cache `GET /api/rules` and `GET /api/config` (thresholds) in IndexedDB while online.
- When `/api/triage` fails because the server is unreachable: run a TypeScript port of the hard vital thresholds (rule floor only; never the models) and show "Server offline: rule check only. Level at least N. Full triage when back online." Save the form to an IndexedDB outbox; on reconnect, submit in order and toast the results. Show the outbox count in the offline banner.
- Form autosave: every change saved to localStorage; "Restore unsaved form?" on load.
- Tests: the TS rule port agrees with `POST /api/rules/test` on the fixture cases in `mocks/fixtures/rules_test.json`.

## F40. Ambulance pre-alert (T4)

- Endpoints in `api/prealert.py`: `POST/GET /api/prealerts`, `POST /api/prealerts/{id}/arrived`.
- `pages/Prealert.tsx`: a short form for the ambulance crew or the phone desk (ETA minutes, age, sex, what happened, vitals if known). Stored as `feature_records(kind=prealert)`, publishes `prealert.created`; an overlay banner "Ambulance in 8 min: 45 M, road accident" counts down. On arrival, "Start triage" opens the console with the pre-alert loaded (arrival mode `ambulance-referred`). Labelled simulated in demos.

## F44. FHIR R4 export (T5)

- `GET /api/visits/{visit_id}/fhir` (in `api/interop.py`) → a FHIR R4 `Bundle` (type `collection`) built by hand (no new dependency): an anonymous `Patient` (gender, age as an extension), an `Encounter` (class AMB, arrival time), `Observation`s for vitals with LOINC codes (8480-6 systolic, 8462-4 diastolic, 8867-4 heart rate, 8310-5 body temperature, 59408-5 SpO2 by pulse oximetry) and units in UCUM, an `Observation` for the triage level, and a `Flag` per red flag (code text = RF code). A "Download FHIR JSON" button on the result card. Say clearly in the UI: export file only, no exchange with any server. Validate the JSON shape in tests (resourceType fields, references resolve inside the bundle).

## F46. Allergy and medicine checks (T5)

- Allergy is not in `IntakeRecord`, so it is an extra field stored in `feature_records(kind=intake_extra)` and never sent to the models. Console: optional "Allergies" field.
- `config/features/meds.yaml`: a small class dictionary (penicillins: amoxicillin, ampicillin, …; sulfonylureas: glimepiride, gliclazide, glibenclamide; NSAIDs; ACE inhibitors…), brand spellings from the lexicon's medication vocabulary where present.
- Endpoints in `api/quality.py`: `PUT /api/visits/{visit_id}/allergies`, `GET /api/quality/{visit_id}/meds`.
- Highlights: an allergy that matches a current medicine's class; two medicines of the same class. Wording: "Check with the doctor". No interaction database (roadmap).

## F48. Medicines from a prescription photo (T5, LLM layer on only)

- Reuse `llm/vision.py` and the scan dialog pattern: a "Read prescription" button that sends a photo and fills `current_medications` as a draft for the nurse to check. Hidden when the LLM layer is off. Synthetic or blank prescriptions only in demos.

---

## L1 progress log and demo

Append to `docs/progress/feature-l1.md` after every phase. In the last phase, put the L1 steps into `docs/demo-script.md` (L1 owns that file's order).
