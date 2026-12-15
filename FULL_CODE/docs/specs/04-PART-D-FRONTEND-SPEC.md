# Part D: frontend, motion UI and 3D (Laptop D)

Branch `part-d/frontend`. Read `00-MASTER-SPEC.md` first (Sections 8 and 12 especially).

You build everything a judge sees: an award-style story site that explains Nexus Triage in 60 seconds, and behind it a clinical tool a nurse could use in 30 seconds. Both live in one React app. The rule that keeps both goals intact: **spectacle on the story pages, speed on the work pages.** The landing page gets the 3D scene, scroll choreography and big type. The console, queue and rules pages get motion that explains state changes (a level badge arriving, a rule banner sliding in, a queue row moving up) and nothing that slows a nurse down. Usability (15%) is judged on the nurse workflow; the landing page earns framing and demo marks.

You work entirely in `FULL_CODE/web/` and never wait for the backend: MSW serves the example JSON from master Section 8 until Phase 4.

## Stack (all free, MIT/Apache/ISC/OFL)

| Concern | Choice |
|---|---|
| Build | Vite + React 19 + TypeScript (strict) |
| Styling | Tailwind CSS v4 (CSS-first `@theme` tokens), `clsx` + `tailwind-merge` |
| Components | shadcn/ui (copied into `src/components/ui`, Radix primitives), lucide-react icons, cmdk command palette, sonner toasts |
| Motion | Motion for React (`motion` package, `import { motion, AnimatePresence, useScroll, useTransform, useSpring, LayoutGroup } from "motion/react"`) |
| 3D | three, @react-three/fiber, @react-three/drei, @react-three/postprocessing (Bloom, Noise, Vignette) |
| Smooth scroll | lenis (story pages only; disabled on work pages and with reduced motion) |
| Routing | react-router (data router) with animated route transitions |
| Data | @tanstack/react-query (server state), zustand (UI state: focus mode, role, language, motion level) |
| Charts | recharts (bars, lines, heatmap via custom cells); @xyflow/react for the pipeline graph and the surrogate tree |
| Forms | react-hook-form + zod (schemas mirror `contracts.py`) |
| i18n | a tiny JSON dictionary loader (`en`, `hi`, `te`) — no paid service |
| Mocks | msw (browser worker) with handlers built from `src/mocks/fixtures/*.json` |
| Tests | Vitest + Testing Library; Playwright (one end-to-end flow) |
| Fonts | Fontsource: "Space Grotesk" (display), "Inter" (UI), "JetBrains Mono" (numbers, codes) |

No GSAP, no paid fonts, no paid 3D assets, no external CDNs at runtime (the venue Wi-Fi may fail; everything is bundled).

## Files you own

```
FULL_CODE/web/**            (package.json, vite.config.ts, tsconfig, index.html, src/**, public/**, e2e/**, playwright.config.ts)
FULL_CODE/docs/progress/part-d.md
```

## Structure

```
web/src/
  main.tsx  App.tsx  router.tsx
  api/        client.ts (fetch wrapper, base URL from VITE_API_URL), types.ts (mirror of contracts.py), hooks.ts (react-query hooks per endpoint), ws.ts
  mocks/      browser.ts handlers.ts fixtures/*.json (copied from docs/api/examples; until A commits them, hand-write from master Section 8)
  design/     tokens.css (Tailwind @theme), motion.ts (durations, easings, springs, variants), levels.ts (level → colour/label/target time)
  components/ ui/ (shadcn) + LevelBadge, VitalChip, RuleBanner, AbstainCard, FlagPill, HighlightedComplaint, ShapBars, CostChart, ModelVotes, ConformalSet, CounterfactualList, SimilarCases, PipelineGraph, StatCounter, MagneticButton, SpotlightCard, CommandPalette, FocusModeToggle, LanguageSwitch, Disclaimer
  three/      HeroScene.tsx, PatientStream.tsx (instanced particles), TriageCore.tsx, Lanes.tsx, shaders/*.glsl, useGpuTier.ts
  pages/      Landing, Console, Queue, Safety, Rules, Lab, ModelCard, Batch, Audit, NotFound
  layouts/    StoryLayout (Lenis, no chrome), AppLayout (sidebar + top bar + command palette)
  i18n/       en.json hi.json te.json
  test/       setup.ts + component tests
```

## Design system

**Mood:** a calm, dark clinical instrument with one bright signal colour per triage level. Think "mission control for an OPD", not a game.

Tokens (`design/tokens.css`, Tailwind v4 `@theme`):
- Background `#06070A` → surface `#0D1017` → raised `#141923`; hairlines `rgba(255,255,255,0.08)`; text `#E8ECF3` / muted `#8A93A6`.
- Accent (brand) cyan `#3EE6FF` with a violet secondary `#8B5CFF` for gradients and the 3D glow.
- **Triage colours (fixed meaning everywhere, colour-blind-safe pairs also carry an icon and the number):** L1 `#FF3B5C` (pulse icon), L2 `#FF8A3D`, L3 `#FFD23F`, L4 `#3DDC97`, L5 `#4DA3FF`, ABSTAIN `#E040FB` ("send to nurse now", hand icon).
- Type scale: display 72/56/40 (Space Grotesk, tight tracking), UI 16/14/12 (Inter), numbers tabular (JetBrains Mono).
- Radius 14 px cards, 999 px pills; glass surfaces (`backdrop-blur-xl bg-white/[0.03] border-white/[0.08]`) only on story pages and modals.
- A light theme exists for daylight wards (toggle in the top bar); the console must pass WCAG AA contrast in both.

## Motion system (`design/motion.ts`)

- Durations: micro 120 ms, small 200 ms, medium 350 ms, story 600–1200 ms. Easing: `[0.22, 1, 0.36, 1]` (out-expo-ish) for entrances; springs `{ stiffness: 400, damping: 30 }` for UI, `{ stiffness: 120, damping: 20 }` for story.
- **Motion levels** (zustand, persisted): `full` (story), `clinical` (work pages: ≤ 200 ms, no parallax, no blur transitions), `reduced` (honours `prefers-reduced-motion`: opacity only, 3D replaced by a static poster). Work pages force at most `clinical`.
- Route transitions: `AnimatePresence mode="wait"` with a short clip-path wipe in the brand gradient on story ↔ app transitions; cross-fade + 8 px slide between app pages; shared-element `layoutId` for the level badge going from the console result into the queue row.
- Microinteractions: magnetic primary buttons (story only), button press scale 0.97, focus rings animate in, numbers count up (`StatCounter` with `useSpring`), toast slide-ins, skeleton shimmer while loading (never a spinner over 300 ms on the console).
- Scroll-triggered (story only): `useScroll` + `useTransform` for section reveals, sticky "scrollytelling" pinned sections, text split by words with staggered reveal, progress bar at the top.

## 3D (landing only, lazy-loaded)

**Concept, original to us: "the stream sorts itself."** Thousands of small glowing particles (one per OPD visit; 800 per day in the story copy) drift in from the left as an unsorted grey stream. As the user scrolls, they pass through a translucent "triage core" (an icosahedron with a fresnel shader and a soft bloom) and leave it sorted into five coloured lanes plus a magenta ABSTAIN lane that peels off towards a "nurse" marker. A few red L1 particles accelerate to the front. This is the whole product in one image.

Implementation:
- `PatientStream`: one `InstancedMesh` (≤ 6,000 instances desktop, ≤ 1,500 mobile), positions advanced in a vertex shader from a scroll uniform (no per-frame JS loops over instances). Lane assignment uses the real level mix from the training labels (L1 0.4%, L2 3.6%, L3 18.5%, L4 45.1%, L5 32.5%, ABSTAIN ≈ 13% under our policy) so the picture is honest.
- `TriageCore`: drei `MeshTransmissionMaterial` or a custom fresnel shader; slow rotation; pulses when a red particle passes.
- Post: Bloom (mild), Noise (very low), Vignette. Disable post on low GPU tier.
- `useGpuTier` (simple heuristic: `navigator.hardwareConcurrency`, `deviceMemory`, WebGL renderer string, `prefers-reduced-motion`) → `high | mid | low`; `low` renders a pre-rendered poster image + CSS gradient instead of WebGL.
- `<Canvas dpr={[1, 1.75]} frameloop="always">` only while the hero is in view (IntersectionObserver switches to `frameloop="demand"` when off-screen). `Suspense` with a poster fallback. The whole `three/` folder is a separate chunk loaded only by `Landing`.
- Target: 60 fps on a mid laptop, ≥ 45 fps on a mid Android phone; check with the R3F `PerformanceMonitor` and degrade instance count automatically.

## Pages

### 1. Landing `/` (StoryLayout, `full` motion)
Sections, each a scroll-triggered scene:
1. Hero: 3D stream, headline "800 patients. 2 doctors. Who goes first?", sub-line, CTA "Open the nurse console" (magnetic) and "Watch the 60-second demo" (scrolls).
2. The problem in numbers (count-up): FCFS emergency median wait 25 min in the training data; 1 in 25 visits is a true emergency; a missed emergency costs 20× an over-triage.
3. How it works: the pipeline as a pinned horizontal scroll (React Flow or custom SVG): clean vitals → read the complaint → hard rules → ensemble → expected cost → nurse. Each step animates a real example (OPD-4SS70U83's text gets highlighted, the rule fires, the cost bars grow).
4. Safety first: the escalation rules (top 6 as cards) and the live emergency recall from `/api/metrics`.
5. Explainability: an animated SHAP bar list and the "If SpO2 were 95 → Level 3" counterfactual.
6. Queue impact: FCFS vs Nexus emergency waits from `/api/simulation` as two racing bars.
7. Responsibility: clinician-assisting, synthetic data, human in the loop, limits. Then the CTA again.
Footer disclaimer: "Simplified for the hackathon, not for clinical use. Synthetic data only."

### 2. Console `/console` (AppLayout, `clinical` motion) — the most important screen
- Left: intake form in the pack's column order, large touch targets, keyboard-first (Tab order, `Enter` submits, `Ctrl+K` palette, `Alt+1..8` loads demo cases, `Esc` clears). Age with a months field that appears under 2 years. Pregnancy field only for F 15–49. Arrival mode as a 3-way segmented control. Vitals with unit hints; as you type, each vital shows its cleaning state live (`ok`/`recovered`/`implausible`/`missing` chip, e.g. "102.7 → 39.3 °C"). Quick-pick chips for common complaints; a mic button (Wave 3, LLM layer) hidden when unavailable.
- Right: result card. Order is fixed: (1) **RuleBanner** if any rule fired ("SpO2 88 < 92 → at least Level 2, primer 3B"), (2) **LevelBadge** (big, colour + number + name + target time), department, flags as pills, confidence band, latency ("41 ms"), (3) **HighlightedComplaint** with lexicon spans and SHAP spans, (4) top 3 reasons, (5) one counterfactual, (6) "4 of 5 similar past visits were emergencies", (7) "Details" accordion: model votes, cost chart, conformal set, all SHAP bars, vitals table with notes.
- ABSTAIN → full-width **AbstainCard** in magenta: "Cannot assess — send to nurse now" + reason + what's missing.
- Actions: **Accept**, **Escalate** (one level up, or to L1), **Re-measure** (highlights the doubtful vital, focuses its field), **Override** (doctor role only for de-escalation, reason required). All write to the audit log; a toast confirms.
- What-if: sliders on each vital and checkboxes to remove matched phrases; calls `/api/whatif` debounced 150 ms; the badge morphs (layout animation) when the level changes.
- Focus mode toggle hides everything but the form and the badge.
- Persistent footer: emergency recall on the holdout, model version, "clinician-assisting" disclaimer.
- Target: result visible < 1 s after submit on the laptop, including network.

### 3. Queue `/queue`
Live list from `/api/queue` + WebSocket. Lanes: "Nurse now" (ABSTAIN), L1, L2, L3, L4, L5; rows animate into place with `layout`; overdue rows glow. "Replay a day" control (date picker within the training period, speed 30×/60×/120×) calls `/api/queue/replay`. Side panel: FCFS vs Nexus simulation for that day (median and p90 emergency wait, wait by level, the extra wait for level 5 shown honestly), and an animated timeline (`timeline_sample`) with two tracks.

### 4. Safety `/safety`
First, biggest number: **emergency recall** on the holdout with "X of Y emergencies caught". Then: primary score and its four parts; cost breakdown (missed / under / over / abstain) as a stacked bar; confusion matrix heatmap (true × predicted incl. ABSTAIN); missed emergencies list with complaint text and why they were missed; abstain rate as "nurse load per 100 patients"; score ladder chart (baseline → rules → lexicon → ensemble → final); fairness table (recall and abstain rate by age band, sex, language, arrival mode, missing vitals) with red markers for gaps > 5 points; calibration curves; latency p50/p95.

### 5. Rules `/rules` (mandatory demo item)
Table of every hard-coded rule from `/api/rules`: step (A/B/C/D), plain-language condition, forced level, primer reference, how many holdout visits it fired on. Filter by step and by vital. "Test it" panel: enter vitals and age → `/api/rules/test` → shows cleaned vitals with notes and which rules fire, with the resulting floor. Preset buttons: "SpO2 88", "BP 0/0", "Temp 101.3 (°F)", "Infant 2 months, 38.4 °C", "Pulse 722".

### 6. Lab `/lab` (for judges and the supervising doctor)
Model zoo cards with holdout AP / recall / Brier and blend weight; blend method comparison table (`reports/comparison.csv`); per-request model votes demo; global SHAP summary per task; surrogate tree (React Flow, with fidelity %); EBM shape functions (small line charts); conformal coverage; PDP curves for SpO2/pulse/age/temp.

### 7. Model card `/model-card`
Render `GET /api/model-card` markdown (react-markdown, MIT) with a sticky table of contents.

### 8. Batch `/batch`
Drag-and-drop a CSV with pack columns → upload → progress → summary (level mix, abstain rate, flags found) → download predictions. Surprise-round insurance.

### 9. Audit `/audit`
Audit log table with role, action, before/after level, reason, config hash, and a "chain valid ✓" indicator.

Global: sidebar navigation (collapses to a bottom tab bar on mobile), command palette (go to page, load demo case, toggle focus mode, switch language, switch role nurse/doctor, change motion level), language switch (en/hi/te for UI labels; clinical codes stay English), role switch, theme switch.

## Responsiveness and accessibility

- Breakpoints: 360, 768, 1024, 1440, 1920. Console is two columns ≥ 1024, stacked below, with the result pinned as a bottom sheet on phones.
- WCAG AA contrast, visible focus, full keyboard operation, `aria-live="polite"` on the result card, level announced to screen readers, never colour alone (number + icon + label).
- `prefers-reduced-motion` respected everywhere.

## Performance budgets (checked in Phase 4)

- Console route initial JS ≤ 250 KB gzip; landing route ≤ 250 KB + the lazy 3D chunk (≤ 400 KB gzip). `vite build --report` (rollup-plugin-visualizer) saved to `docs/`.
- Lighthouse (desktop) on `/console`: Performance ≥ 90, Accessibility ≥ 95. Landing: Performance ≥ 75 with 3D.
- No layout shift on the result card (reserve its height). Fonts preloaded, `font-display: swap`.

## Mocks and the switch to the real API

- `VITE_USE_MOCKS=true` (default until Phase 4) starts the MSW worker; handlers return the fixtures and fake a 40 ms latency. Fixture set: triage results for all 8 demo cases (start with the chest-pain example in master Section 8; derive the others with the expected outputs from master Section 12), rules list, metrics, simulation, queue items, model manifest, model card, audit.
- `src/api/types.ts` mirrors `contracts.py` exactly. When A changes the contract, update types in the same day.
- Phase 4: `VITE_USE_MOCKS=false`, `VITE_API_URL=http://localhost:8000`, fix any mismatch, run Playwright against the real backend.

## Tests

- Vitest: LevelBadge (colour/icon/label per level incl. ABSTAIN), RuleBanner, HighlightedComplaint span rendering, VitalChip states, CostChart picks the marked option, form validation (zod), motion level reducer.
- Playwright (`e2e/console.spec.ts`): open `/console` → load demo case 1 → submit → RuleBanner visible and level 1 → Escalate/Accept writes an audit row → open `/rules` → test SpO2 88 → floor Level 2 → open `/safety` → recall number visible. Runs against mocks in CI and against the real API locally.

## Waves

- Wave 1 (Phases 0–2): tokens, motion system, layouts, router transitions, mocks, Console (complete), Rules page with test box, Safety page core (recall, score parts, cost breakdown, confusion, missed list), Landing hero with 3D + 3 story sections.
- Wave 2 (Phase 3): Queue + replay + simulation, Lab, Model card, Batch, Audit, remaining landing sections, mobile polish, i18n en/hi, command palette, what-if sliders.
- Wave 3: Telugu UI strings, voice intake button, printable triage slip (print CSS), light theme polish, PWA offline shell.

## Acceptance for merging `part-d/frontend`

- Against the real API: all 8 demo cases render correctly on `/console`; `/rules` test box works; `/safety` shows recall from the latest `score.json`; queue replay runs.
- Budgets above met; Lighthouse report saved; Playwright green; `npm run build` has no TypeScript errors; ESLint clean.
- Works on a phone (Chrome Android) and on the venue laptop with Wi-Fi off.
