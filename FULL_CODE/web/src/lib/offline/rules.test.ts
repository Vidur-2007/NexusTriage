import { describe, expect, it } from 'vitest'
import rulesTest from '@/mocks/fixtures/rules_test.json'
import agreement from './agreement.json'
import { offlineFloor, type OfflineRules, type RuleInput } from './rules'

const cfg = agreement.offline_rules as unknown as OfflineRules
type Expect = { readings: Record<string, [string, number | null, string]>; level: number; hits: [string, number, string][] }

describe('F29 TypeScript rule port agrees with POST /api/rules/test', () => {
  const cases = Object.entries(agreement.cases as unknown as Record<string, { request: RuleInput; expect: Expect }>)

  it('covers every rule boundary case the backend wrote', () => {
    expect(cases.length).toBeGreaterThanOrEqual(90)
  })

  it.each(cases)('%s', (_name, c) => {
    const got = offlineFloor(c.request, cfg)
    expect(Object.fromEntries(Object.entries(got.readings).map(([n, r]) => [n, [r.state, r.value, r.note]]))).toEqual(c.expect.readings)
    expect(got.level).toBe(c.expect.level)
    expect(got.hits.map((h) => [h.rule_id, h.max_level, h.reason])).toEqual(c.expect.hits)
  })

  it.each(Object.entries(rulesTest))('mocks/fixtures/rules_test.json %s', (_name, c) => {
    const got = offlineFloor(c.request as RuleInput, cfg)
    const floor = c.response.floor
    expect(got.level).toBe(floor.max_allowed_level)
    expect(got.hits.map((h) => [h.rule_id, h.reason])).toEqual(floor.hits.map((h) => [h.rule_id, h.reason]))
    for (const [n, r] of Object.entries(c.response.vitals.readings)) {
      expect(got.readings[n as keyof typeof got.readings]).toEqual({ state: r.state, value: r.value, note: r.note })
    }
  })
})
