import { cleanVitals } from './vitals'

// Same cases and notes as backend tests/core/test_vitals.py and the captured /api/rules/test fixtures.
describe('cleanVitals (port of nexus/vitals.py)', () => {
  it('reads 102.7 in the °C box as °F', () => {
    const r = cleanVitals({ temp_c: 102.7 }).readings.temp_c
    expect(r).toMatchObject({ value: 39.3, state: 'recovered', note: '102.7 read as °F → 39.3 °C' })
  })
  it('matches the server note for 101.3', () => {
    expect(cleanVitals({ temp_c: 101.3 }).readings.temp_c.note).toBe('101.3 read as °F → 38.5 °C')
  })
  it('never guesses pulse 722', () => {
    expect(cleanVitals({ pulse_bpm: 722 }).readings.pulse_bpm).toMatchObject({ value: null, state: 'implausible', note: '722 bpm outside 25–250: re-measure' })
  })
  it('treats BP 0/0 as not measured', () => {
    const v = cleanVitals({ bp_systolic: 0, bp_diastolic: 0 })
    expect(v.readings.bp_systolic.state).toBe('missing')
    expect(v.usable_count).toBe(0)
  })
  it('swaps a reversed BP pair and counts it once', () => {
    const v = cleanVitals({ bp_systolic: 80, bp_diastolic: 120, pulse_bpm: 90 })
    expect(v.readings.bp_systolic).toMatchObject({ value: 120, state: 'recovered' })
    expect(v.usable_count).toBe(2)
  })
  it('flags a decimal-slip SpO2 for escalation on doubt', () => {
    expect(cleanVitals({ spo2_pct: 8.8 }).escalate_on_doubt).toHaveLength(1)
  })
})
