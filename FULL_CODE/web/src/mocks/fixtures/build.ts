/**
 * Builds full TriageResult mocks from a few fields. Mock data only: the real records live in the pack and
 * come from GET /api/demo-cases; the real results come from the pipeline.
 */
import type {
  CleanVitals,
  FlagHit,
  IntakeRecord,
  LevelOrAbstain,
  RuleHit,
  Span,
  TriageResult,
  VitalName,
  VitalReading,
} from '@/api/types'
import { cleanVitals } from '@/lib/vitals'

type VitalOverride = Partial<Pick<VitalReading, 'value' | 'state' | 'note'>>

/** Cleaned vitals via the TS port of nexus/vitals.py, with optional per-vital overrides. */
export function vitalsFor(rec: IntakeRecord, overrides: Partial<Record<VitalName, VitalOverride>> = {}): CleanVitals {
  const v = cleanVitals(rec)
  for (const [name, o] of Object.entries(overrides) as Array<[VitalName, VitalOverride]>) v.readings[name] = { ...v.readings[name], ...o }
  return v
}

export function spanOf(text: string, phrase: string): Span | null {
  const i = text.toLowerCase().indexOf(phrase.toLowerCase())
  return i < 0 ? null : [i, i + phrase.length]
}

export function lexiconFlag(text: string, code: string, phrase: string, context_rule = ''): FlagHit {
  return { code, source: 'lexicon', phrase, span: spanOf(text, phrase), context_rule, score: 1 }
}

export function redFlagRule(code: string): RuleHit {
  return {
    rule_id: 'B.RED_FLAG',
    max_level: 2,
    reason: `Red flag ${code} → at least Level 2`,
    primer_ref: 'Primer 3B / 4',
    inputs: { code },
  }
}

interface BuildInput {
  record: IntakeRecord
  level: LevelOrAbstain
  department: string
  vitals?: CleanVitals
  flags?: FlagHit[]
  hits?: RuleHit[]
  language?: string
  category?: string
  pEmergency: number
  costs: Record<string, number>
  decisionReason: string
  reasons: string[]
  shap?: Array<{ feature: string; value: number; phrase?: string }>
  counterfactuals?: NonNullable<TriageResult['explanation']>['counterfactuals']
  similar?: NonNullable<TriageResult['explanation']>['similar_cases']
  conformal?: string[]
  band?: 'High' | 'Medium' | 'Low'
  confidence?: number | null
  latency?: number
  gate?: { assessable: boolean; reason: string }
}

const VERSIONS = { pipeline: '1.0.0', config: '3be6dc2837fa', models: 'mock-2026-12-16' }

export function buildResult(i: BuildInput): TriageResult {
  const text = i.record.chief_complaint ?? ''
  const hits = i.hits ?? []
  const floor = hits.length ? (Math.min(...hits.map((h) => h.max_level)) as 1 | 2 | 3 | 4 | 5) : 5
  const flags = i.flags ?? []
  const p = i.pEmergency
  const votes = [
    { model: 'lightgbm', p_emergency: Math.min(0.99, p * 0.97), weight: 0.4 },
    { model: 'catboost', p_emergency: Math.min(0.99, p * 1.03), weight: 0.35 },
    { model: 'xgboost', p_emergency: Math.min(0.99, p * 0.94), weight: 0.25 },
    { model: 'logreg', p_emergency: Math.min(0.99, p * 0.8), weight: 0 },
    { model: 'ebm', p_emergency: Math.min(0.99, p * 0.9), weight: 0 },
  ].map((v) => ({ ...v, p_emergency: Math.round(v.p_emergency * 1000) / 1000 }))
  const voting = votes.filter((v) => v.weight > 0)
  const nE = voting.filter((v) => v.p_emergency >= 0.5).length
  return {
    visit_id: i.record.visit_id,
    level: i.level,
    department: i.department,
    red_flags: i.level === 'ABSTAIN' || (typeof i.level === 'number' && i.level <= 2) ? flags.map((f) => f.code) : [],
    confidence: i.confidence === undefined ? Math.round(Math.max(p, 1 - p) * 100) / 100 : i.confidence,
    vitals: i.vitals ?? vitalsFor(i.record),
    gate: i.gate ?? { assessable: true, reason: 'complaint has clinical content' },
    text: {
      original: text,
      normalised: text.toLowerCase().replace(/[^\p{L}\p{N}\s]/gu, ' ').replace(/\s+/g, ' ').trim(),
      language: i.language ?? 'en',
      is_junk: false,
      context: {
        diabetic: /sugar|diabet/i.test(i.record.known_conditions ?? ''),
        on_insulin_or_sulfonylurea: /glimepiride|insulin|gliclazide/i.test(i.record.current_medications ?? ''),
        hypertensive: /\bBP\b|hypertens/i.test(i.record.known_conditions ?? ''),
        asthma_copd: false,
        on_chemotherapy: false,
        pregnant: i.record.pregnant === 'Y',
        postpartum: false,
        heat_exposure: false,
        age_band: i.record.age_years >= 16 ? '>=16y' : i.record.age_months != null && i.record.age_months < 3 ? '<3m' : '<1y',
      },
      flags,
      candidate_flags: [],
      level1_signs: [],
      negated: [],
      fever_days: null,
      complaint_category: i.category ?? 'medical',
      specialty_locked: false,
      dept_hint: i.department || null,
      resource_estimate: null,
      resource_evidence: [],
    },
    rule_floor: { max_allowed_level: floor, hits, level1_fired: hits.some((h) => h.max_level === 1) },
    model: {
      p_emergency: p,
      p_level_given_non_emergency: { '3': 0.25, '4': 0.45, '5': 0.3 },
      dept_probs: { [i.department || 'General Medicine']: 0.72, 'General Medicine': 0.18 },
      flag_probs: Object.fromEntries(flags.map((f) => [f.code, 0.82])),
      votes,
      blend_method: 'weighted_average',
      manifest_version: VERSIONS.models,
    },
    decision: {
      level: i.level,
      expected_costs: i.costs,
      allowed_options: Object.keys(i.costs),
      reason: i.decisionReason,
    },
    explanation: {
      reasons: i.reasons,
      shap_top: (i.shap ?? []).map((s) => ({ feature: s.feature, value: s.value, span: s.phrase ? spanOf(text, s.phrase) : null })),
      counterfactuals: i.counterfactuals ?? [],
      similar_cases: i.similar ?? [],
      conformal_set: i.conformal ?? [String(i.level)],
      agreement: `${nE} of ${voting.length} models: ${nE * 2 > voting.length ? 'emergency' : 'not emergency'}`,
      confidence_band: i.band ?? 'High',
    },
    latency_ms: i.latency ?? 38.4,
    versions: VERSIONS,
  }
}
