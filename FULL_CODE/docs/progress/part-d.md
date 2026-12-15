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

### Notes for Part A (not changed by D)
- CORS in `nexus/api/__init__.py` allows only GET and POST, so the browser can't call `DELETE /api/queue/replay` (stop replay). Please add `"DELETE"` to `allow_methods`.
- Fairness and calibration in `/api/metrics` are `{}` until Part B's reports exist; the pages show an empty state.

## Wave 1 (Phases 0–2)
- [x] tokens
- [x] motion system
- [x] layouts
- [x] router transitions
- [x] mocks
- [ ] Console (complete)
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
