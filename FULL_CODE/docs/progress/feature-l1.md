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
