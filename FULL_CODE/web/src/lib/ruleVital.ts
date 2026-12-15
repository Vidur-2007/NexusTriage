import type { RuleInfo } from '@/api/types'

export type RuleVital = 'spo2' | 'bp' | 'pulse' | 'temp' | 'other'

/** Which vital a rule reads, from its condition text (e.g. "spo2_pct < 85", "bp_systolic <= 90; age ≥ 10 y"). */
export function ruleVital(rule: Pick<RuleInfo, 'condition'>): RuleVital {
  const c = rule.condition
  if (c.startsWith('spo2_pct')) return 'spo2'
  if (c.startsWith('bp_')) return 'bp'
  if (c.startsWith('pulse_bpm')) return 'pulse'
  if (c.startsWith('temp_c')) return 'temp'
  return 'other'
}
