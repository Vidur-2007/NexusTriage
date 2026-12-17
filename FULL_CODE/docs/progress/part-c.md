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
- [x] queue simulation + replay + `simulation.json` (`nexus/sim/`: heap-based 2-doctor model; FCFS reproduces `fcfs_consult_start_ts` for all 30,327 visits; Nexus = non-preemptive priority, ABSTAIN between 1 and 2, FIFO within level, optional aging; `replay.replay_day` for A's replay endpoint; `python -m nexus.sim.report`)
- [x] language fairness (`python -m nexus.text.fairness` → `reports/fairness_language.json`; language markers mined from the fit period; fit labelled-flag recall 100% in every language, so no phrase additions)
- [x] second lexicon pass on the misses list (fit period: 70 of 72 text misses are junk text or vitals-only emergencies without a flag label; the 2 real ones fixed)

## Wave 3
- [x] LLM layer: translation of reasons (hi/te) and primer Q&A with section citations (`nexus/llm/`, `config/llm.yaml`); voice (Whisper) not built
- [x] UI label translations for D: `docs/i18n/{en,hi,te}.json` (110 keys; D's 37 existing keys plus levels, departments, queue, simulation, LLM)

### Phase 3 results (16 Dec)
Queue simulation, holdout week 23–29 Aug (5,533 visits, 215 true emergencies; 2 doctors from 08:00, the organisers'
consult times). Waits in minutes, grouped by the TRUE level in every scenario (`reports/simulation.json`):

| Scenario | Emergency median | Emergency p90 | All-patient p90 | L1 / L2 / L3 / L4 / L5 median | L5 extra median vs FCFS |
|---|---|---|---|---|---|
| FCFS (organisers' model) | 21.2 | 87.9 | 95.2 | 49.3 / 19.5 / 24.2 / 29.0 / 29.3 | – |
| Nexus, true labels (upper bound) | 0.3 | 0.7 | 145.4 | 0.2 / 0.3 / 0.3 / 1.4 / 117.4 | +88.1 |
| Nexus, true labels + aging | 0.2 | 0.6 | 96.9 | 0.3 / 0.2 / 0.6 / 22.2 / 60.1 | +30.8 |
| Nexus, pipeline predictions | 0.3 | 0.9 | 113.6 | 0.2 / 0.3 / 0.8 / 29.1 / 30.1 | +0.8 |
| Nexus, predictions + aging | 0.3 | 0.9 | 104.5 | 0.3 / 0.3 / 10.9 / 29.1 / 30.1 | +0.8 |

Fit period FCFS check: emergency median 25.6, all-patient p90 94.1 (spec: 25 and 94). The "predictions" rows use
B's stub, which predicts no Level 5 (4,298 of 5,533 are Level 4, 607 ABSTAIN), so mild patients barely pay; re-run
`python -m nexus.sim.report` after B merges. Aging: rank falls by one per 30 min waited, never above Level 3.

Language fairness (`reports/fairness_language.json`). Emergency recall by detected language; "labelled" = only
emergencies whose label carries a red flag; pipeline = Level 1–2 or ABSTAIN (B stub).

| Language | Fit n_E | Fit any-flag | Fit labelled | Fit pipeline | Holdout n_E | Holdout any-flag | Holdout labelled | Holdout pipeline |
|---|---|---|---|---|---|---|---|---|
| hinglish | 339 | 0.932 | 1.000 | 1.000 | 124 | 0.871 | 0.947 | 0.960 |
| en | 170 | 0.924 | 1.000 | 0.988 | 46 | 0.891 | 0.953 | 0.978 |
| hi-deva | 31 | 0.871 | 1.000 | 0.968 | 15 | 0.800 | 0.857 | 1.000 |
| bn-latn | 29 | 0.931 | 1.000 | 0.966 | 8 | 0.500 | 0.571 | 0.625 |
| te-latn | 20 | 0.950 | 1.000 | 1.000 | 4 | 0.250 | 0.500 | 0.750 |
| ta-latn | 14 | 0.929 | 1.000 | 1.000 | 9 | 0.556 | 0.714 | 1.000 |
| mr-latn | 12 | 0.917 | 1.000 | 1.000 | 4 | 0.750 | 1.000 | 1.000 |
| junk text | 25 | 0.000 | 0.000 | 0.800 | 4 | 0.000 | 0.000 | 1.000 |

- Fit period: only hi-deva any-flag is > 5 points below English (5.2): its 4 misses are vitals-only emergencies with
  no flag label (dry cough + fever, "BP badh gaya + chakkar", breathlessness); a phrase for them would be a false
  flag on non-emergencies, so none was added. 436 of 476 non-junk "unknown" complaints now get a language
  (fit-mined marker words in `config/text/languages.yaml`; the language is only reported, it changes no flag).
- Holdout: bn/te/ta are 24–64 points below English on 4–9 emergencies each. Not mined (holdout rule); the fit
  period shows no gap, so the next step is more regional vocabulary checked by a speaker (`docs/qa-language.md`).
- Full pipeline holdout (B stub, unchanged by Phase 3): PRIMARY **0.7030**, recall 0.9535, flag P/R 0.983/0.890.

LLM layer (`nexus/llm/`, off by default; `LLM_ENABLED` in env or `backend/.env`, else `policy.yaml`):
- `translate_reasons(reasons, "hi"|"te", cfg)` and `ask_primer(question, cfg)`; Groq → Gemini → Ollama, 1.5 s per
  call, JSON-schema guard, in-memory cache, keys only from env/.env (headers only, never logged). Returns `None`
  when unavailable so the UI hides the feature. Translations that change any number or code are rejected; Q&A
  answers may cite only the primer sections that were sent. Nothing in `nexus.pipeline` imports it (tested).
- Tested with a mock transport only: no keys or Ollama on this laptop, so no live call was made.
- **A:** to expose it, e.g. `POST /api/llm/translate {reasons, lang}` and `POST /api/llm/ask {question}` returning
  503 on `None`; health can report `nexus.llm.enabled(cfg)`.
- **D:** `docs/i18n/hi.json` and `te.json` (+ `en.json` reference) use your flat keys; Telugu needs a speaker's check.

## Acceptance for merging (checked 16 Dec at the merge commit; `git merge main`: already up to date)
- [x] Holdout emitted-flag micro-F1 ≥ 0.70: **0.934** (P 0.983, R 0.890; 226 TP, 4 FP, 28 FN) in `reports/lexicon_eval.json`.
- [~] Per-code precision ≥ 0.85 for codes with ≥ 10 holdout cases: **12 of 13 codes ✓** (11 at 1.00, ALTERED_SENSORIUM
  0.89); **DENGUE_WARNING 0.83** (10 TP, 2 FP in 12) misses by one false flag. Its fit precision is 1.00, so the fit
  period gives nothing to tighten, and tuning on the holdout FPs is not allowed. Left open, flagged in the PR.
- [x] Full pipeline with B's stub beats A's stub-only holdout score: **0.7030** vs **0.4275**
  (`results/ladder.csv` rows `20261216-004015-holdout` vs `20261215-213518-holdout`; official baseline 0.4569).
  Recall 0.9535 (was 0.6791), safety 0.5387 (0.3949), department accuracy 0.9566 (0.5239), flag F1 0.9339 (0.0233).
  `nexus run --split holdout --check-format`: format OK.
- [x] FCFS simulation reproduces `fcfs_consult_start_ts` for all 30,327 visits
  (`tests/sim/test_simulate.py::test_fcfs_reproduces_organisers_start_times_for_every_visit`); `reports/simulation.json` committed.
- [x] All tests green: 698 passed, 1 xpassed (A's demo case 5 xfail now passes); ruff ✓, ruff format ✓, mypy strict ✓.
  The 8 `tests/core/test_departments.py` failures were fixed in the test helper only (each case starts from a neutral
  category), as the user asked ("fix anything red"); no routing code changed.
- [x] `analyse` < 5 ms average: **1.60 ms** per record over 21,455 rows (`lexicon_eval.json: analyse_mean_ms`);
  `tests/text/test_analyse.py` speed test: 1,000 rows < 5 s.

## Integration notes (17 Dec)
- Added voice intake (`nexus/llm/voice.py`, Whisper on Groq, off by default) and `/api/llm/*` endpoints
  (`nexus/api/llm.py`); tests in `tests/llm/test_voice_api.py`. Still untested live (no keys on this laptop).
- B's suggested phrases (from holdout misses) checked against the fit period: none occurs there (only "aayasam",
  mostly without a flag), so none was added; they wait for a speaker's confirmation.

## Improvement round 1 (17 Dec, branch `improve/round-1`)
Everything below was chosen on fit-period data only (mined on 3–19 Aug, checked on 20–22 Aug);
the holdout was not looked at until the single retrain at the end.
- **Regional-language red-flag forms** (`config/text/translations.yaml`, loaded by `lexicon.new_vocabulary`
  and `context_rules.register`). Fit-period coverage showed **no** Bengali, Telugu, Tamil or Marathi
  example for most codes (poisoning, suicidal, trauma, dehydration, burns, scorpion, DKA, ...), so mining
  could never learn them. 18 concepts and 20 codes gained hand-written forms (not mined, not from the
  holdout). Check: all 15,922 fit-period complaints re-analysed before and after: **0 flags changed**
  (no false positive, as expected for words absent from the fit period); `tests/text/test_translations.py`
  fires each code on constructed complaints. Pending a native speaker's check.
- **Resource table** (`config/text/resources.yaml`): fit-period templates whose estimate disagreed with
  the true level (deep dog bite in Hindi, wound that bled, dirt in the eye, hearing loss, rib pain after a
  fall, breast lump, reflux, heavy periods, thirsty child with diarrhoea, regional-language sprains, Tamil
  urine burning; ear discharge no longer counts as a foreign body). Agreement of the estimate with the true
  Level 3/4/5 (0→5, 1→4, 2+→3): **83.9% → 85.8%** on 3–19 Aug, **83.4% → 85.3%** on 20–22 Aug (not mined).
  The rest of the Level 3/4 confusion is breathlessness / fever whose Level 3 comes from amber vitals
  that were not recorded; the complaint text cannot recover it (checked: "high fever" with no
  temperature is Level 3 in only 26 of 107 cases).
