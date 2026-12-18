import { describe, expect, it } from 'vitest'
import en from './en.json'
import hi from './hi.json'
import te from './te.json'
import { featureModules, mergeFeatureMessages, translate, type MessageKey } from './index'

const keys = Object.keys(en) as MessageKey[]

describe('i18n dictionaries', () => {
  it.each([
    ['hi', hi, /[ऀ-ॿ]/],
    ['te', te, /[ఀ-౿]/],
  ] as const)('%s has every English key, in its own script', (_lang, dict, script) => {
    expect(Object.keys(dict).sort()).toEqual([...keys].sort())
    for (const key of keys) expect((dict as Record<string, string>)[key]).toMatch(script)
  })

  it('translates to Telugu and falls back to English for nothing', () => {
    expect(translate('te', 'action.accept')).toBe('అంగీకరించండి')
    expect(translate('en', 'action.accept')).toBe('Accept')
    expect(translate('hi', 'action.accept')).toBe('स्वीकार करें')
  })

  it('keeps keyboard hints and numbers', () => {
    for (const dict of [hi, te] as Array<Record<string, string>>) {
      expect(dict['console.emptyHint']).toContain('Alt+1')
      expect(dict['console.empty']).toContain('Enter')
    }
  })
})

describe('feature dictionaries (i18n/features/*.json)', () => {
  it('merges per language, later files after earlier ones', () => {
    const merged = mergeFeatureMessages({
      './features/l2-wait.json': { en: { 'f.wait.title': 'Wait' }, hi: { 'f.wait.title': 'प्रतीक्षा' }, te: { 'f.wait.title': 'వేచి' } },
      './features/l1-alerts.json': { en: { 'f.alerts.ack': 'Acknowledge' }, hi: {}, te: {} },
    })
    expect(merged.en).toEqual({ 'f.alerts.ack': 'Acknowledge', 'f.wait.title': 'Wait' })
    expect(merged.hi).toEqual({ 'f.wait.title': 'प्रतीक्षा' })
  })

  it('accepts f.* keys and falls back to English, then to the key', () => {
    const key: MessageKey = 'f.nobody.yet'
    expect(translate('te', key)).toBe('f.nobody.yet')
    expect(translate('hi', 'simulated.label')).toBe('सिम्युलेटेड')
  })

  it.each(Object.entries(featureModules))('%s has en, hi and te with the same f.<feature>. keys', (path, dict) => {
    const feature = path.split('/').pop()!.replace(/\.json$/, '').replace(/^l[123]-/, '')
    const en = Object.keys(dict.en ?? {}).sort()
    expect(en.length).toBeGreaterThan(0)
    for (const k of en) expect(k.startsWith(`f.${feature}.`)).toBe(true)
    expect(Object.keys(dict.hi ?? {}).sort()).toEqual(en)
    expect(Object.keys(dict.te ?? {}).sort()).toEqual(en)
  })
})

