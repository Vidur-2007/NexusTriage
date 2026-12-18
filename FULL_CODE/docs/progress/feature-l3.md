# Feature progress: Laptop 3 (operations, analytics, simulation, governance)

## Phase 1 (18 Dec): sim regression pin, shared ops precompute, F7 staffing what-if

**Landed (branch `feat/l3-tier2`)**
- Regression pin `backend/tests/features/test_sim_regression.py` + `sim_pins.json`: headline numbers and a SHA-256 of the whole `SimResult` (FCFS and Nexus). Cases: synthetic fixture with true levels (every day, 25 Aug, and a busy day with all 200 visits on one date so patients queue), always run; real pack 25 Aug with true levels (skipped without `data/`); `GET /api/simulation` defaults for the fixture and the pack, pinned per `versions.models` (pinned here with `stub`; a laptop with the real bundle skips until it pins, `NEXUS_UPDATE_SIM_PINS=1`).
- Shared precompute: `backend/tools/ops_precompute.py` → `backend/reports/ops_visits.csv` (gitignored), `nexus/features/l3/opsdata.py` (`load_visits` cached by mtime, on-demand day fallback). Run here: 30,327 visits over 38 days in 20.4 s with the stub models (no model binaries on this laptop; expect slower with the real bundle).
- F7: `GET /api/simulation?doctors=1..5` (default 2, in the cache key, passed through `cfg.sim`); `queue_model.run_queue` adds an `end_ts` column and `utilisation(served, doctors)` (busy / available minutes, opd_start to the last consult); `nexus/sim/staffing.py`; `GET /api/simulation/staffing?date=` (Nexus at 1–5 doctors, FCFS at 2 as reference). SimPanel: 1–5 doctors control, Recharts line chart (emergency p90, all p90, FCFS reference), utilisation line, "2 doctors is the brief; other counts are what-if" + simulated pill.

**Real vs simulated**: arrivals and consult minutes from the pack; levels from our pipeline; order and start times from the simulator; any staffing other than 2 doctors is a what-if (`simulated: true` in the API).

**Known gaps**
- `SimulatedTag` and `i18n/features/` don't exist until the scaffold lands: the panel uses a plain "simulated" pill and English text; swap to `SimulatedTag` and `i18n/features/l3-staffing.json` after merging the scaffold. `mocks/features/l3-staffing.ts` is wired by the scaffold's glob.
- Levels here come from stub models (no Level 5 at all, so `level5_median` is null); rerun the staffing table and re-pin the API case on a laptop with the real model bundle.
- Utilisation counts the OPD as open until the last consult ends (the pack has no closing time).

## Phase 2 (18 Dec): F8 OPD operations dashboard

**Landed (branch `feat/l3-tier2`)**
- `nexus/features/l3/ops.py` + `api/ops.py`: `GET /api/ops/day?date=` (arrivals, arrivals by hour, peak hour, level mix, department load, top flags, language mix, age bands, arrival modes, emergencies, abstains, FCFS vs Nexus emergency median and all-patient p90) and `GET /api/ops/overview` (38 days with split and session, weekday averages, weekday x hour heatmap). Every section carries `source`: `pack`, `pipeline` or `simulation`. `config/features/ops.yaml` (holidays, top flags, age bands).
- Precompute now writes `ops_visits.meta.json` (data dir + config hash); `load_visits` only trusts a file built from the running settings and otherwise computes the day on demand (gitignored too).
- `pages/Ops.tsx` + `pages/ops/` (day strip for all 38 days, KPI row, arrivals by hour, level mix, department load, heatmap, flags, languages, age bands, arrival modes; a source chip with a tooltip on every panel), `api/features/l3-ops.ts`, `i18n/features/l3-ops.json` (en/hi/te), `mocks/features/l3-ops.ts`.
- 25 Aug: 907 arrivals, peak 10:00 with 214; overview: 38 days, Sundays (5) and Independence Day marked; Mon average 1,142, Sun 264.

**Real vs simulated**: arrivals, hours, ages and arrival modes from the pack; levels, departments, flags and languages from our pipeline (stub models on this laptop: no Level 5); the wait KPI from the simulator (2 doctors).

**Known gaps (waiting for the scaffold)**
- `api/ops.py` is not registered in `create_app` and `/ops` has no route yet: the scaffold adds both (stub files); on merging, keep this branch's `api/ops.py` and `pages/Ops.tsx`.
- `pages/ops/useOpsT.ts` reads `i18n/features/l3-ops.json` directly; switch to `useT()` once the scaffold merges feature dictionaries. The simulation chip becomes `SimulatedTag` then.
- Hindi and Telugu text needs a native speaker's proofread.
