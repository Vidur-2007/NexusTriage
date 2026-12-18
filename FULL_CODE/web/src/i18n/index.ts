/**
 * Tiny JSON dictionary loader (en, hi, te). Clinical codes stay English everywhere.
 * Feature packs add `features/<feature>.json` shaped `{ "en": {…}, "hi": {…}, "te": {…} }` with keys
 * `f.<feature>.…` (docs/specs/features/00-OVERALL-SPEC.md Section 4.2); they are merged here, and
 * nobody edits en.json / hi.json / te.json after the scaffold.
 */
import { useCallback } from 'react'
import { useUi, type Lang } from '@/store/ui'
import en from './en.json'
import hi from './hi.json'
import te from './te.json'

export type CoreKey = keyof typeof en
export type FeatureKey = `f.${string}`
export type MessageKey = CoreKey | FeatureKey
export type Vars = Record<string, string | number | undefined>
export type FeatureMessages = Partial<Record<Lang, Record<string, string>>>

/** Merge feature dictionaries (glob result) into one map per language. */
export function mergeFeatureMessages(modules: Record<string, FeatureMessages>): Record<Lang, Record<string, string>> {
  const out: Record<Lang, Record<string, string>> = { en: {}, hi: {}, te: {} }
  for (const file of Object.keys(modules).sort())
    for (const lang of ['en', 'hi', 'te'] as const) Object.assign(out[lang], modules[file]?.[lang] ?? {})
  return out
}

export const featureModules = import.meta.glob<FeatureMessages>('./features/*.json', { eager: true, import: 'default' })
const features = mergeFeatureMessages(featureModules)

const dictionaries: Record<Lang, Record<string, string>> = {
  en: { ...features.en, ...en },
  hi: { ...features.hi, ...hi },
  te: { ...features.te, ...te },
}

/** The message in `lang` (English when missing, else the key itself), with each `{name}` replaced from `vars`. */
export function translate(lang: Lang, key: MessageKey, vars?: Vars): string {
  const text = dictionaries[lang][key] ?? dictionaries.en[key] ?? key
  return vars ? text.replace(/\{(\w+)\}/g, (m, name: string) => (name in vars ? String(vars[name] ?? '') : m)) : text
}

export function useT() {
  const lang = useUi((s) => s.lang)
  return useCallback((key: MessageKey, vars?: Vars) => translate(lang, key, vars), [lang])
}

export function useLang(): Lang {
  return useUi((s) => s.lang)
}
