# Part D progress: frontend, motion UI, 3D (branch `part-d/frontend`)

Owned by Part D. Source: `docs/specs/04-PART-D-FRONTEND-SPEC.md` ("Waves", "Acceptance").

## Phase 0: scaffold on mocks
- [x] `FULL_CODE/web`: Vite 8 + React 19 + TypeScript 6 (strict, `noUncheckedIndexedAccess`), Tailwind v4 (`@theme` tokens), Motion, react-router 8 (data router, lazy page chunks), TanStack Query, zustand, Radix primitives, lucide, recharts, @xyflow/react, three + R3F + drei + postprocessing, lenis, react-hook-form + zod, react-markdown, cmdk, sonner, Fontsource (Space Grotesk, Inter, JetBrains Mono). All MIT/Apache/ISC/OFL, nothing from a CDN.
- [x] `src/api/types.ts` mirrors `contracts.py` + `api/schemas.py` (incl. `QueueItem.lane`, `ReplayStatus`, `BatchResponse`, `AuditResponse`); `client.ts`, `hooks.ts` (one hook per endpoint), `ws.ts` (queue stream with reconnect).
- [x] MSW handlers for every master Section 8 endpoint (+ replay status/stop, batch download, slip), 40 ms latency, in-memory queue/audit state, WebSocket via `ws.link`.
  - Fixtures from the real backend (`TestClient`, no data pack needed): `rules.json`, `rules_test.json` (the 5 Rules-page presets), `metrics.json` (latest holdout score.json + ladder + latency), `config.json`, `health.json`, `models.json`.
  - A's `docs/api/examples/*.json` copied; all 8 demo cases in `fixtures/demo.ts` with the Section 12 expected outputs (records for cases 3, 4, 5, 8 are stand-ins until the real API serves them from the pack).
  - `lib/vitals.ts`: TS port of `nexus/vitals.py` + `config/vitals.yaml` for live hints only; notes match the server's text (tested against the captured `/api/rules/test` output).
- [x] `design/tokens.css` (dark + light theme), `design/motion.ts` (durations, easings, springs, variants, motion levels), `design/levels.ts` (colour/icon/name/target time per level, names as in A's `slip.py`).
- [x] `AppLayout` (sidebar, top bar with role/theme/language, mobile bottom tabs, footer with recall + model version + disclaimer), `StoryLayout` (Lenis), router with every page as a lazy placeholder, page cross-fade + 8 px slide, clip-path brand wipe on story ↔ app.
- [x] Scripts: `dev`, `dev:real`, `build`, `build:real`, `build:report`, `test`, `e2e`, `lint`, `typecheck`. Build, Vitest (9 tests) and ESLint green.

Run: `cd FULL_CODE/web && npm ci && npm run dev` → http://localhost:5173 (mocks). Against the backend: `npm run dev:real`.

## Phase 1: nurse console (on mocks)
- [x] Intake form (react-hook-form + zod mirroring `IntakeRecord`): pack column order, keyboard-first (Tab order, Enter submits incl. from the complaint box, Shift+Enter new line, Esc clears, Alt+1..8 demo cases), months field under 2 y, pregnancy only for F 15–49, 3-way segmented arrival, live `VitalChip` per vital from `lib/vitals.ts`, quick-pick complaint chips. Vital fields have no example numbers (a grey "98" reads like a recorded SpO2): blank = not measured.
- [x] Result card in the fixed order: `RuleBanner` → `LevelBadge` (colour + icon + number + name + target) + department + confidence band + latency → `FlagPill`s → actions → `HighlightedComplaint` (lexicon spans underlined, SHAP spans tinted by direction) → top 3 reasons → one counterfactual → "N of M similar past visits were emergencies" → Details accordion (`ModelVotes`, `CostChart` with the chosen option marked, `ConformalSet`, all `ShapBars`, vitals table with notes).
- [x] `AbstainCard` (full-width magenta, reason, what's missing).
- [x] Actions → `POST /api/queue/{id}/action` with the role from the top bar, sonner toasts: Accept, Escalate (one level; "To L1" shortcut), Re-measure (highlights + focuses the implausible vital), Override (dialog, reason required; de-escalation blocked for the nurse role in the UI, and the server's 403 is shown if it happens anyway).
- [x] Demo-case menu + Alt+1..8 from `/api/demo-cases` (503 without the pack → message in the menu).
- [x] Clinical motion only: badge springs in, rule banner slides in, badge `layout` + `layoutId` for level changes, skeleton while pending, reserved result height (`min-h-[36rem]`), `aria-live` level announcement, focus mode (form + badge + actions only).
- [x] Vitest: LevelBadge (every level incl. ABSTAIN), RuleBanner, HighlightedComplaint (span segmentation), VitalChip (4 states), CostChart (chosen option), form schema, motion levels, vitals port: 33 tests green.
- Checked in Chromium on mocks: all 8 demo cases give the Section 12 level (80–110 ms incl. the 40 ms fake latency); escalate, blocked nurse de-escalation, re-measure focus and audit rows work; 390 px phone layout stacks and scrolls to the result. Console route ≈ 150 KB gzip initial JS (budget 250).

### Notes for Part A (not changed by D)
- CORS in `nexus/api/__init__.py` allows only GET and POST, so the browser can't call `DELETE /api/queue/replay` (stop replay). Please add `"DELETE"` to `allow_methods`.
- Every `POST /api/triage` without a `visit_id` gets a new random id, so re-submitting a form adds a second queue row. The console now sends the same `visit_id` for a loaded demo case and after Re-measure (your `record_triage` then updates the row); any other new submit is a new visit on purpose. If you'd rather the server handle this, tell me.
- `escalate`/`override` return a `QueueItem`, not a re-run `TriageResult`, so after an action the explanation on screen is still the original suggestion's; the console labels the new level as "Escalated by you · suggested Level N". Fine for the demo, noting it in case judges ask.
- Fairness and calibration in `/api/metrics` are `{}` until Part B's reports exist; the pages show an empty state.

## Wave 1 (Phases 0–2)
- [x] tokens
- [x] motion system
- [x] layouts
- [x] router transitions
- [x] mocks
- [x] Console (complete; what-if sliders are Wave 2)
- [ ] Rules page with test box
- [ ] Safety page core (recall, score parts, cost breakdown, confusion, missed list)
- [ ] Landing hero with 3D + 3 story sections

## Wave 2 (Phase 3)
- [ ] Queue + replay + simulation
- [ ] Lab
- [ ] Model card
- [ ] Batch
- [ ] Audit
- [ ] remaining landing sections
- [ ] mobile polish
- [ ] i18n en/hi
- [ ] command palette
- [ ] what-if sliders

## Wave 3
- [ ] Telugu UI strings
- [ ] voice intake button
- [ ] printable triage slip (print CSS)
- [ ] light theme polish
- [ ] PWA offline shell

## Acceptance for merging
- [ ] Against the real API: all 8 demo cases on `/console`; `/rules` test box; `/safety` recall from latest score.json; queue replay
- [ ] Budgets met; Lighthouse report saved; Playwright green; `npm run build` clean; ESLint clean
- [ ] Works on a phone (Chrome Android) and on the venue laptop with Wi-Fi off
