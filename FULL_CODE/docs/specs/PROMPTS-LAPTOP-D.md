# Laptop D prompts: frontend, motion UI, 3D

Branch `part-d/frontend`. Spec: `04-PART-D-FRONTEND-SPEC.md`.

How to use this file:
- Before Phase 0: install Git, Node 22 or 24 LTS, Python 3.12 (needed in Phase 4 to run the backend), the GitHub CLI (`gh auth login` with GitHub account 4) and Claude Code. Accept the collaborator invite for `nexus-triage`.
- Open Claude Code inside `nexus-triage/FULL_CODE`. Run `/clear` before each phase and paste the whole block.
- Each phase ends with a commit, a push and an update of `docs/progress/part-d.md`. If a usage limit cuts a phase short, paste the same phase again later; it resumes from the progress file.
- You never wait for the backend until Phase 4. Everything before that runs on MSW mocks.

---

## Phase 0 — scaffold on mocks

```
You are Laptop D of Nexus Triage (Zenith '26, HC-01 OPD triage). Four laptops build four parts on four branches; you own Part D, the whole React frontend in FULL_CODE/web/.

1. Clone the repo if needed (`gh repo clone <owner>/nexus-triage`), check out part-d/frontend, `git merge main`. If Laptop A hasn't pushed yet, create FULL_CODE/web/ in a local folder and move it into the repo when it exists.
2. Read FULL_CODE/CLAUDE.md, docs/specs/00-MASTER-SPEC.md (Sections 1, 2, 7, 8, 12 closely) and docs/specs/04-PART-D-FRONTEND-SPEC.md fully.
3. Scaffold FULL_CODE/web with Vite + React 19 + TypeScript strict, Tailwind CSS v4, Motion for React (`motion`), react-router, TanStack Query, zustand, shadcn/ui (init + button, card, dialog, tabs, tooltip, accordion, slider, select, input, toast/sonner, sheet, command), lucide-react, recharts, @xyflow/react, three + @react-three/fiber + @react-three/drei + @react-three/postprocessing, lenis, react-hook-form + zod, react-markdown, msw, vitest + Testing Library, Playwright, ESLint. Fonts from Fontsource (Space Grotesk, Inter, JetBrains Mono). Use only free, open-source packages; no CDNs at runtime.
4. src/api/types.ts mirroring contracts.py exactly; src/api/client.ts with VITE_API_URL; src/mocks with MSW handlers for every endpoint in master Section 8, using the chest-pain TriageResult example from master Section 8 as the first fixture (copy docs/api/examples/*.json instead if they already exist).
5. design/tokens.css, design/motion.ts, design/levels.ts per the spec. AppLayout and StoryLayout, router with all pages as placeholders and animated route transitions.
6. npm scripts: dev, build, test, e2e, lint. Make sure `npm run build` and `npm test` pass so CI's web job goes green.

Commit ("D: scaffold, design tokens, motion system, mocks"), push, fill docs/progress/part-d.md with the Part D wave checklist. Report what's running at http://localhost:5173.
```

---

## Phase 1 — the nurse console (most important screen)

```
You are Laptop D on branch part-d/frontend. Read CLAUDE.md, the master spec, the Part D spec ("Console" closely) and docs/progress/part-d.md; resume from the first unchecked item. `git merge main` first. Edit only FULL_CODE/web/ and part-d.md.

Build the Console page completely, on mocks:
1. Intake form (react-hook-form + zod mirroring IntakeRecord): keyboard-first, months field under 2 years, pregnancy only for F 15–49, arrival mode segmented control, live VitalChip cleaning hints (port the cleaning table from the Part A spec into a small TS helper for the hint only; the server stays the source of truth).
2. Result card in the fixed order: RuleBanner, LevelBadge (colour + icon + number + name + target time), department, FlagPill list, confidence band, latency; HighlightedComplaint (lexicon spans and SHAP spans); top 3 reasons; one counterfactual; similar-cases line; Details accordion with ModelVotes, CostChart (expected cost per option, chosen one marked), ConformalSet, all ShapBars, vitals table with notes.
3. AbstainCard for ABSTAIN. Actions Accept / Escalate / Re-measure / Override (doctor role + reason for de-escalation) posting to the queue action endpoint, with toasts.
4. Demo-case loader (Alt+1..8 and a menu) from /api/demo-cases; add mock fixtures for all 8 cases with the expected outputs in master Section 12.
5. Clinical motion only: badge enters with a short spring, rule banner slides in, layout animation when the level changes, skeleton during loading, reserved height so nothing shifts. aria-live on the result.
6. Vitest tests for LevelBadge, RuleBanner, HighlightedComplaint, VitalChip, CostChart.

Green build/test/lint. Commit in small steps ("D: ..."), push, update progress. Report with a short description of the console flow and anything in the contract that seemed awkward (tell me; don't change contracts yourself).
```

---

## Phase 2 — landing page with 3D, rules page, safety dashboard

```
You are Laptop D on branch part-d/frontend. Read CLAUDE.md, the master spec, the Part D spec ("3D", "Landing", "Rules", "Safety") and part-d.md; resume from the first unchecked item. `git merge main` first. Edit only web/ files.

Build:
1. The 3D hero "the stream sorts itself": InstancedMesh particle stream animated in a vertex shader from a scroll uniform, a fresnel/transmission triage core, five coloured lanes plus the magenta ABSTAIN lane with proportions from the real label mix, mild Bloom/Noise/Vignette. useGpuTier with a static poster fallback for low tier and reduced motion. Lazy-loaded chunk; frameloop switches to demand off-screen; PerformanceMonitor lowers the instance count if fps drops.
2. Landing sections 1–4 from the spec with Lenis smooth scroll, useScroll/useTransform reveals, a pinned horizontal pipeline scroll animating the real chest-pain example, count-up stats, magnetic CTAs, and the story ↔ app clip-path transition.
3. Rules page: rules table from /api/rules with filters, "Test it" panel calling /api/rules/test with presets (SpO2 88, BP 0/0, Temp 101.3, Infant 2 months 38.4 °C, Pulse 722).
4. Safety page core: emergency recall hero number ("X of Y emergencies caught"), primary score and its four parts, cost breakdown stacked bar, confusion matrix heatmap incl. ABSTAIN, missed-emergency list, abstain rate as nurse load per 100 patients, score ladder chart. Add realistic mock fixtures shaped like evaluate.py's score.json.
5. Check: landing ≥ 55 fps on this laptop (log it), console unaffected (the three chunk must not load on /console; verify in the network tab or bundle report).

Green build/test/lint. Commit, push, update progress. Report fps, bundle sizes per route, and screenshots' file paths if you saved any.
```

---

## Phase 3 — queue, lab, model card, batch, audit, mobile, i18n

```
You are Laptop D on branch part-d/frontend. Read CLAUDE.md, the master spec, the Part D spec and part-d.md; resume from the first unchecked item. `git merge main` first. Edit only web/ files.

Build:
1. Queue page: lanes (Nurse now, L1–L5), WebSocket hook with a mock event source, layout-animated rows, overdue glow, "Replay a day" control, simulation side panel (FCFS vs Nexus with the honest level-5 cost), animated two-track timeline from timeline_sample.
2. Lab page: model zoo cards, blend comparison table, global SHAP summary, surrogate tree in React Flow with fidelity, EBM shape charts, conformal coverage, PDP curves.
3. Model card page (react-markdown, sticky contents), Batch page (CSV drag-and-drop → upload → summary → download), Audit page (chain-valid indicator).
4. Landing sections 5–7 (explainability, queue impact racing bars, responsibility) and the footer disclaimer.
5. Command palette (cmdk), focus mode, role switch (nurse/doctor), motion-level switch, theme switch, language switch with en and hi JSON (use docs/i18n/*.json from Part C if present).
6. Responsive pass at 360/768/1024/1440: sidebar → bottom tab bar, console result as a bottom sheet on phones. Accessibility pass: keyboard-only run through the console, visible focus, contrast AA in both themes.
7. Playwright e2e/console.spec.ts on mocks per the spec.

Green build/test/lint/e2e. Commit, push, update progress. Report what's left in Wave 3.
```

---

## Phase 4 — switch to the real API, budgets, open the Part D pull request (last in the merge order)

```
You are Laptop D on branch part-d/frontend. Parts A, C and B should now be merged into main. Read CLAUDE.md, the master spec (Sections 6, 8, 13), the Part D spec ("Mocks and the switch", "Performance budgets", "Acceptance") and part-d.md.

1. `git merge main`. Set up the backend locally following the root README (venv, data folder, `python -m nexus train` if models are missing, `python -m nexus serve`).
2. Set VITE_USE_MOCKS=false and VITE_API_URL=http://localhost:8000. Go through every page against the real API and fix every mismatch on the frontend side. If the backend is wrong, write the exact problem (endpoint, expected vs actual JSON) into part-d.md and tell me; don't edit backend files.
3. Run all 8 demo cases on /console and compare with master Section 12.
4. Budgets: bundle report per route saved to docs/, Lighthouse desktop on /console (Performance ≥ 90, Accessibility ≥ 95) and on / (Performance ≥ 75), saved to docs/. Fix what misses.
5. Playwright against the real backend, green. Test on a phone over the LAN (vite --host) and with Wi-Fi off on this laptop.
6. Tick every acceptance item in part-d.md with evidence. Open a PR part-d/frontend → main with gh: title "Part D: motion UI frontend", body with pages, budgets, Lighthouse scores, test results. Squash-merge when CI is green, then tell me to notify Laptop A that integration can start.
```

---

## Phase 5 — demo polish (on main)

```
You are Laptop D. Laptop A is integrating on main. Read master spec Section 12 (demo script) and part-d.md.
1. `git checkout main && git pull`, run backend + frontend, walk through the full demo script end to end exactly as a judge would see it, timing each step (target ≈ 5 minutes).
2. Fix visual or flow problems on branch fix/d-<name> with small PRs: anything that stutters, shifts, takes over 1 s on the console, reads unclearly, or breaks on the projector resolution (test 1920×1080 and 1366×768).
3. Add a "Demo mode" toggle in the command palette that pre-loads the 8 cases in order and shows keyboard hints on screen.
4. Record a 60-second screen capture of the landing scroll and the console flow as a backup in case the venue network or projector fails (save outside the repo).
```

---

## Phase 6 — on site: surprise requirements

```
You are Laptop D at the venue. New requirement from the judges:

<PASTE THE REQUIREMENT TEXT EXACTLY>

git pull and read Laptop A's plan in docs/progress/onsite.md. Do only the Part D items, on branch onsite/<short-name>-d. Prefer reusing existing components and pages; keep the console fast. Update types.ts if the contract changed, add a Vitest test for any new component, run the Playwright flow, PR, merge when green, tell me when done.
```
