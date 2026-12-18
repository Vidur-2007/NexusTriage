/** Tiny JSON dictionary loader (en, hi, te). Clinical codes stay English everywhere. */
import { useCallback } from 'react'
import { useUi, type Lang } from '@/store/ui'
import en from './en.json'
import hi from './hi.json'
import te from './te.json'

export type MessageKey = keyof typeof en
export type Vars = Record<string, string | number | undefined>
const dictionaries: Record<Lang, Partial<Record<MessageKey, string>>> = { en, hi, te }

/** The message in `lang` (English when missing), with each `{name}` replaced from `vars`. */
export function translate(lang: Lang, key: MessageKey, vars?: Vars): string {
  const text = dictionaries[lang][key] ?? en[key]
  return vars ? text.replace(/\{(\w+)\}/g, (m, name: string) => (name in vars ? String(vars[name] ?? '') : m)) : text
}

export function useT() {
  const lang = useUi((s) => s.lang)
  return useCallback((key: MessageKey, vars?: Vars) => translate(lang, key, vars), [lang])
}

export function useLang(): Lang {
  return useUi((s) => s.lang)
}
