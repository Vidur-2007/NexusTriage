# Part C: language understanding, red-flag lexicon, queue simulation, optional LLM (Laptop C)

Branch `part-c/language-sim`. Read `00-MASTER-SPEC.md` first.

You turn a messy multilingual complaint plus the conditions and medicines columns into structured evidence: which red flags are present (with the exact words and the context rule that justified them), which level-1 signs are described, the patient context (diabetic, on insulin, pregnant, postpartum, on chemo…), fever duration, the complaint category and department hint, and a resource estimate. Red flags are almost the whole emergency detector (only 69 of 855 emergencies are driven by vitals alone), and red-flag F1 is 10% of the score, so this part moves the hidden score more than any other single piece. You also own the wait-time simulation and the optional LLM layer.

## Files you own

```
FULL_CODE/backend/nexus/text/   (__init__.py exports analyse; normalise.py; script.py; shorthand.py; context.py; lexicon.py; context_rules.py; negation.py; duration.py; category.py; resources.py; signs.py)
FULL_CODE/backend/nexus/sim/    (__init__.py exports simulate; queue_model.py; replay.py)
FULL_CODE/backend/nexus/llm/    (__init__.py; providers.py; guard.py)   — Wave 3
FULL_CODE/backend/config/lexicon/RF_*.yaml (30 files)
FULL_CODE/backend/config/text/{junk.yaml,shorthand.yaml,conditions.yaml,medicines.yaml,negation.yaml,categories.yaml,resources.yaml,signs.yaml}
FULL_CODE/backend/config/{sim.yaml,llm.yaml}
FULL_CODE/backend/reports/{lexicon_eval.json,fairness_language.json,simulation.json}
FULL_CODE/backend/tests/text/  FULL_CODE/backend/tests/sim/
FULL_CODE/docs/progress/part-c.md  FULL_CODE/docs/i18n/  FULL_CODE/docs/qa-language.md
```

## What the data looks like (from the pack deep read, 14 Dec)

- Complaints ≤ 178 characters. English, Hinglish, transliterated Hindi, 4.9% Devanagari, ~1% emoji. Telugu, Tamil, Bengali and Marathi appear **only in Latin letters** (e.g. "5 gantala mundu paamu karichindi" = snakebite 5 hours ago in Telugu; "amar 5 din dhore phora hoyechhe" = Bengali boil).
- Clerk shorthand: "c/o fever x3d", "b4", "pt", "h/o", "k/c/o", "SOB", "LOC", ALL CAPS, repeated letters ("problemmmm"), "!!", "??".
- Children's complaints are in the parent's voice; sick adults' by a relative ("my father has difficulty in breahting for 3 days").
- Atypical wording carries real emergencies: chest pain as "bechaini, pet mein gas, pasina", "ghabrahat", "seene mein jalan". This is the biggest missed bucket (76 of the baseline's 381 missed emergencies).
- Conditions vocabulary is small: ~8 forms of "none" ("koi nahi", "0", "nil", "-"), ~7 forms each of HTN ("BP", "bp high", "BP ki bimari") and diabetes ("sugar", "DM2", "T2DM", "madhumeh", "sugar ki bimari"), plus "dama" (asthma), TB, thyroid.
- Medicines: generics plus fictional brands: "Glucochand 500", "Glucochand-G1" (diabetes), "Telmichand-40", "Amlochand 5" (BP), "Thyrochand 75", "pump"/"saans wala pump" (inhaler), glimepiride (sulfonylurea), insulin. A ~40-entry map covers it.
- `PREGNANCY_BLEEDING` cannot be gated on `pregnant == Y`: 9 of 37 cases are postpartum and recorded N/unknown ("prasav ke baad", "after delivery"). ECLAMPSIA and REDUCED_FETAL_MOVEMENT are always `Y` in train.
- The baseline has no keywords for 14 codes: ECLAMPSIA, REDUCED_FETAL_MOVEMENT, SEVERE_DEHYDRATION, CHILD_DANGER_SIGNS (94 train cases), SEPSIS, MENINGITIS, DENGUE_WARNING (49), PSYCHOSIS_AGITATION, DKA, HYPOGLYCAEMIA, HEAT_STROKE, ACUTE_ABDOMEN, TESTICULAR_TORSION, HIGH_FEVER_INFANT (vitals only).
- Baseline misses by code: CHEST_PAIN_CARDIAC 76, DENGUE_WARNING 38, CHILD_DANGER_SIGNS 35, ACUTE_ABDOMEN 29, PREGNANCY_BLEEDING 29, ALTERED_SENSORIUM 25, STROKE 22, SEPSIS 21, SEVERE_DEHYDRATION 20, SUICIDAL 20. Work in this order.

Mine `intake_train.csv` + `train_labels.csv` for phrases: for each code, list the complaints of the fit-period rows (3–22 Aug) that carry it, extract frequent n-grams that are rare in rows without it, and review them by hand. **Never mine the holdout week (23–29 Aug)**; it is how we measure.

## Pipeline inside `analyse(rec, cfg) -> TextAnalysis`

1. **`normalise.py`** — `normalise_with_offsets(text) -> (normalised, offsets)` where `offsets[i]` is the index in the original string of normalised char `i` (B uses this to highlight SHAP n-grams; lexicon spans are reported in original coordinates). Steps: NFKC, strip emoji (keep a list of emoji seen; 🤮 → "vomit", 🩸 → "blood" via a small map), lowercase, collapse 3+ repeated letters to 2, expand shorthand from `shorthand.yaml` ("c/o" → "complains of", "x3d" → "for 3 days", "b4" → "before", "sob" → "breathless", "loc" → "loss of consciousness", "pt" → "patient", "h/o", "k/c/o"), punctuation to spaces, collapse whitespace.
2. **`script.py`** — detect Devanagari by Unicode range and transliterate to Latin with `indic-transliteration` (ITRANS/HK → simplified Hinglish spelling, then a small respelling map so "बुखार" matches "bukhar"). Language guess: Devanagari → `hi-deva`; else score marker words per language from a small YAML (te: "ledu", "undi", "noppi", "jvaram", "karichindi"; ta: "illa", "vali", "kaichal"; bn: "amar", "hoyechhe", "byatha", "jor"; mr: "aahe", "dukhta", "taap"; hinglish: "hai", "se", "mein", "nahi") → highest wins, `en` if mostly English words, `unknown` otherwise.
3. **`context.py`** — `ContextFlags` from age, sex, pregnant, `known_conditions`, `current_medications` and complaint words, via `conditions.yaml` and `medicines.yaml` (diabetic, on_insulin_or_sulfonylurea: insulin, glimepiride, gliclazide, glibenclamide, "Glucochand-G1"…; hypertensive; asthma_copd incl. "dama", "pump"; on_chemotherapy incl. "chemo", "cancer ki dawai"; postpartum from "delivery ke baad", "prasav", "after delivery", "c-section" within weeks; heat_exposure from "dhoop", "garmi", "loo lag gayi", "khet mein dhoop"). `age_band` per contract.
4. **`negation.py`** — NegEx-style: cues "no", "not", "nahi", "nahin", "na", "ledu", "illa", "nai", "without", "denies" negate a lexicon hit within a 3-token window (before for English cues, after for Hindi/Telugu/Tamil post-positions: "bukhar nahi hai"). Negated hits are dropped and listed in `negated`.
5. **`duration.py`** — `fever_days`: parse "3 din", "4 days", "x3d", "teen din", "since morning" (0.5), "kal se" (1), "parso se" (2), "ek hafte" (7), "2 weeks", "10 din", Telugu "moodu rojulu", Tamil "moonu naal", Bengali "tin din", when a fever word is present. Number words in Hindi/English/Telugu/Tamil/Bengali 1–15.
6. **`lexicon.py`** — fuzzy phrase matching with `rapidfuzz` (partial_ratio ≥ 90 for phrases ≥ 6 chars, exact token match for short ones) plus `jellyfish` metaphone keys for common misspellings. Returns raw hits with spans.
7. **`context_rules.py`** — turns raw hits into `flags` (emit) or `candidate_flags` (features only), implementing each code's primer definition. Key rules:
   - DENGUE_WARNING: fever present, `fever_days` in 2–7 (or unknown but "kai din se"), no other source word (loose motions, burning urine, discharge, RLQ/pelvic pain, jaundice), plus a warning sign (abdominal pain, vomiting everything, gum/nose bleeding, black stool, lethargy/restlessness, giddiness). Gum bleeding without fever → Dental hint, no flag.
   - CHEST_PAIN_CARDIAC: chest pain/pressure/heaviness/tightness not clearly from injury, cough or meals; OR cardiac-equivalent (ghabrahat/uneasiness/bechaini + sweating/breathlessness/epigastric "gas") in a diabetic or age ≥ 50. "gas after spicy food" in a 30-year-old → no flag.
   - MENINGITIS vs SEIZURE: fever + neck stiffness any age, or fever + confusion under 15 → MENINGITIS; fit with fever at 6 months–5 years, only sleepy after → SEIZURE.
   - SEPSIS: fever + cold limbs/clammy/very little urine (any age); fever + confusion at ≥ 15 without neck stiffness; any fever while on chemo.
   - CHILD_DANGER_SIGNS: age < 5 and (unable to drink/breastfeed, "doodh nahi pee raha", "kuch nahi pee raha", vomiting everything, lethargic/unconscious, convulsions).
   - HYPOGLYCAEMIA: `on_insulin_or_sulfonylurea` + sweating/shaking/odd behaviour/confusion. DKA: diabetic + very high sugar + vomiting/abdominal pain/deep fast breathing/drowsiness.
   - PREGNANCY_BLEEDING: pregnant OR postpartum + vaginal bleeding/heavy bleeding. ECLAMPSIA: (pregnant > 20 weeks or postpartum) + severe headache/blurred vision/upper-abdominal pain/swelling/fits. REDUCED_FETAL_MOVEMENT: pregnant + "baby hil nahi raha", "movement kam".
   - HEAT_STROKE: heat exposure + very hot body + confusion/collapse (not sepsis/meningitis).
   - SCORPION_STING: sting + systemic sign, or any sting under 15. SNAKEBITE: any snakebite (saanp, paamu, pambu, shaap, "snake bite").
   - SUICIDAL: self-harm intent; poisoning "after a quarrel"/"jeena nahi chahta" → POISONING + SUICIDAL.
   - TRAUMA_MAJOR vs simple fracture: high-energy mechanism, fall from height, head injury with blackout/vomiting/confusion → flag; simple slip with one swollen limb → injury category, no flag.
   - Each rule lives in the code's YAML as parameters (required co-terms, excluded terms, age range, context requirement) and one small Python predicate per code in `context_rules.py`. The `context_rule` string explains what fired.
8. **`signs.py`** — `level1_signs` from phrases: unresponsive ("hosh nahi", "behosh", "no response", "spruha ledu"), convulsing now ("abhi bhi jhatke", "still fitting"), gasping/blue lips ("hoth neele"), shock (collapse + cold clammy + weak fast pulse), massive bleeding ("khoon ruk nahi raha"), severe anaphylaxis (throat closing/collapse after sting/food/drug), needs drug now (pesticide + frothing/secretions; diabetic low sugar + confused/drowsy). Be conservative: these force Level 1.
9. **`category.py`** — `complaint_category`, `specialty_locked`, `dept_hint` from `categories.yaml` keyword groups (eye: aankh, "eye flu", chashma, motiyabind; ENT: kaan, gala, tonsil, naak se khoon; dental: daant, masoode; skin: khujli, daad, chhale, safed daag; injury: chot, giraa, moch, haddi; surgical: phoda, ghav, kutte ne kaata, pathri, hernia, bawaseer; obg: pregnancy, period, safed pani; psych: neend nahi, ghabrahat without physical signs, udaas; chest_tb: "2 hafte se khansi", TB; cardiac_stable: exertional breathlessness + leg swelling; admin: certificate, refill, report dikhana, "dawai continue"). Mirrors primer Section 5 and `departments.csv`.
10. **`resources.py`** — `resource_estimate` (0, 1, 2) from `resources.yaml`: complaint type → expected resource kinds per primer Section 3D (fever needing blood tests → lab = 1; UTI → urine test = 1; sprain → X-ray = 1; cut needing stitches → procedure = 1; boil → drainage = 1; dog scratch → vaccine = 1; kidney-stone pain → lab + imaging + IM analgesia = 2+; appendicitis-type → lab + ultrasound = 2+; TB work-up → sputum + X-ray = 2; adult diarrhoea needing IV → 2; common cold/acidity/chronic pain/scabies/glasses/refill/certificate → 0). `resource_evidence` lists the kinds.

`analyse` must take < 5 ms per record on average (precompile matchers at import; cache per config hash).

## Lexicon files (`config/lexicon/RF_<CODE>.yaml`)

```yaml
code: RF_SNAKEBITE
definition: "Any snakebite (even without symptoms yet)"   # copied from red_flag_codes.csv
phrases:
  en: ["snake bite", "snakebite", "bitten by snake", "snake bit"]
  hinglish: ["saanp ne kaata", "saap ne kata", "saanp ka kaatna", "kide ne kaata khet mein"]
  hi-deva: ["साँप ने काटा", "सांप ने काटा"]
  te-latn: ["paamu karichindi", "pamu kattindi"]
  ta-latn: ["pambu kadichiruchu", "paambu kadi"]
  bn-latn: ["shaap kamreche", "sap e kamrache"]
  mr-latn: ["saap chavla"]
requires: []          # co-terms any-of, e.g. ["fever"] for dengue
excludes: []          # e.g. ["brushing"] for gum bleeding
age_min: null
age_max: null
context: null         # e.g. "on_insulin_or_sulfonylurea"
emit_threshold: 1.0   # lexicon-only codes emit directly; set lower to keep as candidate
examples_positive: ["5 gantala mundu paamu karichindi"]
examples_negative: []
```

The non-Hindi phrases above are starting guesses, not verified vocabulary. Keep a phrase only if it matches real complaints in the fit period or a team member who speaks the language confirms it.

All 30 codes get a file, even HIGH_FEVER_INFANT (which A's rules set from vitals; the lexicon adds "3 hafte ka baccha bukhar" style cases as candidates). `tests/text/test_lexicon_examples.py` runs every `examples_positive` / `examples_negative` line.

## Lexicon evaluation (`reports/lexicon_eval.json`)

A script `python -m nexus.text.evaluate` computes per-code precision, recall and F1 of `flags` (and of `flags ∪ candidate_flags`) on the fit period and, separately, on the holdout. Targets on the holdout: micro-F1 of emitted flags ≥ 0.70; precision ≥ 0.85 for every code with ≥ 10 cases (flags force Level 2, so a false flag costs over-triage). Also report the emergency recall you get from "any emitted flag" alone, and list the 30 most common missed-emergency complaints for the next lexicon pass.

## Language fairness (`reports/fairness_language.json`)

Emergency recall of "any flag" and of the full pipeline (once merged) by detected language. If a language is > 5 points below English, add phrases for it first.

## Queue simulation (`nexus/sim/`)

`simulate(arrival_log, levels, cfg) -> SimResult`:
- Discrete-event simulation (SimPy, or a heap-based loop; it is 2 servers and a priority queue). Doctors = `sim.yaml: doctors` (2), OPD start 08:00, `consult_minutes` from `arrival_log.csv` as given.
- `fcfs` policy must reproduce `fcfs_consult_start_ts` exactly for every visit (test). This proves the simulator matches the organisers' FCFS model.
- `nexus` policy: non-preemptive priority by level (1 highest), ABSTAIN treated per `sim.yaml` (default: priority between 1 and 2, "nurse now"), FIFO within a level, optional aging so a level-5 patient's wait is bounded (report both with and without aging).
- Outputs per contract: emergency median/p90 wait, all-patients p90, median wait by level, and a `timeline_sample` for one day (for D's replay animation). Also report the cost to mild patients honestly: how much longer level-5 patients wait.
- Run on the holdout week with true labels (upper bound), with our predictions (realistic), and on the train median (FCFS emergency median wait was 25 min, mean 34, all-patient p90 94 min). Save `reports/simulation.json`.
- `replay.py` helper used by A's `POST /api/queue/replay`: yields `(sim_time, IntakeRecord)` for a chosen date in arrival order.

## Optional LLM layer (`nexus/llm/`, Wave 3, off by default)

Outside the decision path. `LLM_ENABLED=false` in `policy.yaml` for every scored run. Providers: Groq (free tier; check the console limits page on the day, reports of cuts to 10 RPM / 100 RPD from 14 Dec), Gemini (free tier content is used by Google to improve products, so send only synthetic data; pick the current Flash model in AI Studio on the day), Ollama local fallback. Uses: translate `explanation.reasons` to Hindi/Telugu for the nurse, Q&A over `triage_primer.md` with citations to section numbers, Whisper voice intake (Groq). Guard rails: 1.5 s timeout, JSON-schema-checked output, cache, keys only in `.env`, if both fail the UI simply hides the feature. The LLM may only translate or answer questions; it can never change a level, a flag or a department.

## Tests (`tests/text/`, `tests/sim/`)

- Normaliser: shorthand expansions, Devanagari → Latin, emoji stripping, offsets map back to the original correctly (property test with Hypothesis on random strings).
- Negation: "bukhar nahi hai" → no fever; "no chest pain" → no flag.
- Duration: 20 phrasings → expected days.
- Context: condition/medicine strings from the data → expected flags.
- Context rules: one positive and one negative case per code (e.g. gum bleeding + 4-day fever → DENGUE; gum bleeding while brushing, no fever → Dental hint, no flag).
- Lexicon examples file-driven test.
- `analyse` on the 8 demo-case complaints gives the flags in master Section 12.
- Simulation: FCFS reproduces `fcfs_consult_start_ts`; priority policy never makes an emergency wait longer than under FCFS on the same day (sanity check on a sample day).
- Speed: `analyse` on 1,000 rows < 5 s.

## Waves

- Wave 1 (Phases 1–2): normaliser with offsets, script/language, shorthand, context map, negation, duration, all 30 lexicon files with context rules, level-1 signs, category + dept hint, `lexicon_eval.json`.
- Wave 2 (Phase 3): resource estimate, queue simulation + replay + `simulation.json`, language fairness, second lexicon pass on the misses list.
- Wave 3: LLM layer (translation, primer Q&A, voice), Devanagari UI strings for D (send D a JSON of translated labels).

## Acceptance for merging `part-c/language-sim`

- Holdout: emitted-flag micro-F1 ≥ 0.70 and per-code precision ≥ 0.85 (codes with ≥ 10 cases), in `lexicon_eval.json`.
- With B's stub and your real `analyse`, the full pipeline's holdout primary score beats A's stub-only number (record both in the PR).
- FCFS simulation reproduces the log exactly; `simulation.json` committed.
- All tests green; mypy strict clean; `analyse` < 5 ms average.
- Merge before B (B retrains on your features right after).
