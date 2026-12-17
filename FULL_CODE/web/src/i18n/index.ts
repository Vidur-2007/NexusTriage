/** Tiny JSON dictionary loader (en, hi, te). Clinical codes stay English everywhere. */
import { useCallback } from 'react'
import { useUi, type Lang } from '@/store/ui'
import en from './en.json'
import hi from './hi.json'
import te from './te.json'

export type MessageKey = keyof typeof en
const dictionaries: Record<Lang, Partial<Record<MessageKey, string>>> = { en, hi, te }

export function translate(lang: Lang, key: MessageKey): string {
  return dictionaries[lang][key] ?? en[key]
}

export function useT() {
  const lang = useUi((s) => s.lang)
  return useCallback((key: MessageKey) => translate(lang, key), [lang])
}
