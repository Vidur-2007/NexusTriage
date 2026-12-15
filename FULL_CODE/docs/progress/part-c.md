# Part C progress: language, lexicon, queue simulation, LLM (branch `part-c/language-sim`)

Owned by Part C. Source: `docs/specs/03-PART-C-LANGUAGE-SIM-SPEC.md` ("Waves", "Acceptance").

## Phase 0: setup (15 Dec)
- [x] Branch `part-c/language-sim` fast-forwarded to main `81912fe` (Part A merged)
- [x] venv in `FULL_CODE/backend/.venv` (Python 3.12); `requirements.txt` already pins rapidfuzz 3.14.7,
  jellyfish 1.3.0, indic-transliteration 2.3.117, simpy 4.1.2, hypothesis 6.174.1
- [x] Pack data in `FULL_CODE/data/` (gitignored, never committed)
- [x] Read the master spec, Part C spec, primer Sections 3–7 and `red_flag_codes.csv`; skimmed how A's
  `rules.py` (`text.flags` → L2 floor, `text.level1_signs` → L1), `departments.py` (`complaint_category`,
  `specialty_locked`, `dept_hint`) and B's `features.py` (flags, candidate flags, context, `fever_days`,
  `resource_estimate`, language) use `TextAnalysis`
- [x] Stub pipeline green: pytest 244 passed + 1 xfail (demo case 5 waits on RF_SNAKEBITE); holdout
  **0.4275** (recall 0.679, flag F1 0.023), same as A's stub-only number, which is the bar to beat

### Red-flag counts (train_labels; fit = 3–22 Aug, 15,922 rows; holdout = 23–29 Aug, 5,533 rows)
Work order = baseline misses (spec) weighted by these counts. **Mine the fit period only.**
The 13 codes with ≥ 10 holdout cases (precision ≥ 0.85 required) are marked *.

| Code | fit | holdout | | Code | fit | holdout |
|---|---|---|---|---|---|---|
| CHEST_PAIN_CARDIAC* | 100 | 31 | | SEPSIS_SIGNS | 28 | 9 |
| CHILD_DANGER_SIGNS* | 69 | 25 | | SUICIDAL* | 27 | 15 |
| RESP_DISTRESS* | 60 | 11 | | PREGNANCY_BLEEDING* | 27 | 10 |
| ALTERED_SENSORIUM* | 51 | 18 | | POISONING* | 25 | 14 |
| SEIZURE* | 40 | 19 | | ACUTE_ABDOMEN* | 25 | 11 |
| DENGUE_WARNING* | 37 | 12 | | HIGH_FEVER_INFANT (vitals, A) | 20 | 5 |
| SEVERE_DEHYDRATION* | 34 | 12 | | ANAPHYLAXIS | 14 | 5 |
| STROKE_SIGNS* | 33 | 10 | | ECLAMPSIA_SIGNS | 13 | 2 |
| SEVERE_BLEEDING | 32 | 3 | | REDUCED_FETAL_MOVEMENT | 10 | 0 |
| TRAUMA_MAJOR* | 32 | 14 | | 9 rarer codes (≤ 9 fit each) | 48 | 19 |
| SNAKEBITE | 28 | 9 | | **Total flags** | **762** | **254** |

Emergencies: 640 in the fit period (591 carry a red flag), 215 in the holdout.

## Wave 1 (Phases 1–2)
- [ ] normaliser with offsets
- [ ] script/language
- [ ] shorthand
- [ ] context map
- [ ] negation
- [ ] duration
- [ ] all 30 lexicon files with context rules
- [ ] level-1 signs
- [ ] category + dept hint
- [ ] `lexicon_eval.json`

## Wave 2 (Phase 3)
- [ ] resource estimate
- [ ] queue simulation + replay + `simulation.json`
- [ ] language fairness
- [ ] second lexicon pass on the misses list

## Wave 3
- [ ] LLM layer (translation, primer Q&A, voice)
- [ ] Devanagari UI strings for D (JSON of translated labels)

## Acceptance for merging
- [ ] Holdout emitted-flag micro-F1 ≥ 0.70; per-code precision ≥ 0.85 (codes with ≥ 10 cases)
- [ ] Full pipeline with B's stub beats A's stub-only holdout score (both in the PR)
- [ ] FCFS simulation reproduces the log exactly; `simulation.json` committed
- [ ] All tests green; mypy strict clean; `analyse` < 5 ms average
