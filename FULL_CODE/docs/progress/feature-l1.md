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
