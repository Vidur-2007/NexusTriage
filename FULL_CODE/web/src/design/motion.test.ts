import { capDuration, effectiveMotion } from './motion'

describe('motion levels', () => {
  it('caps work pages at clinical', () => {
    expect(effectiveMotion('full', 'work', false)).toBe('clinical')
    expect(effectiveMotion('full', 'story', false)).toBe('full')
  })
  it('reduced motion always wins', () => {
    expect(effectiveMotion('full', 'story', true)).toBe('reduced')
    expect(effectiveMotion('reduced', 'story', false)).toBe('reduced')
  })
  it('clinical durations stay within 200 ms', () => {
    expect(capDuration(0.9, 'clinical')).toBeLessThanOrEqual(0.2)
    expect(capDuration(0.9, 'full')).toBe(0.9)
  })
})
