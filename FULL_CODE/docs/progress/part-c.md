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
- [x] normaliser with offsets (`nexus/text/normalise.py`; Hypothesis: every offset valid, sorted, same character class)
- [x] script/language (`script.py`: ITRANS + schwa deletion + respelling; markers in `config/text/languages.yaml`)
- [x] shorthand (`config/text/shorthand.yaml`: c/o, k/c/o, h/o, sob, loc, pt, x3d, 2hrs, 3wk, 8mo; emoji map)
- [x] context map (`context.py`; `conditions.yaml` / `medicines.yaml` list every distinct value in the pack, plus complaint words)
- [x] negation (`negation.py`, `config/text/negation.yaml`: pre/post cues, clause breaks, terminators, pseudo-negations)
- [x] duration (`duration.py`, `config/text/duration.yaml`: 21 phrasings tested, 5 languages)
- [x] all 30 lexicon files with context rules (Phase 2; each with real fit-period examples, BURNS has one real case + two marked `examples_constructed_positive`)
- [x] level-1 signs (`signs.py`, `config/text/signs.yaml`: 62/69 fit L1 cases carry a sign, the other 7 are junk text or vitals-only; no sign fires on any non-L1 fit case)
- [x] category + dept hint (`category.py`, `config/text/categories.yaml`: A's router + B's stub give 0.967 department accuracy on fit L3–5, 0.983 on non-junk text)
- [x] `lexicon_eval.json` (`python -m nexus.text.evaluate` -> `reports/lexicon_eval.json`)
- [x] mining script (`python -m nexus.text.mine RF_X [--misses] [--false]`, fit period only; refuses frames reaching the holdout)

### Phase 1 results (15 Dec)
Engine: one vocabulary of every phrase (lexicon triggers, `config/text/concepts.yaml`, context words), matched
exactly, with doubled letters squeezed, fuzzily (window ratio ≥ 90 for ≥ 6 chars) and by metaphone; fuzzy and
metaphone windows also need a token-by-token check (same first letter, close spelling). Spans are in the
original complaint (Devanagari included). Each `RF_*.yaml` has routes (trigger, requires, excludes, age, sex,
context, fever days). A trigger whose routes all fail becomes a candidate flag with the reason (a feature for B).
Tuned on the fit period only; the holdout was first scored after the last change.

Holdout (23–29 Aug, `reports/lexicon_eval.json`, flags from `analyse` alone):

| Code | support | TP | FP | FN | P | R | F1 |
|---|---|---|---|---|---|---|---|
| CHEST_PAIN_CARDIAC | 31 | 27 | 0 | 4 | 1.00 | 0.87 | 0.93 |
| CHILD_DANGER_SIGNS | 25 | 22 | 0 | 3 | 1.00 | 0.88 | 0.94 |
| ALTERED_SENSORIUM | 18 | 17 | 2 | 1 | 0.89 | 0.94 | 0.92 |
| SUICIDAL | 15 | 14 | 0 | 1 | 1.00 | 0.93 | 0.97 |
| DENGUE_WARNING | 12 | 10 | 2 | 2 | **0.83** | 0.83 | 0.83 |
| SEVERE_DEHYDRATION | 12 | 10 | 0 | 2 | 1.00 | 0.83 | 0.91 |
| ACUTE_ABDOMEN | 11 | 11 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| PREGNANCY_BLEEDING | 10 | 8 | 0 | 2 | 1.00 | 0.80 | 0.89 |
| STROKE_SIGNS | 10 | 9 | 0 | 1 | 1.00 | 0.90 | 0.95 |
| SEPSIS_SIGNS | 9 | 9 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| SNAKEBITE | 9 | 8 | 0 | 1 | 1.00 | 0.89 | 0.94 |
| ANAPHYLAXIS | 5 | 5 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| **12 lexicon codes (micro)** | 167 | 150 | 4 | 17 | 0.97 | 0.90 | **0.93** |
| **All 30 codes (micro)** | 254 | 150 | 4 | 104 | 0.97 | 0.59 | **0.735** |

Fit period: all-codes micro F1 0.746 (P 1.00), 12 codes F1 0.978. "Any emitted flag" recall on true
emergencies: 0.595 holdout (0.608 fit), and 98.5 % of flagged rows are emergencies. `analyse`: ~1 ms/record.
Codes with ≥ 10 holdout cases and no lexicon yet: TRAUMA_MAJOR (14), POISONING (14), SEIZURE (19), RESP_DISTRESS (11).

Full pipeline, holdout, official evaluator, real `analyse` + B's stub (A's `python -m nexus run --split holdout`,
results written outside `results/`, which A owns):

| Run | Primary | Recall | Safety | Dept acc | Flag F1 | Missed emergencies |
|---|---|---|---|---|---|---|
| Official baseline | 0.4569 | 0.540 | 0.416 | 0.644 | 0.349 | 99 |
| A, B/C stubs (bar to beat) | 0.4275 | 0.679 | 0.395 | 0.524 | 0.023 | 69 |
| **C Phase 1, B stub** | **0.6134** | **0.898** | 0.509 | 0.538 | 0.745 | **22** |

Notes for other parts:
- **A:** demo case 5 (OPD-209AAQYY) now gives RF_SNAKEBITE → L2: `tests/core/test_demo_cases.py` case 5 XPASSes;
  the xfail mark can go. Department accuracy is still the stub's (no categories yet).
- **B:** `TextAnalysis` is real now: `flags`, `candidate_flags` (score 0.5, `context_rule` says why it failed),
  `context`, `fever_days`, `language`, `negated`. `normalise_with_offsets(text, cfg)` is in `nexus/text/normalise.py`.

### Phase 2 results (15 Dec)
All 30 codes have lexicons; signs, category + department hint and resource estimate are wired into `analyse`.
Primer-exact points: HYPOGLYCAEMIA needs `on_insulin_or_sulfonylurea` (insulin or any sugar tablet, as the primer
says "insulin/sugar tablets"); SCORPION any sting under 15; MENINGITIS vs febrile seizure by age (fit with only
sleepiness under 5 stays SEIZURE); SEPSIS any fever on chemo; ECLAMPSIA pregnant or postpartum; HIGH_FEVER_INFANT
from a reported fever under 3 months (A's vital rule covers measured temperature). Every route that fails becomes a
candidate flag (score 0.5, with the reason), never an emitted flag. Tuned on the fit period; holdout scored once.

Holdout (`reports/lexicon_eval.json`, flags from `analyse` alone):

| Code | support | TP | FP | FN | P | R | F1 |
|---|---|---|---|---|---|---|---|
| CHEST_PAIN_CARDIAC | 31 | 27 | 0 | 4 | 1.00 | 0.87 | 0.93 |
| CHILD_DANGER_SIGNS | 25 | 22 | 0 | 3 | 1.00 | 0.88 | 0.94 |
| SEIZURE | 19 | 17 | 0 | 2 | 1.00 | 0.89 | 0.94 |
| ALTERED_SENSORIUM | 18 | 17 | 2 | 1 | 0.89 | 0.94 | 0.92 |
| SUICIDAL | 15 | 14 | 0 | 1 | 1.00 | 0.93 | 0.97 |
| POISONING | 14 | 9 | 0 | 5 | 1.00 | 0.64 | 0.78 |
| TRAUMA_MAJOR | 14 | 14 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| DENGUE_WARNING | 12 | 10 | 2 | 2 | **0.83** | 0.83 | 0.83 |
| SEVERE_DEHYDRATION | 12 | 10 | 0 | 2 | 1.00 | 0.83 | 0.91 |
| ACUTE_ABDOMEN | 11 | 11 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| RESP_DISTRESS | 11 | 11 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| PREGNANCY_BLEEDING | 10 | 8 | 0 | 2 | 1.00 | 0.80 | 0.89 |
| STROKE_SIGNS | 10 | 9 | 0 | 1 | 1.00 | 0.90 | 0.95 |
| SEPSIS_SIGNS | 9 | 9 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| SNAKEBITE | 9 | 8 | 0 | 1 | 1.00 | 0.89 | 0.94 |
| ANAPHYLAXIS, HIGH_FEVER_INFANT | 5 + 5 | 10 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| DKA, SCORPION, EYE, SEVERE_BLEEDING | 3 each | 10 | 0 | 2 | 1.00 | 0.83 | 0.91 |
| PSYCHOSIS, ECLAMPSIA, TORSION | 2 each | 6 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| BURNS_MAJOR | 2 | 0 | 0 | 2 | – | 0.00 | 0.00 |
| HEAT_STROKE, HYPOGLYCAEMIA, MENINGITIS, THUNDERCLAP | 1 each | 4 | 0 | 0 | 1.00 | 1.00 | 1.00 |
| **All 30 codes (micro)** | 254 | 226 | 4 | 28 | 0.983 | 0.890 | **0.934** |

Fit period: micro F1 0.981 (P 0.999, R 0.963). "Any emitted flag" recall on true emergencies 0.814 holdout
(0.891 fit). `analyse` 1.6 ms/record.

| Run (holdout, official evaluator) | Primary | Recall | Safety | Dept acc | Flag F1 | Missed |
|---|---|---|---|---|---|---|
| Official baseline | 0.4569 | 0.540 | 0.416 | 0.644 | 0.349 | 99 |
| A, B/C stubs | 0.4275 | 0.679 | 0.395 | 0.524 | 0.023 | 69 |
| C Phase 1, B stub | 0.6134 | 0.898 | 0.509 | 0.538 | 0.745 | 22 |
| **C Phase 2, B stub** | **0.7030** | **0.954** | 0.539 | **0.957** | **0.934** | **10** |

Notes for other parts:
- **A:** `tests/core/test_departments.py` builds its `TextAnalysis` from `analyse()` on the fixture complaint
  "knee pain for 2 months", which is now (correctly) `injury`, locked, hint Orthopaedics; 8 router cases that
  override only `complaint_category` now route to Orthopaedics. Fix in A's helper `analysis()`: start the update
  from `{"complaint_category": "", "specialty_locked": False, "dept_hint": None}` (checked on a copy: 18/18 pass).
  Demo case 5 XPASSes; the xfail can go. Infants < 3 months get `dept_hint` Paediatrics and are never locked,
  because the router also locks by category name.
- **B:** new features: `level1_signs`, `complaint_category`, `specialty_locked`, `dept_hint`, `resource_estimate`
  (0/1/2) with `resource_evidence` ("kind (work-up): 'words'"), and candidates for all 30 codes.

## Wave 2 (Phase 3)
- [x] resource estimate (`resources.py`, `config/text/resources.yaml`: work-up → resource kinds; 0.909 agreement with the level on non-amber fit L3–5 rows)
- [ ] queue simulation + replay + `simulation.json`
- [ ] language fairness
- [x] second lexicon pass on the misses list (fit period: 70 of 72 text misses are junk text or vitals-only emergencies without a flag label; the 2 real ones fixed)

## Wave 3
- [ ] LLM layer (translation, primer Q&A, voice)
- [ ] Devanagari UI strings for D (JSON of translated labels)

## Acceptance for merging
- [ ] Holdout emitted-flag micro-F1 ≥ 0.70 (**0.934 ✓**); per-code precision ≥ 0.85 for codes with ≥ 10 cases (all ✓ except DENGUE_WARNING 0.83: 2 FP in 12, not tuned on the holdout)
- [x] Full pipeline with B's stub beats A's stub-only holdout score: **0.7030** vs 0.4275 (Phase 2)
- [ ] FCFS simulation reproduces the log exactly; `simulation.json` committed
- [ ] All tests green (Part C's are; 8 of A's `tests/core/test_departments.py` cases fail, see Phase 2 notes); mypy strict clean ✓; `analyse` 1.6 ms average ✓
