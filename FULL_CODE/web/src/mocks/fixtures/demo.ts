/**
 * The 8 demo cases (master spec Section 12, backend/config/demo.yaml) as mocks.
 * Cases 2 and 7 are A's example payloads verbatim; 1 and 6 start from A's pipeline examples and add what
 * B/C will supply (flags, SHAP, counterfactuals). Records for 3, 4, 5 and 8 are illustrative stand-ins
 * until the console runs against the real API (the real rows live in the gitignored data pack).
 */
import type { DemoCase, IntakeRecord, TriageResult } from '@/api/types'
import { buildResult, lexiconFlag, redFlagRule, spanOf, vitalsFor } from './build'
import abstainJson from './triage_abstain.json'
import chestPainJson from './triage_chest_pain.json'
import fahrenheitJson from './triage_fahrenheit.json'
import ruleL1Json from './triage_rule_l1.json'

/** JSON imports widen tuples and literals; A's examples are TriageResults by construction. */
const asResult = (json: unknown) => json as TriageResult
const ts = (hhmm: string) => `2026-08-25T${hhmm}:00`

const records: IntakeRecord[] = [
  {
    visit_id: 'OPD-NQZ6G5N3', arrival_ts: ts('09:12'), age_years: 19, sex: 'F', arrival_mode: 'brought by family',
    bp_systolic: 66, bp_diastolic: 40, pulse_bpm: 132, temp_c: 36.8, spo2_pct: 87,
    chief_complaint: asResult(ruleL1Json).text.original, known_conditions: null, current_medications: null,
  },
  {
    visit_id: 'OPD-4SS70U83', arrival_ts: ts('09:40'), age_years: 66, sex: 'M', arrival_mode: 'brought by family',
    bp_systolic: 160, bp_diastolic: 104, pulse_bpm: 88, temp_c: 36.9, spo2_pct: 97,
    chief_complaint: asResult(chestPainJson).text.original,
    known_conditions: 'sugar; BP', current_medications: 'glimepiride 1 mg; Amlochand 5',
  },
  {
    visit_id: 'OPD-V8J0EPC7', arrival_ts: ts('10:05'), age_years: 0, age_months: 2, sex: 'M', arrival_mode: 'brought by family',
    bp_systolic: null, bp_diastolic: null, pulse_bpm: 181, temp_c: 38.6, spo2_pct: 95,
    chief_complaint: '2 mahine ka baccha, kal raat se bukhar, doodh nahi pee raha, bahut sust hai',
    known_conditions: null, current_medications: null,
  },
  {
    visit_id: 'OPD-Q8K71VHX', arrival_ts: ts('10:31'), age_years: 34, sex: 'M', arrival_mode: 'walk-in',
    bp_systolic: 128, bp_diastolic: 82, pulse_bpm: 104, temp_c: 37.1, spo2_pct: 97,
    chief_complaint: 'polam lo paamu karichindi kaalu meeda, vaapu ga undi', known_conditions: null, current_medications: null,
  },
  {
    visit_id: 'OPD-209AAQYY', arrival_ts: ts('11:02'), age_years: 52, sex: 'F', arrival_mode: 'brought by family',
    bp_systolic: 118, bp_diastolic: 76, pulse_bpm: 98, temp_c: 37.0, spo2_pct: 999,
    chief_complaint: 'khet mein saanp ne kaata pair pe, ek ghanta pehle', known_conditions: null, current_medications: null,
  },
  {
    visit_id: 'OPD-JTJBNK4A', arrival_ts: ts('11:26'), age_years: 44, sex: 'F', arrival_mode: 'walk-in',
    bp_systolic: 110, bp_diastolic: 64, pulse_bpm: 87, temp_c: 102.7, spo2_pct: 99,
    chief_complaint: asResult(fahrenheitJson).text.original, known_conditions: null, current_medications: null,
  },
  {
    visit_id: 'OPD-K0VZAJJD', arrival_ts: ts('11:48'), age_years: 38, sex: 'M', arrival_mode: 'walk-in',
    chief_complaint: 'OPD', known_conditions: null, current_medications: null,
  },
  {
    visit_id: 'OPD-SBTCTQO1', arrival_ts: ts('12:15'), age_years: 27, sex: 'F', arrival_mode: 'walk-in',
    bp_systolic: 116, bp_diastolic: 74, pulse_bpm: 78, temp_c: 36.7, spo2_pct: 99,
    chief_complaint: 'aankh aayii hai, 2 din se laal aur paani aa raha', known_conditions: null, current_medications: null,
  },
]
const rec = (i: number): IntakeRecord => records[i]!

const ruleL1 = asResult(ruleL1Json)
const r1: TriageResult = {
  ...ruleL1,
  red_flags: ['RF_ANAPHYLAXIS'],
  confidence: 0.97,
  text: {
    ...ruleL1.text,
    language: 'hinglish',
    flags: [lexiconFlag(rec(0).chief_complaint!, 'RF_ANAPHYLAXIS', 'madhumakkhi ke kaatne ke baad', 'sting + rash + collapse + breathing')],
  },
  model: { ...buildResult({ record: rec(0), level: 1, department: 'Emergency/Casualty', pEmergency: 0.97, costs: {}, decisionReason: '', reasons: [] }).model },
  explanation: {
    ...ruleL1.explanation!,
    shap_top: [
      { feature: 'SpO2 87', value: 1.21, span: null },
      { feature: 'systolic BP 66', value: 1.08, span: null },
      { feature: "word: 'breathing problem'", value: 0.64, span: spanOf(rec(0).chief_complaint!, 'breathing problem') },
      { feature: "word: 'gir gayi'", value: 0.37, span: spanOf(rec(0).chief_complaint!, 'gir gayi') },
    ],
    counterfactuals: [{ change: 'SBP 66 → 95, SpO2 87 → 95', new_level: 2, note: 'anaphylaxis flag still forces Level 2' }],
    similar_cases: [
      { visit_id: 'OPD-7QW2LK0P', complaint: 'bhindi ke kaatne ke baad saans phool rahi, poora sharir laal', level: 1, red_flags: ['RF_ANAPHYLAXIS'], similarity: 0.84 },
      { visit_id: 'OPD-HH31VZ8M', complaint: 'wasp sting, lips swelling, fainted in queue', level: 1, red_flags: ['RF_ANAPHYLAXIS'], similarity: 0.79 },
    ],
    conformal_set: ['1'],
    agreement: '3 of 3 models: emergency',
    confidence_band: 'High',
  },
  latency_ms: 36.2,
}

const chest = asResult(chestPainJson)
const r2: TriageResult = {
  ...chest,
  explanation: {
    ...chest.explanation!,
    similar_cases: [
      ...chest.explanation!.similar_cases,
      { visit_id: 'OPD-B2M4XC91', complaint: 'seene mein bhaari pan, ulti jaisa, pasina', level: 2, red_flags: ['RF_CHEST_PAIN_CARDIAC'], similarity: 0.77 },
      { visit_id: 'OPD-91KDPRA2', complaint: 'gas ho rahi hai aur baayan haath dard', level: 2, red_flags: ['RF_CHEST_PAIN_CARDIAC'], similarity: 0.74 },
      { visit_id: 'OPD-P0TT2W6E', complaint: 'acidity 2 din se, khana nahi pach raha', level: 4, red_flags: [], similarity: 0.7 },
      { visit_id: 'OPD-ZQ4E1N0V', complaint: 'pet mein jalan aur ghabrahat, sugar patient', level: 2, red_flags: ['RF_CHEST_PAIN_CARDIAC'], similarity: 0.69 },
    ],
  },
}

const t3 = rec(2).chief_complaint!
const r3 = buildResult({
  record: rec(2), level: 2, department: 'Emergency/Casualty', category: 'medical', language: 'hinglish',
  flags: [
    lexiconFlag(t3, 'RF_CHILD_DANGER_SIGNS', 'doodh nahi pee raha', 'not feeding in an infant'),
    lexiconFlag(t3, 'RF_HIGH_FEVER_INFANT', 'bukhar', 'fever under 3 months'),
  ],
  hits: [
    { rule_id: 'B.INFANT_FEVER_GE_38', max_level: 2, reason: 'Temperature 38.6 °C ≥ 38 under 3 months → at least Level 2', primer_ref: 'Primer 3B / 4', inputs: { temp_c: 38.6, age_years: 0.17 } },
    { rule_id: 'B.HR_LT3M_GT_180', max_level: 2, reason: 'Heart rate 181 > 180 under 3 months → at least Level 2', primer_ref: 'Primer 3B', inputs: { pulse_bpm: 181, age_years: 0.17 } },
    redFlagRule('RF_CHILD_DANGER_SIGNS'),
    { rule_id: 'D.INFANT_NEVER_L5', max_level: 4, reason: 'Infant under 3 months is never Level 5 → at least Level 4', primer_ref: 'Primer 3D', inputs: { age_years: 0.17 } },
  ],
  pEmergency: 0.83,
  costs: { '1': 0.62, '2': 0.21 },
  decisionReason: 'Rule floor allows Level 2 at most; Level 2 cheapest: 0.21 vs Level 1 at 0.62',
  reasons: [
    'Temperature 38.6 °C ≥ 38 at 2 months → at least Level 2 (primer 3B)',
    'Heart rate 181 > 180 for age → at least Level 2',
    "'doodh nahi pee raha' + 'bahut sust' = child danger signs",
  ],
  shap: [
    { feature: 'age 2 months', value: 0.88 },
    { feature: "word: 'doodh nahi pee raha'", value: 0.71, phrase: 'doodh nahi pee raha' },
    { feature: 'pulse 181', value: 0.52 },
    { feature: "word: 'sust'", value: 0.33, phrase: 'sust' },
  ],
  counterfactuals: [{ change: 'Temp 38.6 → 37.2 and feeding well', new_level: 4, note: 'under 3 months is never Level 5' }],
  similar: [
    { visit_id: 'OPD-4LMB2QZ8', complaint: '6 hafte ka baccha bukhar, doodh chhod diya', level: 2, red_flags: ['RF_CHILD_DANGER_SIGNS', 'RF_HIGH_FEVER_INFANT'], similarity: 0.88 },
  ],
  latency: 39.9,
})

const t4 = rec(3).chief_complaint!
const r4 = buildResult({
  record: rec(3), level: 2, department: 'Emergency/Casualty', language: 'te-latn', category: 'injury',
  flags: [lexiconFlag(t4, 'RF_SNAKEBITE', 'paamu karichindi', "Telugu: 'snake bit'")],
  hits: [redFlagRule('RF_SNAKEBITE')],
  pEmergency: 0.71,
  costs: { '1': 0.55, '2': 0.29 },
  decisionReason: 'Rule floor allows Level 2 at most; Level 2 chosen',
  reasons: ['Red flag RF_SNAKEBITE → at least Level 2 (primer 4)', "'paamu karichindi' is Telugu for 'a snake bit (me)'", 'Model: swelling word + pulse 104'],
  shap: [
    { feature: "word: 'paamu'", value: 1.05, phrase: 'paamu' },
    { feature: "word: 'vaapu'", value: 0.42, phrase: 'vaapu' },
    { feature: 'pulse 104', value: 0.18 },
  ],
  counterfactuals: [{ change: "remove 'paamu karichindi'", new_level: 4, note: 'no red flag; leg swelling alone' }],
  similar: [{ visit_id: 'OPD-UV8T0K2D', complaint: 'paamu kaatu, kaal veekkam', level: 2, red_flags: ['RF_SNAKEBITE'], similarity: 0.86 }],
  latency: 41.1,
})

const t5 = rec(4).chief_complaint!
const v5 = vitalsFor(rec(4))
const r5 = buildResult({
  record: rec(4), level: 2, department: 'Emergency/Casualty', language: 'hinglish', category: 'injury', vitals: v5,
  flags: [lexiconFlag(t5, 'RF_SNAKEBITE', 'saanp ne kaata')],
  hits: [redFlagRule('RF_SNAKEBITE')],
  pEmergency: 0.69,
  costs: { '1': 0.58, '2': 0.31 },
  decisionReason: 'Rule floor allows Level 2 at most; Level 2 chosen',
  reasons: ['Red flag RF_SNAKEBITE → at least Level 2 (primer 4)', 'SpO2 999 is implausible: ignored, nurse asked to re-measure'],
  shap: [
    { feature: "word: 'saanp'", value: 1.02, phrase: 'saanp' },
    { feature: 'SpO2 implausible', value: 0.21 },
  ],
  counterfactuals: [{ change: 'SpO2 re-measured at 89', new_level: 2, note: 'SpO2 rule would also fire' }],
  band: 'Medium',
  latency: 37.5,
})

const fahr = asResult(fahrenheitJson)
const r6: TriageResult = {
  ...fahr,
  confidence: 0.78,
  text: { ...fahr.text, language: 'hinglish' },
  model: { ...buildResult({ record: rec(5), level: 3, department: 'General Medicine', pEmergency: 0.08, costs: {}, decisionReason: '', reasons: [] }).model },
  explanation: {
    ...fahr.explanation!,
    reasons: ['102.7 in the °C box read as °F → 39.3 °C', ...fahr.explanation!.reasons],
    shap_top: [
      { feature: 'temperature 39.3 °C', value: 0.34, span: null },
      { feature: "word: 'chal nahi pa rahi'", value: 0.22, span: spanOf(rec(5).chief_complaint!, 'chal nahi pa rahi') },
      { feature: 'walk-in', value: -0.41, span: null },
    ],
    counterfactuals: [{ change: 'Temp 39.3 → 38.5 °C', new_level: 4, note: 'amber temperature rule no longer fires' }],
    similar_cases: [
      { visit_id: 'OPD-2CW9MT7A', complaint: '5 din se bukhar, jodon mein dard', level: 3, red_flags: [], similarity: 0.8 },
    ],
    conformal_set: ['3', '4'],
    agreement: '0 of 3 models: emergency',
    confidence_band: 'Medium',
  },
  latency_ms: 35.8,
}

const r7 = asResult(abstainJson)

const t8 = rec(7).chief_complaint!
const r8 = buildResult({
  record: rec(7), level: 5, department: 'Ophthalmology', language: 'hinglish', category: 'eye',
  pEmergency: 0.006,
  costs: { '2': 1.98, '3': 0.94, '4': 0.31, '5': 0.07, ABSTAIN: 1.47 },
  decisionReason: 'Level 5 cheapest: 0.07 vs Level 4 at 0.31',
  reasons: ["'aankh aayii hai' = conjunctivitis wording → Ophthalmology (specialty lock)", 'All vitals normal; no red flag', 'Level 5 cheapest: 0.07 vs Level 4 at 0.31'],
  shap: [
    { feature: "word: 'aankh aayii'", value: -0.94, phrase: 'aankh aayii' },
    { feature: 'walk-in', value: -0.41 },
    { feature: 'age 27', value: -0.22 },
    { feature: "word: 'laal'", value: 0.06, phrase: 'laal' },
  ],
  counterfactuals: [{ change: "add 'dikhna band ho gaya' (vision loss)", new_level: 2, note: 'RF_VISION_LOSS_SUDDEN would fire' }],
  similar: [
    { visit_id: 'OPD-0YH6E3RS', complaint: 'aankh laal hai, chipak rahi subah', level: 5, red_flags: [], similarity: 0.83 },
    { visit_id: 'OPD-6NN5QLX1', complaint: 'eye flu, khujli', level: 5, red_flags: [], similarity: 0.8 },
  ],
  conformal: ['5'],
  latency: 33.1,
})
r8.text.specialty_locked = true
void t8

export const demoResults: TriageResult[] = [r1, r2, r3, r4, r5, r6, r7, r8]

const meta: Array<Pick<DemoCase, 'title' | 'shows' | 'expected'>> = [
  { title: 'Bee sting, BP 66/40, SpO2 87', shows: 'Rule-L1 banner: hard-coded escalation for critical vitals', expected: { level: 1, department: 'Emergency/Casualty', red_flags: ['RF_ANAPHYLAXIS'] } },
  { title: "'Pet mein gas, thanda pasina' in a 66-year-old diabetic", shows: 'Atypical chest pain caught by lexicon + model, SHAP highlights', expected: { level: 2, department: 'Emergency/Casualty', red_flags: ['RF_CHEST_PAIN_CARDIAC'] } },
  { title: '2-month-old with fever, not drinking, pulse 181', shows: 'Infant rules the baseline misses', expected: { level: 2, department: 'Emergency/Casualty', red_flags: ['RF_CHILD_DANGER_SIGNS', 'RF_HIGH_FEVER_INFANT'] } },
  { title: "'Paamu karichindi' (Telugu, Latin script)", shows: 'Multilingual lexicon', expected: { level: 2, department: 'Emergency/Casualty', red_flags: ['RF_SNAKEBITE'] } },
  { title: 'Snakebite with SpO2 recorded as 999', shows: 'Vital cleaning: 999 is implausible, nurse asked to re-measure', expected: { level: 2 } },
  { title: 'Temperature 102.7 in the °C box', shows: '°F -> 39.3 °C, amber -> Level 3, counterfactual', expected: { level: 3 } },
  { title: "Complaint 'OPD', no vitals", shows: 'Unassessable -> ABSTAIN red card', expected: { level: 'ABSTAIN', department: '' } },
  { title: "'Aankh aayii hai'", shows: 'Mild case -> Level 5 Ophthalmology; cost chart shows why', expected: { level: 5, department: 'Ophthalmology' } },
]

export const demoCases: DemoCase[] = records.map((record, i) => ({ id: i + 1, record, ...meta[i]! }))
