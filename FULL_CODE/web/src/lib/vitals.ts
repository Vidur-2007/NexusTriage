/**
 * Live cleaning hints for the console (port of backend/nexus/vitals.py with config/vitals.yaml values).
 * Only for the hint chips while typing; the server's TriageResult.vitals is always the source of truth.
 */
import type { CleanVitals, IntakeRecord, VitalName, VitalReading } from '@/api/types'

type Range = readonly [number, number]
export const VITALS_CFG = {
  bp: { plausible: [20, 260] as Range },
  pulse_bpm: { plausible: [25, 250] as Range },
  temp_c: {
    plausible: [30, 45] as Range,
    fahrenheit: [86, 113] as Range,
    decimal_slip_x10: [3.0, 4.6] as Range,
    decimal_slip_div10: [300, 460] as Range,
  },
  spo2_pct: { plausible: [50, 100] as Range },
  doubt: { vital: 'spo2_pct' as const, raw_range: [5.0, 9.99] as Range, factor: 10, critical_below: 92 },
}

const inside = (v: number, [lo, hi]: Range) => lo <= v && v <= hi
/** Python's `{:g}` for the values we meet (no exponent form needed). */
export const g = (v: number) => String(Number(v.toPrecision(6)))
const round1 = (v: number) => Math.round(v * 10) / 10
const missing = (name: VitalName, raw: number | null, note = ''): VitalReading => ({ name, raw, value: null, state: 'missing', note })

function range(name: VitalName, raw: number | null, plausible: Range, unit: string): VitalReading {
  if (raw == null) return missing(name, raw)
  if (inside(raw, plausible)) return { name, raw, value: raw, state: 'ok', note: '' }
  return { name, raw, value: null, state: 'implausible', note: `${g(raw)} ${unit} outside ${g(plausible[0])}–${g(plausible[1])}: re-measure` }
}

function bp(sys: number | null, dia: number | null): Pick<Record<VitalName, VitalReading>, 'bp_systolic' | 'bp_diastolic'> {
  if (sys == null || dia == null || sys === 0 || dia === 0) {
    const note = 'BP not measured (blank or 0)'
    return { bp_systolic: missing('bp_systolic', sys, note), bp_diastolic: missing('bp_diastolic', dia, note) }
  }
  const swapped = sys < dia
  const [s, d] = swapped ? [dia, sys] : [sys, dia]
  const one = (name: VitalName, raw: number, value: number): VitalReading => {
    const [lo, hi] = VITALS_CFG.bp.plausible
    if (!inside(value, VITALS_CFG.bp.plausible))
      return { name, raw, value: null, state: 'implausible', note: `${g(value)} mmHg outside ${g(lo)}–${g(hi)}: re-measure` }
    if (swapped) return { name, raw, value, state: 'recovered', note: `swapped ${g(sys)}/${g(dia)} → ${g(s)}/${g(d)}` }
    return { name, raw, value, state: 'ok', note: '' }
  }
  return { bp_systolic: one('bp_systolic', sys, s), bp_diastolic: one('bp_diastolic', dia, d) }
}

function temp(raw: number | null): VitalReading {
  const c = VITALS_CFG.temp_c
  if (raw == null) return missing('temp_c', raw)
  if (inside(raw, c.plausible)) return { name: 'temp_c', raw, value: raw, state: 'ok', note: '' }
  const candidates: Array<[Range, number, string]> = [
    [c.fahrenheit, ((raw - 32) * 5) / 9, 'read as °F'],
    [c.decimal_slip_x10, raw * 10, 'decimal slip ×10'],
    [c.decimal_slip_div10, raw / 10, 'decimal slip ÷10'],
  ]
  for (const [window, converted, how] of candidates) {
    const value = round1(converted)
    if (inside(raw, window) && inside(value, c.plausible))
      return { name: 'temp_c', raw, value, state: 'recovered', note: `${g(raw)} ${how} → ${g(value)} °C` }
  }
  return { name: 'temp_c', raw, value: null, state: 'implausible', note: `${g(raw)} is not a believable temperature: re-measure` }
}

const USABLE = new Set(['ok', 'recovered'])

type VitalInput = Pick<IntakeRecord, VitalName>

export function cleanVitals(rec: Partial<VitalInput>): CleanVitals {
  const n = (v: number | null | undefined) => (v == null || Number.isNaN(v) ? null : v)
  const readings: Record<VitalName, VitalReading> = {
    ...bp(n(rec.bp_systolic), n(rec.bp_diastolic)),
    pulse_bpm: range('pulse_bpm', n(rec.pulse_bpm), VITALS_CFG.pulse_bpm.plausible, 'bpm'),
    temp_c: temp(n(rec.temp_c)),
    spo2_pct: range('spo2_pct', n(rec.spo2_pct), VITALS_CFG.spo2_pct.plausible, '%'),
  }
  const bpOk = USABLE.has(readings.bp_systolic.state) && USABLE.has(readings.bp_diastolic.state)
  const others = (['pulse_bpm', 'temp_c', 'spo2_pct'] as const).filter((k) => USABLE.has(readings[k].state)).length
  const escalate_on_doubt: string[] = []
  const d = VITALS_CFG.doubt
  const r = readings[d.vital]
  if (r.state === 'implausible' && r.raw != null && inside(r.raw, d.raw_range) && r.raw * d.factor < d.critical_below)
    escalate_on_doubt.push(`SpO2 ${g(r.raw)} looks like ${(r.raw * d.factor).toFixed(0)} % (decimal slip) -> re-measure`)
  return { readings, usable_count: Number(bpOk) + others, escalate_on_doubt }
}

export const VITAL_LABELS: Record<VitalName, { label: string; unit: string; short: string }> = {
  bp_systolic: { label: 'BP systolic', unit: 'mmHg', short: 'SBP' },
  bp_diastolic: { label: 'BP diastolic', unit: 'mmHg', short: 'DBP' },
  pulse_bpm: { label: 'Pulse', unit: 'bpm', short: 'HR' },
  temp_c: { label: 'Temperature', unit: '°C', short: 'Temp' },
  spo2_pct: { label: 'SpO2', unit: '%', short: 'SpO2' },
}
