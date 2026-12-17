import { describe, expect, it } from 'vitest'
import en from './en.json'
import hi from './hi.json'
import te from './te.json'
import { translate, type MessageKey } from './index'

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
