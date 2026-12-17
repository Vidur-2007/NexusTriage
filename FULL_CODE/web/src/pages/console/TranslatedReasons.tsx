/**
 * "Show reasons in my language" (Hindi/Telugu) under the result's reasons, via POST /api/llm/translate.
 * Shown only when the LLM layer is on and the UI language is hi or te. Text only: the level, flags and
 * department on the card never change.
 */
import { Languages, Loader2 } from 'lucide-react'
import { useLlmStatus, useTranslateReasons } from '@/api/hooks'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export function TranslatedReasons({ reasons }: { reasons: string[] }) {
  const t = useT()
  const lang = useUi((s) => s.lang)
  const status = useLlmStatus()
  const translate = useTranslateReasons()
  if (lang === 'en' || !status.data?.enabled || !status.data.languages.includes(lang)) return null

  const lines = translate.data?.lang === lang ? translate.data.lines : null
  if (lines) {
    return (
      <div className="mt-2 rounded-md border hairline p-2">
        <ol lang={lang} className="list-inside list-decimal space-y-1 text-sm marker:text-muted">
          {lines.map((l, i) => <li key={i}>{l}</li>)}
        </ol>
        <p className="mt-1 text-xs text-muted">{t('llm.note')}</p>
      </div>
    )
  }
  return (
    <button
      type="button"
      disabled={translate.isPending}
      onClick={() => translate.mutate({ reasons, lang })}
      className="mt-2 inline-flex items-center gap-1.5 text-xs text-muted hover:text-text"
    >
      {translate.isPending ? <Loader2 aria-hidden className="size-3.5 animate-spin" /> : <Languages aria-hidden className="size-3.5" />}
      {translate.isError ? t('llm.unavailable') : t('llm.translateReasons')}
    </button>
  )
}
