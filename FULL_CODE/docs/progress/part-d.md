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

## Phase 2: landing with 3D, rules, safety (on mocks)
- [x] 3D hero "the stream sorts itself" (`src/three/`, its own lazy chunk): one `InstancedMesh` of billboard particles, positions computed in the vertex shader from `uTime` + a scroll uniform (no per-instance JS loop); fresnel triage core that pulses; five level lanes + the magenta ABSTAIN lane peeling off to a nurse marker; red L1 particles faster. Lane shares from the training label mix (normalised; ABSTAIN 13%), stratified so L1 always shows. Bloom/Noise/Vignette on the high tier only.
  - `useGpuTier` (cores, memory, WebGL renderer string, reduced motion; `?gpu=` override) → high 6,000 / mid 3,000 / phones ≤ 1,500 instances; low tier and reduced motion get `public/hero-poster.jpg` (a frame captured from the real scene) + CSS gradient, and never download the 3D chunk.
  - `frameloop` switches to `demand` when the hero leaves the viewport (IntersectionObserver); `PerformanceMonitor` drops post-processing and 30% of instances on decline.
  - **fps (this laptop, Apple M5, Chromium/Metal, 1440×900, 6,000 instances + bloom): 60 fps at rest and while scrolling** (`/?fps` shows the probe).
- [x] Landing sections 1–4 with Lenis, `useScroll`/`useTransform` reveals, word-split headlines, count-up stats, magnetic CTAs, scroll progress bar, clip-path wipe into the app: hero (copy left, core right, centring as you scroll), the problem in numbers, the pipeline as a pinned horizontal scroll over OPD-4SS70U83 (vertical on phones and with reduced motion), safety first (the six most-fired Level 1/2 rules + live recall from `/api/metrics`).
- [x] Rules page: all 31 rules from `/api/rules`, filter by step and by vital, holdout hit counts, "Test it" panel on `/api/rules/test` with the 5 presets (mock answers are the real server's captured responses), fired rules highlighted in the table.
- [x] Safety core: recall hero ("146 of 215 emergencies caught"), primary score with its four weighted parts, cost breakdown stacked bar, confusion heatmap incl. ABSTAIN (red frame on emergencies sent to L3–5), missed-emergency ids, nurse load per 100 patients, latency, score ladder (honest: the current B/C-stub pipeline is below the official baseline).
- Bundles (gzip): console route ≈ 150 KB initial (index 88 + Console 65); landing ≈ 100 KB initial + the lazy 3D chunk 284 KB (budget 250 + 400); the 3D chunk is never requested on `/console` (checked in Chromium). Vitest 40 green, ESLint clean.

### Notes for Part A (not changed by D)
- ~~CORS allows only GET and POST, so DELETE replay fails.~~ Solved on the frontend in Phase 4: real mode goes through the Vite `/api` proxy (same origin). Only matters if the UI is ever served from another origin without the proxy.
- `/api/audit` `ts` is UTC with an offset; queue `arrival_ts` is naive local time. The UI handles both; consider making them consistent.
- Every `POST /api/triage` without a `visit_id` gets a new random id, so re-submitting a form adds a second queue row. The console now sends the same `visit_id` for a loaded demo case and after Re-measure (your `record_triage` then updates the row); any other new submit is a new visit on purpose. If you'd rather the server handle this, tell me.
- `escalate`/`override` return a `QueueItem`, not a re-run `TriageResult`, so after an action the explanation on screen is still the original suggestion's; the console labels the new level as "Escalated by you · suggested Level N". Fine for the demo, noting it in case judges ask.
- `/safety` "missed emergencies" can only list the evaluator's first 10 ids: there is no complaint text or reason per missed case. A small `reports/missed_emergencies.json` (visit_id, complaint, predicted level, rule hits, p_emergency) from the holdout run would let the page show "why missed" as the spec asks.
- Fairness and calibration in `/api/metrics` are `{}` until Part B's reports exist; the pages show an empty state.

## Phase 3: queue, lab, model card, batch, audit, story 5–7, palette, what-if, Hindi (on mocks)
- [x] Queue: live lanes over the WebSocket (L1, Nurse now, L2–L5, overdue rows in red), "Replay this day" (date, 30/60/120×, stop; progress and queue clock from `GET /api/queue/replay`), FCFS vs Nexus from `/api/simulation` (emergency median wait, waits by level including the honest +min for Level 5, and an animated timeline of the first 160 patients).
- [x] Lab: model zoo, blend comparison, global SHAP, surrogate tree (React Flow), EBM shapes, partial dependence, calibration, conformal sets. Everything reads the optional `LabManifest` from `GET /api/models`; missing parts show an empty state, and the mock data carries an "illustrative" banner.
- [x] Model card (markdown from `/api/models`), Batch (CSV upload → summary + download link), Audit (hash-chained table: every triage and nurse action).
- [x] Landing sections 5–7: explain (a real result card, annotated), queue impact (race bars FCFS vs Nexus), responsibility (who decides, what we log, limits); footer CTA.
- [x] Command palette (Ctrl/⌘+K): go to a page, load a demo case on the console from anywhere, role, language, motion, theme, focus mode. Word-prefix search ("demo" no longer hits "model card"). The palette code loads on first open (prefetched 1.5 s after first paint) and is not part of the first-paint chunk.
- [x] What-if on the result card: a slider per vital, checkboxes to drop matched phrases, `POST /api/whatif` debounced 150 ms; the badge morphs and shows "was Level N" plus the rules that fired. Never queued or audited. Checked: demo 6 with SpO2 99 → 87 moves Level 3 → Level 2 with "SpO2 87 < 92 → at least Level 2".
- [x] Hindi: nav, roles, console title and empty state, every intake label, Triage, Accept/Escalate/Re-measure/Override. Clinical codes, rule text and level names stay English (they come from the server).
- [x] Phones: below 1024 px a mini-bar with the level sits above the bottom tabs while the result card is off screen; tap scrolls to it. No horizontal overflow at 360/768/1024/1440 on the new pages (the Lab tables scroll inside their own box).
- [x] Accessibility: keyboard-only pass (skip link first, every control in order with a visible focus ring); sliders have labels; light theme checked on console and queue.
- [x] Playwright `e2e/console.spec.ts` (mocks): demo case 1 → Level 1 with the rule banner → Accept → that visit's audit row → `/rules` SpO2 88 → floor Level 2 → `/safety` recall. Green, repeated runs. `E2E_REAL=1 npm run e2e` runs it against the real API.
- Mock fixes found while checking: replay timestamps were UTC read back as local time (waits showed "5 h 30" in IST); the replay clock now starts at the first arrival; waits tick once per minute over the socket.
- Bundles (gzip): first-paint index 106 KB (was 88 in Phase 2: router, query, motion, sonner, i18n and the app shell now live there), Console 58, Queue 5, Lab 89 (React Flow + charts), Model card 50 (markdown). Vitest 40 green, ESLint clean, `tsc -b` clean.

### Notes for Part B (not changed by D)
- The Lab reads these optional keys from `GET /api/models` (shape in `web/src/api/lab.ts`): `models[]` (name, task, weight, holdout {ap, recall, brier}), `comparison[]` (method, ap, brier, ece, recall, primary, chosen), `shap_summary[]` (feature, mean_abs), `surrogate` {fidelity, depth, nodes[] (id, feature, threshold, samples, value = P(emergency), left, right)}, `ebm.shapes[]` and `pdp[]` (feature, x[], y[]), `conformal` {alpha, coverage, avg_set_size}, plus `version`, `blend_method`, `trained` (bool) and `illustrative` (bool). Please confirm or tell me your names; the page shows whatever is present.

## Phase 4: real API, budgets (run 2026-12-15; main = Part A only)
State of main when this ran: Part A merged (#1); Part C still on its branch; Part B not started (branch = skeleton). The official data pack is not on this laptop, so `/api/demo-cases`, `/api/simulation` and replay answer 503 by design. Everything below is against `python -m nexus serve` from main (models = stub; text, ml, explain and sim stubbed).
- [x] Switch: `npm run dev:real` / `npm run build:real` (`vite --mode real`). Real mode now calls its own origin and Vite (dev and preview) proxies `/api`, WebSocket included, to `VITE_API_URL` (default http://localhost:8000). Same origin means no CORS, so DELETE replay works without a backend change, and a phone on the LAN (`--host`) reaches the API through the laptop. `VITE_API_BASE` is the opt-in for calling a backend directly.
- [x] Every page against the real API: no frontend errors. Only the expected 503s from missing data (console demo menu, queue simulation, replay), each with its own message. 503 and 4xx are no longer retried.
- [x] Console on the real API, typed in by hand: triage 60–80 ms; what-if (SpO2 99 → 89 turns Level 3 into Level 2); Escalate L3 → L2; Re-measure; doctor override L2 → L4 with a reason. Every action shows up in `/audit` (chain valid). The live queue updates over the socket.
- Mismatch fixed on the frontend: audit `ts` is UTC with an offset (`…+00:00`), while queue `arrival_ts` is naive local time. `/audit` now shows local time (`src/lib/time.ts`, tested).
- [ ] All 8 demo cases from `/api/demo-cases`: blocked (data pack). Instead, the 8 demo records from the mock fixtures were sent to the real `POST /api/triage`: 1 → L1, 3 → L2, 6 → L3, 7 → ABSTAIN match master Section 12. Cases 2, 4 and 5 (expected L2) and 8 (expected L5) differ because they depend on Part C's lexicon and Part B's models, both stubs on main (e.g. "paamu karichindi" has no red flag yet). Rerun when B and C are merged.
- [x] Budgets (real build, gzip, JS actually requested, measured in Chromium):
  - `/console` 244 KB initial (budget 250), no 3D. The palette is prefetched 1.5 s later (6 KB).
  - `/` 227 KB initial + 3D chunk 275 KB (budget 250 + 400). 60 fps on this laptop.
  - Bundle treemap: `docs/bundle-report.html`.
  - Fixed on the way:
    - A rolldown `advancedChunks` group for three.js had swallowed shared modules, so every route preloaded the 3D chunk. Removed; three now lives only in the lazy HeroScene chunk.
    - zod → `zod/mini` (same messages, same tests).
    - Lenis/StoryLayout made lazy.
- [x] Lighthouse desktop, real build (`docs/lighthouse/console.report.html`, `docs/lighthouse/root.report.html`):
  - `/console`: Performance 99, Accessibility 100, Best practices 96.
  - `/`: Performance 96, Accessibility 96, Best practices 96.
  - Best practices lose points only for the data-pack 503s in the console log. The landing's contrast items are all inside the pinned pipeline section, which fades in on scroll: Lighthouse reads them mid-fade.
- [x] Playwright green both ways: `npm run e2e` (mocks, port 5175) and `E2E_REAL=1 npm run e2e` (real API, port 5173). The flow types case 1 by hand so it doesn't need the data pack.
- [~] Phone and offline:
  - What ran here: Chromium as a Pixel 7 over the LAN address (`vite preview --host`, http://<laptop-ip>:5173). Triage → Level 1, live queue connected, DELETE replay 200 through the proxy.
  - No request leaves localhost on any page, desktop or phone (fonts and everything else are bundled), which is what "Wi-Fi off" needs.
  - Still to do by hand: a real Android phone, and a run with Wi-Fi switched off.
- [ ] PR to main: not opened. Part D merges last, and Parts B and C aren't on main yet.

## Phase 5: demo polish (partial; run 2026-12-15 on part-d/frontend)
Phase 5 assumes Part A is integrating on main; it isn't yet (main = Part A only). So this ran on this branch with the mocks, which carry the Section 12 cases, and the fixes go in with the Part D PR instead of separate `fix/d-*` PRs.
- [x] Demo mode. Ctrl/⌘+K → "Start demo mode" opens the console with case 1 loaded.
  - A strip shows "Demo n / 8", the case title, what it shows, and the expected level, with a ✓ when the result matches.
  - Keys: Alt+N / Alt+P step through the cases in order; Alt+1…8 jumps; Enter triages; Esc clears. Prev/next/exit buttons too.
  - Demo mode survives a reload; turn it off from the palette or the ✕.
  - On desktop the strip sits over the result column, so the form and its Triage button stay visible.
- [x] Demo script timed in Chromium at 1920×1080 and 1366×768 (projector sizes):
  - All 8 cases land at the expected level.
  - Each step: load a case 11–30 ms; triage 80–92 ms; open a page 23–136 ms; rules "SpO2 88" 0.5 s; replay start 0.24 s. Nothing over 1 s.
  - No console errors and no horizontal overflow on console, rules, safety or queue.
  - The ≈5-minute talk time depends on the presenter, so it isn't measured here.
- Fixes found by the walkthrough:
  - Enter didn't triage after the palette closed: closing it put focus back where it was opened from. Enter now submits the form whenever nothing has focus.
  - At 1366×768 the page ended up scrolled past the level badge and rule banner. After a triage the result's top is scrolled into view whenever it's off screen, at any width.
  - Layout shift:
    - The Pregnant row appearing (F 15–49) pushed the whole form down; it now shares the months slot, since the two never apply together.
    - The Triage button keeps its label and shows a spinner instead of "Triaging…".
    - The console page is at least one screen tall.
    - Console CLS is 0.005 at 1920×1080 and 0.048 at 1366×768 (the footer moving below a growing result, not the card).
  - Mock highlight spans for cases 1 and 6 were one character off. They're now computed from the text, with a test (`src/mocks/fixtures/demo.test.ts`).
- [x] Backup recording: 63 s at 1920×1080, landing scroll then demo mode through all 8 cases and the safety page. Saved outside the repo at `build-specs/demo-backup/nexus-triage-demo-backup.webm` (WebM; plays in Chrome/VLC). It's recorded on mocks, so the "mock API" badge shows. Re-record on the real API once demo cases are served.
- [ ] Still needs main: walking the demo on integrated main with the real API (demo cases, replay, live config change of the missed-emergency cost → ABSTAIN rate).
- Budgets after Phase 5: `/console` 245 KB, `/` 227 KB + 3D 275 KB (gzip). Vitest 43 green; Playwright green on mocks and the real API.

## Wave 1 (Phases 0–2)
- [x] tokens
- [x] motion system
- [x] layouts
- [x] router transitions
- [x] mocks
- [x] Console
- [x] Rules page with test box
- [x] Safety page core (recall, score parts, cost breakdown, confusion, missed list)
- [x] Landing hero with 3D + 3 story sections

## Wave 2 (Phase 3)
- [x] Queue + replay + simulation
- [x] Lab
- [x] Model card
- [x] Batch
- [x] Audit
- [x] remaining landing sections
- [x] mobile polish
- [x] i18n en/hi
- [x] command palette
- [x] what-if sliders

## Wave 3
- [ ] Telugu UI strings
- [ ] voice intake button
- [ ] printable triage slip (print CSS)
- [ ] light theme polish
- [ ] PWA offline shell

## Acceptance for merging
- [~] Against the real API: `/rules` test box ✓, `/safety` recall from the latest score.json ✓ (146 of 215, 67.8%), console flow and actions ✓. Still needed: all 8 demo cases from `/api/demo-cases` and the queue replay, which need the data pack and Parts B and C on main.
- [x] Budgets met (console 244 KB, landing 227 + 275 KB); Lighthouse reports saved in `docs/lighthouse/`; Playwright green on mocks and the real API; `npm run build` / `build:real` clean; ESLint clean; Vitest 42 green.
- [~] Phone: Pixel 7 emulation over the LAN is OK; a real Chrome Android phone is still to try. Wi-Fi off: no external requests (checked); a real run with Wi-Fi off is still to do.

## Integration notes (17 Dec)
- Telugu wired into the loader (`src/i18n/te.json`, from `docs/i18n/te.json`); `src/i18n/i18n.test.ts` checks hi/te
  have every key in their own script.
- New: `VoiceButton` (mic on the complaint box) and `TranslatedReasons` ("show reasons in my language"), both
  hidden unless `GET /api/llm/status` says the LLM layer is on; hooks `useLlmStatus`, `useTranslateReasons`,
  `useTranscribe`; MSW returns the layer as off. Typecheck, lint, Vitest (47) and Playwright (mocks) green.

## Pre-demo work (18 Dec, branch `fix/pre-demo`, by the integration laptop)
- **Printable triage slip** (Wave 3): `components/TriageSlip.tsx` portals an A5 slip into `<body>`; it is hidden on
  screen, and the print stylesheet in `index.css` prints only the slip whenever one exists (Ctrl+P or the new
  "Print slip" button in the result actions, translated in en/hi/te). The slip shows the level as number + name +
  target time (the colour is only a border, so a monochrome printer works), department, patient line, red flags,
  hard rules, complaint, the other "why" reasons, vitals, confidence, a nurse signature line and the disclaimer.
- **PWA offline shell** (Wave 3): `public/sw.js` + `public/manifest.webmanifest`; a small build plugin in
  `vite.config.ts` writes `dist/precache.json` (no new dependency). Registered only by production builds against
  the real API (`npm run build:real && npm run preview:real`); dev and mock builds skip it (MSW owns the scope).
  Shell files are cache-first (lookups ignore `Vary: Origin`, or module imports miss), navigations network-first
  with the cached shell as fallback, `/api` never cached. `OfflineBanner` shows when `/api/health` fails (polled
  every 15 s), not merely when the network adapter is off, because the API usually runs on localhost.
- **Light theme polish**: empty bar tracks, slider tracks and hover fills used `white/5`–`white/10`, which vanish
  on the light background; they now use theme tokens `track` / `track-strong` (`design/tokens.css`). The `glass`
  utility reads `--glass-bg` / `--glass-border`, which the light theme sets to a frosted white. Dialogs (override)
  use a solid `bg-surface` panel: the glass background overrode it, so the override dialog's text sat on the
  blurred page in light mode. Hover borders use `text/30` instead of `white/30`. Dark-theme values are unchanged.
