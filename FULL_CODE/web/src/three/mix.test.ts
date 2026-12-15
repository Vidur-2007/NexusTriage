import { LANE_SHARES, LABEL_MIX, laneFor } from './mix'
import { ruleVital } from '@/lib/ruleVital'

describe('particle lane mix', () => {
  it('shares sum to 1 and keep the training label ratios', () => {
    expect(LANE_SHARES.reduce((a, b) => a + b, 0)).toBeCloseTo(1, 6)
    expect(LANE_SHARES[0]! / LANE_SHARES[3]!).toBeCloseTo(LABEL_MIX[0] / LABEL_MIX[3], 6)
  })
  it('stratified assignment gives every lane its share, even Level 1', () => {
    const n = 6000
    const counts = Array(6).fill(0) as number[]
    for (let i = 0; i < n; i++) counts[laneFor(i, n)]! += 1
    counts.forEach((c, lane) => expect(Math.abs(c / n - LANE_SHARES[lane]!)).toBeLessThan(0.001))
    expect(counts[0]).toBeGreaterThan(15)
  })
})

describe('ruleVital', () => {
  it.each([
    ['spo2_pct < 85', 'spo2'],
    ['bp_systolic < 70 + 2 × age (years); age 1 y to < 10 y', 'bp'],
    ['pulse_bpm > 180; age < 3 months', 'pulse'],
    ['temp_c >= 39.1; age ≥ 3 months', 'temp'],
    ['any red flag (Section 4) found in the complaint', 'other'],
  ])('%s → %s', (condition, vital) => expect(ruleVital({ condition })).toBe(vital))
})
