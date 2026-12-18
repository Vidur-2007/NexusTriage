# Nexus Triage v2: feature build, overall spec

Hackathon days: 18–19 Dec 2026. Three laptops, three Claude Code accounts, one repo (`github.com/Vidur-2007/NexusTriage`, branch `main`).
This file is the shared contract. Each laptop also has its own spec (`01-LAPTOP-1-SPEC.md`, `02-…`, `03-…`) and a prompt file (`PROMPTS-LAPTOP-N.md`).

The goal is as many working, demoable features as the time allows, built so that any tier can be dropped without breaking what is already on `main`. Every feature supports the nurse and the doctor; none of them changes a triage level on its own except through the existing pipeline and the existing override policy.

## 1. Where the repo is today (read on 18 Dec, local clone on `main`)

Already built and working, so nobody rebuilds these:

- Pipeline: vitals cleaning (units, implausible values, `escalate_on_doubt`), assessability gate, multilingual text reader (English, Hinglish, Devanagari, Telugu/Tamil/Bengali/Marathi in Latin script, negation, duration, context flags), hard rule floor, 5-model ensemble, expected-cost decision with ABSTAIN, explanation (rule trace, lexicon spans, SHAP, counterfactuals, similar cases, conformal set, model votes).
- API (`backend/nexus/api/`): triage, what-if, batch, rules + rules test, metrics, demo cases, live queue with WebSocket (`/api/queue/stream`), replay of one pack day into the live queue (30/60/120×), FCFS vs Nexus simulation, printable slip, config, hash-chained audit log, optional LLM layer (translate reasons, primer Q&A, Whisper voice), paper-form scan (`/api/intake-form/*`).
- DB (`backend/nexus/db/`): `queue_items`, `actions`, `audit_log`, `triage_results`. Queue actions: accept, escalate, override, remeasure. Override policy: anyone escalates; only `doctor` with a reason de-escalates.
- Web (`web/src/`): Landing (3D), Console (intake form, result card, actions, what-if, voice button, scan button, demo strip), Queue (lanes, replay controls, SimPanel with FCFS/Nexus timeline), Safety, Rules, Lab, Model card, Batch, Audit. Role switch (nurse/doctor) is a client-side toggle. i18n en/hi/te. MSW mocks. Offline banner, PWA.
- Holdout score 0.9387, emergency recall 0.958 (17 Dec review).

Roughly 60 of the 500 catalogue items are covered by that. Appendix A maps all 500.

## 2. What we build: feature packs and tiers

A pack is one shippable feature (backend + frontend + tests), sized for 45–120 minutes of Claude Code time. Packs are numbered F1–F51. F1–F24 are the shortlist the coordinator posted; F25–F51 come from the 500-item catalogue. Tiers say what lands first; drop from the bottom when time runs out.

| Tier | Meaning | Packs |
|---|---|---|
| T1 | The end-to-end emergency story. Must be on `main` before anything else is merged. | F1 F2 F3 (L1) · F4 F5 F6 (L2) |
| T2 | Strong extras that use the pack data | F7 F8 F9 (L3) · F10 (+F14) (L1) · F12 (L2) · F11 already built |
| T3 | Workflow and analytics | F13 F22 (L1) · F16 F17 F18 (L2) · F15 F19 F20 F21 F23 F24 (L3) |
| T4 | High-value catalogue features | F25–F29 F40 (L1) · F30–F34 (L2) · F35–F39 (L3) |
| T5 | Polish; drop first | F44 F46 F48 (L1) · F42 F43 F47 F49 F50 (L2) · F45 F51 (L3) |

Full list, owner laptop and catalogue numbers:

| Pack | Name | Laptop | Tier | Catalogue items |
|---|---|---|---|---|
| F1 | Emergency alert, acknowledgement, escalation timer | L1 | T1 | 122–127, 132, 139, 429 |
| F2 | Doctor handover summary (template, offline) | L1 | T1 | 131, 167, 415, 40 |
| F3 | Emergency board, case timeline and replay, minutes saved vs FCFS | L1 | T1 | 121, 124, 128, 129, 137, 424, 496, 497 |
| F4 | Predicted wait per patient (console, queue, slip) | L2 | T1 | 107, 245, 246, 256 |
| F5 | Reassessment reminders and re-check flow | L2 | T1 | 53, 93, 133, 421, 423, 425, 430 |
| F6 | Tokens, "call next", waiting-area display (en/te/hi) | L2 | T1 | 64, 106, 114, 115, 181, 184, 199, 459 |
| F7 | Staffing what-if (1–5 doctors) on the simulator | L3 | T2 | 240, 465, 224 |
| F8 | OPD operations dashboard | L3 | T2 | 201–206, 214, 217, 155 |
| F9 | Department load and overload alerts | L3 | T2 | 110, 142, 145, 152 |
| F10 | Input quality score, out-of-distribution warning, contradiction checker (F14) | L1 | T2 | 19, 48–50, 78, 96, 99, 301–312, 390 |
| F11 | Paper-form scan | done | T2 | 481, 486 (already in the clone; finish with `paper-form-scan/PROMPTS-PAPER-FORM-SCAN.md`) |
| F12 | Browser speech-to-text fallback for the complaint | L2 | T2 | 71, 72, 482 |
| F13 | Adaptive follow-up questions, then re-triage | L1 | T3 | 484, 485, 483 |
| F15 | Nurse-vs-AI disagreement dashboard | L3 | T3 | 57–59, 392 |
| F16 | Self-registration kiosk (large text, te/hi/en) | L2 | T3 | 443–445, 447, 75, 76, 187, 454 |
| F17 | Doctor view: room, call next, current patient, consult note, mark seen | L2 | T3 | 105, 164, 170, 177 |
| F18 | Login with roles (nurse/doctor/admin), session timeout, audited | L2 | T3 | 161–163, 341, 343, 353, 354 |
| F19 | Natural-language analytics (optional LLM, fixed query templates) | L3 | T3 | 494, 495 |
| F20 | Fever, dengue and monsoon-complaint trends with spike alert | L3 | T3 | 324–327, 335 |
| F21 | Daily OPD briefing, printable | L3 | T3 | 214, 493, 498 |
| F22 | Duplicate-registration detection (heuristic) | L1 | T3 | 77, 303, 274 |
| F23 | Full-day side-by-side replay, FCFS vs Nexus | L3 | T3 | 120, 260, 470, 219 |
| F24 | Model monitoring: input drift and abstain rate vs holdout | L3 | T3 | 319, 320, 396 |
| F25 | Primer and red-flag reference panel | L1 | T4 | 54, 401–403, 419 |
| F26 | Structured complaint view, alternative departments, "possible" flags | L1 | T4 | 34–36, 39, 51, 52, 153, 314 |
| F27 | Risk badges, paediatric mode, pregnancy prompts | L1 | T4 | 11–13, 74, 90, 91, 409, 410 |
| F28 | Visit history, vitals trend, deterioration check | L1 | T4 | 56, 92, 95, 352, 422, 428 |
| F29 | Offline fallback triage (rules only), outbox sync, form autosave | L1 | T4 | 79, 362, 364, 367, 369 |
| F30 | Patient status page with QR, directions, feedback | L2 | T4 | 63, 182, 185, 186, 188, 190–193, 446, 452, 456–458 |
| F31 | Missed token, recall, room reassignment, least-loaded room | L2 | T4 | 111–113, 171, 176, 189 |
| F32 | Internal referral board | L2 | T4 | 146–151, 156–158, 160, 169, 414, 432 |
| F33 | Staff tasks and visit notes (nurse ↔ doctor) | L2 | T4 | 168, 174, 178, 179 |
| F34 | Wait model v2 (quantile ML), accuracy monitoring, delay reasons | L2 | T4 | 241, 244, 252–258 |
| F35 | Digital-twin scenario lab | L3 | T4 | 461–464, 466–480 |
| F36 | Forecasts, remaining capacity, staffing recommendation | L3 | T4 | 119, 221–229, 238, 248–251, 321–323, 328–334, 499 |
| F37 | Data-quality dashboard over the pack | L3 | T4 | 301–310, 313, 318 |
| F38 | Patient-safety board and incident / near-miss reporting | L3 | T4 | 138, 140, 431, 435–440 |
| F39 | System status, backup/restore, retention purge | L3 | T4 | 356–358, 371–375, 380 |
| F40 | Ambulance pre-alert | L1 | T4 | 14, 135 |
| F42 | Large-text mode, accessibility pass, spoken announcements | L2 | T5 | 194–197, 453–455 |
| F43 | Consent capture, data-access log, masking on public screens, failed-PIN alert | L2 | T5 | 346–348, 355, 359 |
| F44 | FHIR R4 export of a visit (file only, no server) | L1 | T5 | 283, 293, 297 |
| F45 | Ops extras: patient-flow Sankey, CSV export, measured triage time, room stats | L3 | T5 | 207–213, 215–216, 218–220 |
| F46 | Allergy field, allergy–medicine conflict, duplicate medicine class | L1 | T5 | 69, 405, 408 |
| F47 | Offline FAQ / helpdesk on the kiosk | L2 | T5 | 450, 451 |
| F48 | Medicines from a prescription photo (LLM layer on only) | L1 | T5 | 487 |
| F49 | Consult note template, completeness, identity and handover confirmation | L2 | T5 | 411, 412, 417, 433, 434 |
| F50 | Thermal-printer token (58 mm) | L2 | T5 | 379 |
| F51 | Visit search and audit filters | L3 | T5 | 117, 180, 273 |

(F14 is folded into F10; F41 into F3.)

## 3. Laptops, branches, merge order

| Laptop | Theme | Branches (in order) |
|---|---|---|
| L1 | Scaffold, emergency coordination, clinical input safety | `feat/scaffold`, `feat/l1-tier1`, `feat/l1-tier23`, `feat/l1-tier4`, `feat/l1-tier5` |
| L2 | Patient flow, front desk, doctor workflow | `feat/l2-tier1`, `feat/l2-tier23`, `feat/l2-tier4`, `feat/l2-tier5` |
| L3 | Operations, analytics, simulation, governance | `feat/l3-tier2`, `feat/l3-tier3`, `feat/l3-tier4`, `feat/l3-tier5` |

Order of events:

1. L1 Phase 0a (5 min): commits the four spec files to `docs/specs/features/` directly on `main` and pushes. L2 and L3 pull, then start.
2. L1 Phase 0b (45–60 min): the scaffold (Section 4) on `feat/scaffold`; PR, checks green, merge. While that runs, L2 and L3 do their Phase 1 steps that only touch new files.
3. After the scaffold merges, every laptop runs `git fetch && git merge origin/main` on its branch.
4. Tier 1: merge `feat/l1-tier1` and `feat/l2-tier1` as each goes green (either order). Tag `v2-tier1`. Run the demo script once on `main`.
5. Then every other tier branch merges when green, any order. After every merge to `main`, the other two laptops run `git merge origin/main` before their next phase.
6. Feature freeze 3 hours before your final evaluation slot: only fixes after that. The judges add requirements on site; keep one laptop free for those when they arrive (L3 can drop T4/T5 first).

PRs: one per tier branch, title prefixed with the laptop (`L2: tier 1 …`). The person merges on GitHub. Claude Code never merges.

## 4. The scaffold (L1, Phase 0b)

Everything that more than one laptop would otherwise edit is created once here. After the scaffold merges, these files are frozen: if a laptop needs a change in one, it asks L1, who makes a small `scaffold:` commit straight to `main`.

### 4.1 Backend

- `config/features/*.yaml`: one file per feature config, loaded by `nexus/config.py` like the `lexicon` and `text` directories (add `"features"` to `_DICT_DIRS` and `features: dict[str, Any]` to `Settings`). Create every file listed in Section 5 with `# Owner: Lx` and `enabled: true`.
- `nexus/db/models.py` gets these tables (new tables only; existing tables are not altered, so the current `nexus.db` keeps working because `create_all` adds missing tables):
  - `intake_records(visit_id PK, record_json TEXT, created_at)`: the full `IntakeRecord` of every triaged visit (today only `TriageResult` is stored, which lacks age, sex, conditions, medications).
  - `triage_history(id PK, visit_id idx, result_json TEXT, created_at, source)`: every triage of a visit, not just the latest (`source`: console, replay, recheck, followup, batch).
  - `alerts(id PK, visit_id idx, level, severity, raised_at, acked_at NULL, acked_role, escalated_at NULL, status, simulated BOOL)`.
  - `tokens(visit_id PK, opd_date idx, token_no, room, called_at NULL, missed_count INT)`.
  - `feature_records(id PK, kind idx, visit_id idx, status, created_at, updated_at, payload_json TEXT)`: one generic table for light features (kiosk drafts, consult notes, referrals, tasks, visit notes, feedback, incidents, pre-alerts, duplicates, consent, timings). Helpers in `nexus/db/records.py`: `add_record`, `get_record`, `list_records(kind, visit_id=None, status=None, since=None)`, `update_record`.
- `nexus/db/queue.py`:
  - `ActionName` adds `"call"` and `"seen"`; `_STATUS` maps them to `"called"` and `"seen"`. Neither changes the level. `list_queue` leaves out `seen` items. `ActionRequest` in `api/schemas.py` mirrors this.
  - Re-triage of a visit already in the queue keeps the more urgent of the new pipeline level and the current level, and says so in the audit reason. A re-check can make a case more urgent but never quietly less urgent; de-escalation stays a doctor override.
- `nexus/api/events.py`: an in-process event bus. `on_triaged(fn)`, `on_action(fn)`, `on_startup(fn)`, `on_shutdown(fn)`, and `emit_triaged(app, record, result, row, source)`, `emit_action(app, row, action, actor)`. `emit_triaged` first saves `intake_records` and `triage_history`, then calls the handlers. A failing handler is logged and never breaks triage. `api/triage.py`, `api/replay.py` and `api/queue.py` call the emitters; the lifespan in `api/__init__.py` runs the startup/shutdown hooks. Feature modules register handlers at import time.
- `events.add_middleware(cls, **kwargs)`: a registry that `create_app` applies (L2's sign-in middleware uses it).
- `GET /api/queue/{visit_id}/record` returns the stored `IntakeRecord` (404 if none).
- Feed events: features publish on the existing `QueueHub` with `{"type": "<feature>.<verb>", ...}`. Existing `upsert`/`remove` events are unchanged.
- Empty package files `nexus/features/__init__.py` and `nexus/features/{l1,l2,l3}/__init__.py` (L2 and L3 may create the same empty files before the scaffold lands; identical adds merge cleanly).
- `nexus/api/slip_extras.py`: `register(order, fn)` where `fn(result, item, request) -> str` returns an HTML fragment (escaped); `slip.py` renders registered sections after "Decision".
- Stub routers, one file each, registered in `api/__init__.py` with an OpenAPI tag: L1 `alerts`, `handover`, `emergency`, `quality`, `followup`, `duplicates`, `reference`, `prealert`, `interop`; L2 `waits`, `tokens`, `doctor`, `kiosk`, `auth`, `status`, `referrals`, `tasks`; L3 `ops`, `trends`, `briefing`, `monitor`, `analytics`, `twin`, `forecast`, `dataquality`, `safetyboard`, `system`. Each stub is `router = APIRouter(tags=[...])` with a module docstring naming the owner.
- `policy.yaml`: `roles: [nurse, doctor, admin]` (admin can sign in and view; it cannot act on the queue).

### 4.2 Web

- `src/api/feed.ts`: `useFeed(handler, types?)` opens a WebSocket to `/queue/stream` and passes every event (all types) to the handler. `ws.ts` ignores event types other than `upsert`/`remove` so feature events never corrupt the queue cache.
- Slot hosts that render every file in a folder (Vite `import.meta.glob(..., { eager: true })`, sorted by an exported `order`):
  - `components/slots/result/*.tsx`, rendered in the console result card, props `{ result: TriageResult }`.
  - `components/slots/queue-row/*.tsx`, rendered at the end of each queue row, props `{ item: QueueItem }`.
  - `components/slots/intake/*.tsx`, rendered in the intake form toolbar, props `{ getValues(): TriageRequest; load(values, opts?) }` (the same `load` the scan feature uses).
  - `components/slots/overlay/*.tsx`, rendered once in `AppLayout` (global banners, alert pop-ups, session timer).
- `components/SimulatedTag.tsx`: a small "Simulated" pill with a tooltip text prop. Every number or control that is not from the pack or from a real click uses it.
- i18n: `src/i18n/features/<feature>.json` with `{ "en": {…}, "hi": {…}, "te": {…} }`, keys prefixed `f.<feature>.`; `i18n/index.ts` merges them (glob) and `MessageKey` accepts `` `f.${string}` ``. Nobody edits `en.json`/`hi.json`/`te.json` after the scaffold.
- MSW: `src/mocks/features/<feature>.ts` exports `handlers`; `mocks/handlers.ts` spreads them (glob).
- Types and hooks per feature in `src/api/features/<feature>.ts`. Nobody edits `api/hooks.ts` or `api/types.ts` after the scaffold, except the scaffold's own changes (`QueueAction` adds `'call' | 'seen'`; `STATUS` in `QueueLanes` adds `called`).
- `router.tsx` gets every new route with a stub page (`export function Component() { … "coming soon" }`):
  - inside `AppLayout`: `/emergencies` `/reference` `/prealert` (L1); `/doctor` `/referrals` `/tasks` (L2); `/ops` `/forecast` `/twin` `/replay-compare` `/monitor` `/safety-board` `/system` (L3).
  - full-screen, outside `AppLayout`: `/display` `/kiosk` `/login` `/status/:token` (L2).
- `layouts/nav.ts`: entries for the new in-app pages, grouped Clinical / Flow / Operations / Governance (add a `group` field; if the sidebar gets crowded, collapse the groups).
- `Console.tsx`: reads `?load=<visit_id>&recheck=1`; loads `GET /api/queue/{id}/record` into the form, keeping `visit_id` and `arrival_ts`; with `recheck=1` the vitals are cleared and ringed so the nurse re-measures.

### 4.3 Docs

- `docs/specs/features/` holds this file and the three laptop specs.
- `docs/progress/feature-l1.md`, `feature-l2.md`, `feature-l3.md`: each laptop appends one short entry per phase (what landed, what is simulated, known gaps).

## 5. File ownership after the scaffold

| Owner | Backend | Web |
|---|---|---|
| Scaffold (frozen; ask L1) | `contracts.py`, `config.py`, `db/models.py`, `db/queue.py`, `db/records.py`, `api/__init__.py`, `api/events.py`, `api/schemas.py`, `api/slip.py`, `api/slip_extras.py`, `api/triage.py`, `api/replay.py`, `api/queue.py`, `policy.yaml` | `router.tsx`, `layouts/nav.ts`, `api/ws.ts`, `api/feed.ts`, `api/hooks.ts`, `api/types.ts`, `api/client.ts`*, slot hosts, `i18n/index.ts`, `i18n/en|hi|te.json`, `mocks/handlers.ts`, `SimulatedTag.tsx` |
| L1 | `api/{alerts,handover,emergency,quality,followup,duplicates,reference,prealert,interop}.py`, `nexus/features/l1/**`, `config/features/{alerts,handover,emergency,quality,followup,duplicates,reference,prealert,offline,meds,interop}.yaml`, `tools/quality_reference.py` | `pages/Console.tsx`, `pages/console/**`, `pages/{Emergencies,Reference,Prealert}.tsx` + folders, `components/slots/*/l1-*.tsx`, `api/features/l1-*.ts`, `i18n/features/l1-*.json`, `mocks/features/l1-*.ts`, `lib/offline/**` |
| L2 | `api/{waits,tokens,doctor,kiosk,auth,status,referrals,tasks}.py`, `api/deps.py` (actor resolution for F18 only), `nexus/features/l2/**`, `config/features/{waits,reassess,tokens,display,doctor,kiosk,auth,status,referrals,tasks,voice,a11y,consent,faq}.yaml`, `tools/wait_model.py` | `pages/Queue.tsx`, `pages/queue/QueueLanes.tsx`, `pages/{Doctor,Display,Kiosk,Login,Status,Referrals,Tasks}.tsx` + folders, `layouts/AppLayout.tsx` (role switch / sign-in only), `api/client.ts` (auth header only)*, `components/slots/*/l2-*.tsx`, `api/features/l2-*.ts`, `i18n/features/l2-*.json`, `mocks/features/l2-*.ts` |
| L3 | `api/sim.py`, `nexus/sim/**`, `config/sim.yaml`, `api/{ops,trends,briefing,monitor,analytics,twin,forecast,dataquality,safetyboard,system}.py`, `nexus/features/l3/**`, `config/features/{ops,overload,trends,briefing,monitor,analytics,twin,forecast,dataquality,safetyboard,system}.yaml`, `tools/ops_precompute.py`, `tools/monitor_reference.py` | `pages/queue/SimPanel.tsx`, `pages/queue/Timeline.tsx`, `pages/{Ops,Forecast,Twin,ReplayCompare,Monitor,SafetyBoard,System}.tsx` + folders, `pages/Audit.tsx`, `components/slots/*/l3-*.tsx`, `api/features/l3-*.ts`, `i18n/features/l3-*.json`, `mocks/features/l3-*.ts` |

\* `api/client.ts` is scaffold-owned except that L2 adds the `Authorization` header in F18.

Never touched by any feature work: the model bundle and `models/`, `submission/H1_predictions.csv`, `data/`, `nexus/ml/**`, `nexus/text/**`, `nexus/rules.py`, `nexus/decide.py`, `nexus/vitals.py`, `config/rules.yaml`, `config/costs.yaml`, `config/lexicon/**`. Features read the pipeline; they do not change how it scores. If a feature needs a pipeline change, stop and ask the person, because it moves the holdout score.

Dependencies: only L2 adds a new npm package (`qrcode`, MIT, for F30/F50). No laptop adds Python dependencies; the backend already has numpy, pandas, scikit-learn, LightGBM and httpx. If a phase seems to need a new package, stop and ask.

Shared reading is fine: any laptop may import from any module, and read any table.

## 6. Rules every phase follows

- Python 3.12, `mypy --strict` clean, ruff clean, tests offline and quick (new tests under `tests/features/`). Web: lint, typecheck, vitest, build. CI is `.github/workflows/ci.yml`.
- Thresholds and timings live in `config/features/*.yaml`, never in code.
- Every new endpoint has a summary and response model (it shows in `/docs`, which the AI code review in the elimination round reads).
- Every staff action that changes state is written to the audit log with `append_entry` (action name `<feature>_<verb>`).
- Every string a patient or nurse sees goes through i18n with en, hi and te. Clinical codes (RF_…) stay English. The Telugu and Hindi text Claude writes needs a native speaker to proofread before the demo.
- HTML responses escape every value (copy `slip.py`).
- Commit messages: `L1: …`, `L2: …`, `L3: …`. Commit and push at the end of every phase.
- After every phase, append to `docs/progress/feature-lN.md`.

## 7. Honest data labels

The pack has arrival times, token numbers, synthetic consult minutes (median 0.7, mean 0.83 per patient), FCFS start times for 2 doctors from 08:00, intake forms, and labels for the training period. It has no doctor rosters, rooms, departments' capacity, acknowledgement times, patient identities, allergies, outcomes, feedback or nurse decisions.

So these are labelled with `SimulatedTag` in the UI and "simulated" in API fields and docs:

- doctor rooms, rosters, breaks, and any staffing other than the brief's 2 doctors;
- alert acknowledgement times during a replay (auto-acknowledged by a simulated responder);
- department capacity and overload thresholds (team-chosen);
- reassessment repeat intervals beyond the primer's target times (team-chosen);
- duplicate visits used in a demo (injected), ambulance pre-alerts, kiosk sessions, feedback, incidents, referrals made in a demo;
- any "what-if" scenario in the twin.

Real (from the pack or measured live): arrivals per hour and day, consult minutes, FCFS start times, our pipeline's levels, departments and flags, holdout metrics, times measured from real clicks during a live demo.

Claims that a feature "reduces waiting time" quote the simulator and say so. Do not cite the research links from the catalogue message until someone has opened each one, removed `utm_source=chatgpt.com`, and confirmed it says what is claimed; some of the 2026 studies may not exist as described.

## 8. Demo spine (what the judges see, about 6 minutes)

1. Queue page: replay a holdout Monday at 60×. The queue fills; the waiting-area display (`/display` on a second screen) shows tokens.
2. A chest-pain-as-"gas" patient arrives: Level 2, the alert pops on every screen, the timer runs, a nurse acknowledges (F1). The token display calls them (F6).
3. Doctor view: "call next" brings the emergency first, with the handover summary (F2, F17).
4. Emergency board: that case's timeline and "seen N minutes earlier than first-come-first-served" (F3).
5. A routine patient waits past target: re-check prompt, vitals re-entered, level goes up (F5, F28).
6. Ops dashboard and the side-by-side replay: emergency median wait FCFS vs Nexus, cost to Level 5 shown honestly (F8, F23); staffing slider 2 → 3 doctors (F7).
7. Monitor page: drift and abstain rate vs holdout, nurse-vs-AI disagreements (F24, F15).
8. Close on the audit log: every action hash-chained.

Each laptop adds its steps to `docs/demo-script.md` in its last phase (L1 owns the file's order; L2 and L3 append sections).

## 9. Roadmap (not built; one slide)

These need external systems or real data the pack lacks:

- ABHA/ABDM identity, FHIR server exchange, HL7, HMIS/EHR, lab, pharmacy, radiology, ambulance and inter-hospital integrations (281–292, 294–296, 298, 300, 159). F44 exports a FHIR-shaped file to show the data model is ready.
- SMS and app notifications (183); the status page (F30) covers this offline.
- Longitudinal patient records, previous visits, document storage (261–272, 276–278, 280): the pack has no patient identity.
- Equipment, inventory and stock tracking (231–236), real-time location tracking (130), indoor maps (441–442).
- MFA (342), encryption at rest and TLS (344–345) as deployment steps.
- Drug interaction and medication reconciliation (406–407) need a licensed drug database. Differential diagnosis prompts (404) and discharge instructions (413) are out of scope for a triage assistant.
- Report and voice summarisation by LLM (488, 490), rapid response team paging (134).

## Appendix A: the 500 catalogue items

B = already built, F# = built in that pack, R = roadmap, – = covered by the general design (no separate work).

| Module | Items |
|---|---|
| 1 Triage (1–20) | 1–10 B; 11–13 F27; 14 F40; 15–18 B; 19 F10; 20 B |
| 2 NLP (21–40) | 21–29 B; 30 B (LLM translate); 31–33 B; 34–36 F26; 37–38 B; 39 F26; 40 F2 |
| 3 Decision support (41–60) | 41–44 B; 45–46 B (explanation); 47–48 B/F10; 49–50 F10; 51–52 F26; 53 F5; 54 F25; 55 B; 56 F28; 57–59 F15; 60 B |
| 4 Registration (61–80) | 61–62 B; 63 F30; 64 F6; 65–68 B; 69 F46; 70 B; 71–72 F12 (Whisper B); 73–74 B/F27; 75–76 F16; 77 F22; 78 F10; 79 F29; 80 B |
| 5 Vitals (81–100) | 81–90 B; 91 F27; 92 F28; 93 F5; 94 B; 95 F28; 96 F10; 97–98 B; 99 F10; 100 F27 |
| 6 Queue (101–120) | 101–103 B; 104 F9; 105 F17; 106 F6; 107 F4; 108 F1/F3; 109 F5; 110 F9; 111–113 F31; 114–115 F6; 116 B; 117 F51; 118 F8; 119 F36; 120 B/F23 |
| 7 Emergency (121–140) | 121 B; 122–127 F1; 128–129 F3; 130 R; 131 F2; 132 F1; 133 F5; 134 R; 135 F40; 136 F32; 137 F3; 138 F38; 139 F1; 140 F38 |
| 8 Departments (141–160) | 141 B; 142 F9; 143 F9; 144 F17; 145 F9; 146–151 F32; 152 F9; 153 F26; 154 B; 155 F8; 156–158 F32; 159 R; 160 F32 |
| 9 Staff workflow (161–180) | 161–163 F18; 164 F17; 165–166 F45; 167 F2; 168 F33; 169 F32; 170 F17; 171 F31; 172 F21; 173 B; 174 F33; 175 F17; 176 F31; 177 F17/F49; 178–179 F33; 180 F51 |
| 10 Patient comms (181–200) | 181 F6; 182 F30; 183 R; 184 F6; 185–193 F30; 194–197 F42; 198 B; 199 F6; 200 F30 |
| 11 Ops dashboard (201–220) | 201–206 F8; 207–213 F45; 214 F21; 215–216 F45; 217 F8; 218–220 F45 |
| 12 Resources (221–240) | 221–229 F36; 230 F36 (simulated casualty beds); 231–236 R; 237 F35; 238 F36; 239 F35; 240 F7 |
| 13 Waiting time (241–260) | 241 F34; 242–243 F34; 244 F34; 245–246 F4; 247 F8; 248–251 F36; 252–258 F34; 259–260 B/F23 |
| 14 Records (261–280) | 261–272 R; 273 F51; 274 F22; 275 F5 (re-check, audited); 276–278 R; 279 F44; 280 R |
| 15 Interoperability (281–300) | 281–282 R; 283 F44; 284–292 R; 293 F44; 294–296 R (296 batch CSV is B); 297 F44; 298 R; 299 B (OpenAPI); 300 R |
| 16 Data quality (301–320) | 301–310 F37/F10; 311–312 F10; 313 B; 314 F26; 315 F44; 316 B; 317 –; 318 F37; 319–320 F24 |
| 17 Analytics (321–340) | 321–323 F36; 324–327 F20; 328–334 F36; 335 F20; 336 R; 337 F32; 338–340 F8/F36 |
| 18 Security (341–360) | 341 F18; 342 R; 343 F18; 344–345 R; 346–348 F43; 349–351 B; 352 F28; 353–354 F18; 355 F43; 356–358 F39; 359 F43; 360 B |
| 19 Infrastructure (361–380) | 361 B; 362 F29; 363 B; 364 F29; 365 B; 366 B (motion levels); 367 F29; 368 –; 369 F29; 370 B (docker-compose); 371–375 F39; 376 F29/F39; 377–378 B; 379 F50; 380 F39 |
| 20 Model (381–400) | 381–389 B; 390 F10; 391–395 B; 396 F24; 397–400 B |
| 21 Clinical assistance (401–420) | 401–403 F25; 404 R; 405 F46; 406–407 R; 408 F46; 409–410 F27; 411–412 F49; 413 R; 414 F32; 415 F2; 416 F25; 417 F49; 418–419 B; 420 F48/B |
| 22 Patient safety (421–440) | 421 F5; 422 F28; 423 F5; 424 F3; 425 F5; 426 F1; 427 B; 428 F28; 429 F1; 430 F5; 431 F38; 432 F32; 433–434 F49; 435–440 F38 |
| 23 Digital experience (441–460) | 441–442 R; 443–445 F16; 446 F30; 447 F16; 448–449 F16/F42; 450–451 F47; 452 F30; 453–455 F42; 456–458 F30; 459 F6; 460 F30 |
| 24 Simulation (461–480) | 461–464 F35/B; 465 F7; 466–480 F35 |
| 25 Innovation (481–500) | 481 B (F11); 482 F12; 483–485 F13; 486 B (F11); 487 F48; 488 R; 489 B; 490 R; 491 B; 492 F49; 493 F21; 494–495 F19; 496–497 F3; 498 F21; 499 F36; 500 – |
