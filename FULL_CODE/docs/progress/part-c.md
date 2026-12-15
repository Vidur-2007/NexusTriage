# Part C progress: language, lexicon, queue simulation, LLM (branch `part-c/language-sim`)

Owned by Part C. Source: `docs/specs/03-PART-C-LANGUAGE-SIM-SPEC.md` ("Waves", "Acceptance").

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
