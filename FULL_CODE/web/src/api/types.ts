/**
 * Mirror of backend/nexus/contracts.py (master spec Section 7) and backend/nexus/api/schemas.py
 * (Section 8). Field names are the JSON keys 1:1. Change this file the same day A changes a contract.
 */

export type Level = 1 | 2 | 3 | 4 | 5
export type LevelOrAbstain = Level | 'ABSTAIN'
export type VitalState = 'ok' | 'recovered' | 'implausible' | 'missing'
export type VitalName = 'bp_systolic' | 'bp_diastolic' | 'pulse_bpm' | 'temp_c' | 'spo2_pct'
export type Sex = 'M' | 'F' | 'Other'
export type ArrivalMode = 'walk-in' | 'brought by family' | 'ambulance-referred'
export type Pregnant = 'Y' | 'N' | 'unknown'
export type Span = [number, number]

export interface IntakeRecord {
  visit_id: string
  arrival_ts: string
  age_years: number
  age_months?: number | null
  sex: Sex
  pregnant?: Pregnant | null
  arrival_mode: ArrivalMode
  bp_systolic?: number | null
  bp_diastolic?: number | null
  pulse_bpm?: number | null
  temp_c?: number | null
  spo2_pct?: number | null
  chief_complaint?: string | null
  known_conditions?: string | null
  current_medications?: string | null
}

/** POST /api/triage body: visit_id and arrival_ts are optional (the server fills them). */
export type TriageSource = 'console' | 'recheck' | 'followup' | 'batch'

export type TriageRequest = Omit<IntakeRecord, 'visit_id' | 'arrival_ts'> & {
  visit_id?: string | null
  arrival_ts?: string | null
  /** Where this triage came from (triage_history); the server defaults to console. */
  source?: TriageSource | null
}

export interface VitalReading {
  name: VitalName
  raw: number | null
  value: number | null
  state: VitalState
  note: string
}

export interface CleanVitals {
  readings: Record<VitalName, VitalReading>
  usable_count: number
  escalate_on_doubt: string[]
}

export interface GateResult {
  assessable: boolean
  reason: string
}

export interface FlagHit {
  code: string
  source: 'lexicon' | 'model' | 'vital'
  phrase: string
  span: Span | null
  context_rule: string
  score: number
}

export type AgeBand = '<3m' | '<1y' | '<5y' | '<8y' | '<12y' | '<15y' | '<16y' | '>=16y'

export interface ContextFlags {
  diabetic: boolean
  on_insulin_or_sulfonylurea: boolean
  hypertensive: boolean
  asthma_copd: boolean
  on_chemotherapy: boolean
  pregnant: boolean
  postpartum: boolean
  heat_exposure: boolean
  age_band: AgeBand
}

export interface TextAnalysis {
  original: string
  normalised: string
  language: string
  is_junk: boolean
  context: ContextFlags
  flags: FlagHit[]
  candidate_flags: FlagHit[]
  level1_signs: string[]
  negated: string[]
  fever_days: number | null
  complaint_category: string
  specialty_locked: boolean
  dept_hint: string | null
  resource_estimate: number | null
  resource_evidence: string[]
}

export interface RuleHit {
  rule_id: string
  max_level: Level
  reason: string
  primer_ref: string
  inputs: Record<string, number | string | null>
}

export interface RuleFloor {
  max_allowed_level: Level
  hits: RuleHit[]
  level1_fired: boolean
}

export interface ModelVote {
  model: string
  p_emergency: number
  weight: number
}

export interface ModelOutput {
  p_emergency: number
  p_level_given_non_emergency: Partial<Record<'3' | '4' | '5', number>>
  dept_probs: Record<string, number>
  flag_probs: Record<string, number>
  votes: ModelVote[]
  blend_method: 'weighted_average' | 'stacking' | 'safety_max' | 'stub'
  manifest_version: string
}

export interface Decision {
  level: LevelOrAbstain
  expected_costs: Record<string, number>
  allowed_options: string[]
  reason: string
}

export interface ShapItem {
  feature: string
  value: number
  span: Span | null
}

export interface Counterfactual {
  change: string
  new_level: LevelOrAbstain
  note: string
}

export interface SimilarCase {
  visit_id: string
  complaint: string
  level: Level
  red_flags: string[]
  similarity: number
}

export interface Explanation {
  reasons: string[]
  shap_top: ShapItem[]
  counterfactuals: Counterfactual[]
  similar_cases: SimilarCase[]
  conformal_set: string[]
  agreement: string
  confidence_band: 'High' | 'Medium' | 'Low'
}

export interface TriageResult {
  visit_id: string
  level: LevelOrAbstain
  department: string
  red_flags: string[]
  confidence: number | null
  vitals: CleanVitals
  gate: GateResult
  text: TextAnalysis
  rule_floor: RuleFloor
  model: ModelOutput
  decision: Decision
  explanation: Explanation | null
  latency_ms: number
  versions: Record<string, string>
}

export interface TimelineEvent {
  visit_id: string
  arrival_min: number
  start_min: number
  level: LevelOrAbstain | string
}

export interface SimResult {
  policy: 'fcfs' | 'nexus'
  n_patients: number
  emergency_wait_median_min: number
  emergency_wait_p90_min: number
  all_wait_p90_min: number
  wait_by_level_median_min: Record<string, number>
  timeline_sample: TimelineEvent[]
}

/* ---------- API schemas (backend/nexus/api/schemas.py) ---------- */

export interface HealthResponse {
  status: 'ok'
  versions: Record<string, string>
  models_loaded: boolean
  llm_enabled: boolean
}

/** GET /api/llm/status: the optional LLM layer (off by default; every LLM control hides when off). */
export interface LlmStatus {
  enabled: boolean
  languages: string[]
  voice: boolean
}

export interface TranslateResponse {
  lang: string
  lines: string[]
}

export interface RuleInfo {
  rule_id: string
  step: 'A' | 'B' | 'C' | 'D'
  description: string
  condition: string
  max_level: Level
  primer_ref: string
  hits_on_holdout: number | null
}

export interface RulesTestRequest {
  age_years: number
  age_months?: number | null
  pregnant?: Pregnant | null
  bp_systolic?: number | null
  bp_diastolic?: number | null
  pulse_bpm?: number | null
  temp_c?: number | null
  spo2_pct?: number | null
}

export interface RulesTestResponse {
  vitals: CleanVitals
  floor: RuleFloor
}

/** results/<run>/score.json as written by tools/evaluate_official.py. */
export interface Score {
  primary_score: number
  emergency_recall: number
  n_true_emergencies: number
  n_missed_emergencies: number
  missed_emergency_examples: string[]
  normalised_safety_score: number
  team_cost: number
  reference_cost_all_level4: number
  mean_cost_per_case: number
  department_accuracy: number
  red_flag_micro_f1: number
  red_flag_precision: number
  red_flag_recall: number
  exact_level_accuracy_non_abstained: number
  n_scored: number
  n_abstain: number
  n_abstain_on_unassessable: number
  n_unassessable_in_truth: number
  n_under_triage_non_emergency: number
  n_over_triage: number
  cost_breakdown: {
    missed_emergencies: number
    under_triage_non_emergency: number
    over_triage: number
    abstain: number
  }
  confusion_true_by_pred: Record<string, Record<string, number>>
  weights: Record<string, number>
  [extra: string]: unknown
}

/** One results/ladder.csv row (strings and numbers as the backend parses them). */
export interface LadderRow {
  run_id: string
  split?: string
  primary: number | string
  recall: number | string
  safety?: number | string
  dept_acc?: number | string
  flag_f1?: number | string
  abstain_rate?: number | string
  notes?: string
  [extra: string]: unknown
}

export interface MetricsResponse {
  run_id: string | null
  score: Score | null
  ladder: LadderRow[]
  fairness: Record<string, unknown>
  latency: Record<string, unknown>
  abstain_rate: number | null
  calibration: Record<string, unknown>
}

export interface DemoExpected {
  level: LevelOrAbstain
  department?: string | null
  red_flags?: string[] | null
}

export interface DemoCase {
  id: number
  title: string
  shows: string
  record: IntakeRecord
  expected: DemoExpected
}

export interface WhatIfRequest {
  record: TriageRequest
  changes: Record<string, unknown>
}

/** call (to a room) and seen (consult done) change only the status; seen leaves the queue. */
export type QueueAction = 'accept' | 'escalate' | 'override' | 'remeasure' | 'call' | 'seen'
export type Role = 'nurse' | 'doctor'

export interface ActionRequest {
  action: QueueAction
  new_level?: LevelOrAbstain | null
  reason: string
  role: Role
}

export interface QueueItem {
  visit_id: string
  level: LevelOrAbstain
  triaged_level: LevelOrAbstain
  department: string
  red_flags: string[]
  arrival_ts: string
  waited_min: number
  status: string
  overdue: boolean
  lane: 'nurse_now' | 'main'
}

export interface QueueEvent {
  type: 'upsert' | 'remove'
  item: QueueItem
}

export interface ReplayRequest {
  date: string
  speed: number
  clear?: boolean
  limit?: number | null
}

export interface ReplayStatus {
  status: 'idle' | 'running' | 'done' | 'cancelled' | 'failed'
  date: string | null
  speed: number | null
  n_total: number
  n_done: number
  queue_time: string | null
  error: string
}

export interface SimulationResponse {
  date: string
  fcfs: SimResult
  nexus: SimResult
}

export interface AuditEntry {
  id: number
  ts: string
  visit_id: string
  actor_role: string
  action: string
  before_level: string
  after_level: string
  reason: string
  config_hash: string
  manifest_version: string
  prev_hash: string
  hash: string
}

export interface AuditResponse {
  n_entries: number
  chain_valid: boolean
  entries: AuditEntry[]
}

export interface RejectedRow {
  row: number
  visit_id: string
  error: string
}

export interface BatchSummary {
  n_uploaded: number
  n_rejected: number
  levels: Record<string, number>
  abstain_rate: number
  n_emergency: number
  departments: Record<string, number>
  red_flags: Record<string, number>
  elapsed_ms: number
  rejected: RejectedRow[]
  import_info?: {
    format: 'pack' | 'ktas'
    assumptions: string[]
    column_mapping: Record<string, string>
    excluded_columns: string[]
  }
}

export interface BatchResponse {
  batch_id: string
  rows: number
  download_url: string
  summary: BatchSummary
}

/** GET /api/models: models/manifest.yaml (Part B) or the backend's stub dict. Loosely typed on purpose. */
export interface ModelManifest {
  version: string
  models: Array<Record<string, unknown>>
  blend_method: string
  holdout_metrics: Record<string, unknown>
  trained?: boolean
  [extra: string]: unknown
}

export interface ConfigResponse {
  config_hash: string
  costs: Record<string, unknown>
  cost_matrix: Record<string, Record<string, number>>
  policy: Record<string, unknown>
  [extra: string]: unknown
}

// ---- Paper form scan (backend nexus/scan/models.py, /api/intake-form/*) ----

/** One field read from the paper form: offline from the marks, by Gemini, or not read. */
export interface FieldGuess {
  value: string | null
  confidence: number
  source: 'marks' | 'gemini' | 'none'
  note: string
}

/** Strings for the console's intake form; "" when not read (vitals from the form's staff section). Never submitted without the nurse. */
export interface IntakeDraft {
  age_years: string
  age_months: string
  sex: string
  pregnant: string
  arrival_mode: string
  chief_complaint: string
  known_conditions: string
  current_medications: string
  bp_systolic: string
  bp_diastolic: string
  pulse_bpm: string
  temp_c: string
  spo2_pct: string
  /** Read from the staff section and shown to the nurse; the triage record has no weight field. */
  weight_kg: string
}

export interface FormScan {
  template_found: boolean
  fields: Record<string, FieldGuess>
  ticked: Record<string, string[]>
  /** "group.key" → the printed label per language, for every ticked item. */
  tick_labels?: Record<string, Partial<Record<'en' | 'hi' | 'te', string>>>
  draft: IntakeDraft
  /** Handwriting box name → image data URL (PNG). */
  crops: Record<string, string>
  page_preview: string
  warnings: string[]
}

export interface ScanStatus {
  offline: boolean
  handwriting: boolean
  any_form: boolean
}
