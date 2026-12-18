/**
 * F29: a TypeScript port of the hard vital thresholds, for when the server cannot be reached. It mirrors
 * `nexus/vitals.py` (cleaning) and the vital/age parts of `nexus/rules.py` (rule floor) over the rules
 * cached from GET /api/reference/offline-rules. Never the models, never the complaint text: the answer is
 * a floor ("Level at least N"), not a triage. `agreement.json` (written by the backend, checked against
 * POST /api/rules/test in CI) keeps the two in step. Owner: L1 (01-LAPTOP-1-SPEC.md F29).
 */
export type VitalName = 'bp_systolic' | 'bp_diastolic' | 'pulse_bpm' | 'temp_c' | 'spo2_pct'
export type ReadingState = 'ok' | 'recovered' | 'implausible' | 'missing'

export interface OfflineRule {
  id: string
  step: string
  max_level: number
  vital: string
  op: '<' | '<=' | '>' | '>=' | 'between' | 'in'
  value: number | [number, number] | null
  value_per_year: number
  age_min: number | null
  age_max: number | null
  age_min_months: number | null
  age_max_months: number | null
  pregnant: boolean | null
  requires_flag: string | null
  reason: string
  primer_ref: string
}

interface Range { plausible: [number, number] }
export interface OfflineRules {
  rules: OfflineRule[]
  vitals: {
    bp: Range & { zero_is_missing: boolean; swap_if_systolic_lt_diastolic: boolean }
    pulse_bpm: Range
    temp_c: Range & { fahrenheit: [number, number]; decimal_slip_x10: [number, number]; decimal_slip_div10: [number, number] }
    spo2_pct: Range
    escalate_on_doubt: { vital: VitalName; raw_range: [number, number]; factor: number; critical_below: number; note: string }[]
  }
  escalate_on_doubt: boolean
}

export interface RuleInput {
  age_years: number
  age_months?: number | null
  pregnant?: 'Y' | 'N' | 'unknown' | null
  bp_systolic?: number | null
  bp_diastolic?: number | null
  pulse_bpm?: number | null
  temp_c?: number | null
  spo2_pct?: number | null
}

export interface Reading { state: ReadingState; value: number | null; note: string }
export interface OfflineHit { rule_id: string; max_level: number; reason: string; primer_ref: string }
export interface OfflineFloor { readings: Record<VitalName, Reading>; level: number; hits: OfflineHit[] }

const USABLE: ReadingState[] = ['ok', 'recovered']
const VITALS: VitalName[] = ['bp_systolic', 'bp_diastolic', 'pulse_bpm', 'temp_c', 'spo2_pct']

/** Python's `f"{x:g}"` for the values a triage form holds. */
export function g(x: number): string {
  if (Number.isInteger(x) && Math.abs(x) < 1e6) return String(x)
  return String(Number(x.toPrecision(6)))
}
/** Python's `str(float)`: 9.0 -> "9.0". */
const pyStr = (x: number) => (Number.isInteger(x) ? x.toFixed(1) : String(x))
/** Python's round(x, 1): half to even on the float's exact value. */
function round1(x: number): number {
  const y = x * 10
  const r = Math.round(y)
  return (Math.abs(y - Math.trunc(y)) === 0.5 && r % 2 !== 0 ? r - 1 : r) / 10
}

/** `str.format` with `{name}`, `{name:g}` and `{name:.Nf}`. */
function format(template: string, args: Record<string, string | number>): string {
  return template.replace(/\{(\w+)(?::([^}]*))?\}/g, (whole, name: string, spec?: string) => {
    const v = args[name]
    if (v === undefined) return whole
    if (typeof v === 'string') return v
    if (spec === 'g') return g(v)
    const fixed = spec?.match(/^\.(\d+)f$/)
    return fixed ? v.toFixed(Number(fixed[1])) : pyStr(v)
  })
}

const inside = (v: number, [lo, hi]: [number, number]) => lo <= v && v <= hi
const missing = (note = ''): Reading => ({ state: 'missing', value: null, note })

function cleanRange(raw: number | null | undefined, cfg: Range, unit: string): Reading {
  if (raw == null) return missing()
  if (inside(raw, cfg.plausible)) return { state: 'ok', value: raw, note: '' }
  const [lo, hi] = cfg.plausible
  return { state: 'implausible', value: null, note: `${g(raw)} ${unit} outside ${g(lo)}–${g(hi)}: re-measure` }
}

function cleanBp(sys: number | null | undefined, dia: number | null | undefined, cfg: OfflineRules['vitals']['bp']) {
  if (sys == null || dia == null || (cfg.zero_is_missing && (sys === 0 || dia === 0))) {
    const note = 'BP not measured (blank or 0)'
    return { bp_systolic: missing(note), bp_diastolic: missing(note) }
  }
  const swapped = cfg.swap_if_systolic_lt_diastolic && sys < dia
  const [sv, dv] = swapped ? [dia, sys] : [sys, dia]
  const half = (value: number): Reading => {
    if (!inside(value, cfg.plausible)) return { state: 'implausible', value: null, note: `${g(value)} mmHg outside ${g(cfg.plausible[0])}–${g(cfg.plausible[1])}: re-measure` }
    if (swapped) return { state: 'recovered', value, note: `swapped ${g(sys)}/${g(dia)} → ${g(sv)}/${g(dv)}` }
    return { state: 'ok', value, note: '' }
  }
  return { bp_systolic: half(sv), bp_diastolic: half(dv) }
}

function cleanTemp(raw: number | null | undefined, cfg: OfflineRules['vitals']['temp_c']): Reading {
  if (raw == null) return missing()
  if (inside(raw, cfg.plausible)) return { state: 'ok', value: raw, note: '' }
  const candidates: [[number, number], number, string][] = [
    [cfg.fahrenheit, ((raw - 32) * 5) / 9, 'read as °F'],
    [cfg.decimal_slip_x10, raw * 10, 'decimal slip ×10'],
    [cfg.decimal_slip_div10, raw / 10, 'decimal slip ÷10'],
  ]
  for (const [window, converted, how] of candidates) {
    if (inside(raw, window) && inside(round1(converted), cfg.plausible)) {
      const value = round1(converted)
      return { state: 'recovered', value, note: `${g(raw)} ${how} → ${g(value)} °C` }
    }
  }
  return { state: 'implausible', value: null, note: `${g(raw)} is not a believable temperature: re-measure` }
}

function cleanVitals(rec: RuleInput, cfg: OfflineRules['vitals']): Record<VitalName, Reading> {
  return {
    ...cleanBp(rec.bp_systolic, rec.bp_diastolic, cfg.bp),
    pulse_bpm: cleanRange(rec.pulse_bpm, cfg.pulse_bpm, 'bpm'),
    temp_c: cleanTemp(rec.temp_c, cfg.temp_c),
    spo2_pct: cleanRange(rec.spo2_pct, cfg.spo2_pct, '%'),
  }
}

function doubts(raw: RuleInput, readings: Record<VitalName, Reading>, cfg: OfflineRules['vitals']): string[] {
  return cfg.escalate_on_doubt.flatMap((d) => {
    const r = raw[d.vital]
    if (readings[d.vital].state !== 'implausible' || r == null) return []
    return inside(r, d.raw_range) && r * d.factor < d.critical_below ? [format(d.note, { raw: r, value: r * d.factor })] : []
  })
}

const ageOf = (rec: RuleInput) => (rec.age_months != null ? rec.age_months / 12 : rec.age_years)
const monthsOf = (rec: RuleInput) => (rec.age_months != null ? rec.age_months : rec.age_years * 12)

function applies(rule: OfflineRule, rec: RuleInput): boolean {
  const age = ageOf(rec)
  const months = monthsOf(rec)
  const outside =
    (rule.age_min != null && age < rule.age_min) ||
    (rule.age_max != null && age >= rule.age_max) ||
    (rule.age_min_months != null && months < rule.age_min_months) ||
    (rule.age_max_months != null && months >= rule.age_max_months)
  return !outside && !(rule.pregnant && rec.pregnant !== 'Y') && rule.requires_flag == null
}

function threshold(rule: OfflineRule, rec: RuleInput): number {
  return Number(rule.value) + rule.value_per_year * Math.trunc(ageOf(rec))
}

function fires(value: number, rule: OfflineRule, rec: RuleInput): boolean {
  if (rule.op === 'between') {
    const [lo, hi] = rule.value as [number, number]
    return lo <= value && value <= hi
  }
  const t = threshold(rule, rec)
  return { '<': value < t, '<=': value <= t, '>': value > t, '>=': value >= t, in: false }[rule.op]
}

/** Clean the vitals and apply the cached vital/age rules: the least urgent level they allow (5 when none fire). */
export function offlineFloor(rec: RuleInput, cfg: OfflineRules): OfflineFloor {
  const readings = cleanVitals(rec, cfg.vitals)
  const doubt = doubts(rec, readings, cfg.vitals)
  const hits: OfflineHit[] = []
  const hit = (rule: OfflineRule, args: Record<string, string>) => hits.push({ rule_id: rule.id, max_level: rule.max_level, reason: format(rule.reason, args), primer_ref: rule.primer_ref })
  for (const rule of cfg.rules) {
    if (!applies(rule, rec)) continue
    if (rule.vital === 'doubt') {
      if (cfg.escalate_on_doubt) for (const n of doubt) hit(rule, { sign: n })
    } else if (rule.vital === 'age_only') {
      hit(rule, { age: `${g(monthsOf(rec))} months` })
    } else if ((VITALS as string[]).includes(rule.vital)) {
      const r = readings[rule.vital as VitalName]
      if (!USABLE.includes(r.state) || r.value == null || !fires(r.value, rule, rec)) continue
      hit(rule, { value: g(r.value), limit: rule.op === 'between' ? '' : g(threshold(rule, rec)), age: g(ageOf(rec)) })
    }
  }
  return { readings, level: Math.min(5, ...hits.map((h) => h.max_level)), hits }
}
