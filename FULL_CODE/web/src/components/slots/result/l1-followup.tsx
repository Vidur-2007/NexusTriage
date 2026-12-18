/**
 * F13: "Ask 2 quick questions" on the console result card when the bank has questions for this visit.
 * The dialog asks them in the screen language with large tap targets; "See updated triage" re-triages the
 * form with the answers through the what-if path (nothing queued) and shows "Level 3 → Level 2:
 * RF_DENGUE_WARNING"; "Use updated triage" is a normal re-triage of the same visit (source "followup",
 * audited) and the card shows the new result. Owner: L1.
 */
import { Check, MessageCircleQuestion } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import {
  replaceResult,
  toggle,
  useApplyFollowup,
  useFollowupPreview,
  useFollowupQuestions,
  type Answers,
  type FollowupPreview,
} from '@/api/features/l1-followup'
import type { LevelOrAbstain } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { useLabels } from '@/i18n/labels'
import { cn } from '@/lib/cn'
import { useUi } from '@/store/ui'

export const order = 25

const asLevel = (level: string): LevelOrAbstain => (level === 'ABSTAIN' ? 'ABSTAIN' : (Number(level) as LevelOrAbstain))

function Summary({ preview }: { preview: FollowupPreview }) {
  const { t, levelShort } = useLabels()
  const { before, after, new_flags: flags } = preview
  const text =
    before.level !== after.level
      ? `${levelShort(before.level)} → ${levelShort(after.level)}${flags.length ? `: ${flags.join(', ')}` : ''}`
      : flags.length
        ? t('f.followup.unchangedFlags', { level: levelShort(before.level), flags: flags.join(', ') })
        : t('f.followup.noChange', { level: levelShort(before.level) })
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2" aria-hidden>
        <LevelBadge level={before.level} size="sm" />
        {before.level !== after.level && (
          <>
            → <LevelBadge level={after.level} size="sm" />
          </>
        )}
      </div>
      <p role="status" className={cn('font-display text-lg font-semibold', preview.changed ? 'text-text' : 'text-muted')}>
        {text}
      </p>
      {preview.kept_level && <p className="text-sm text-l3">{t('f.followup.kept', { level: levelShort(asLevel(preview.kept_level)) })}</p>}
      {preview.record.chief_complaint && <p className="text-sm text-muted">{t('f.followup.complaint', { text: preview.record.chief_complaint })}</p>}
    </div>
  )
}

export default function ResultFollowup({ result }: ResultSlotProps) {
  const { t, levelShort } = useLabels()
  const lang = useUi((s) => s.lang)
  const { data } = useFollowupQuestions(result.visit_id)
  const preview = useFollowupPreview()
  const apply = useApplyFollowup()
  const [open, setOpen] = useState(false)
  const [answers, setAnswers] = useState<Answers>({})
  const questions = data?.questions ?? []
  if (questions.length === 0) return null

  const answered = Object.values(answers).some((ids) => ids.length > 0)
  const failed = (e: unknown) => toast.error(t('f.followup.failed', { detail: e instanceof ApiError ? String(e.detail) : String(e) }))
  const start = () => {
    setAnswers({})
    preview.reset()
    setOpen(true)
  }
  const see = () => preview.mutate({ visit_id: result.visit_id, answers }, { onError: failed })
  const use = (p: FollowupPreview) =>
    apply.mutate(p.record, {
      onSuccess: (r) => {
        replaceResult({ result: r, record: p.record })
        setOpen(false)
        toast.success(t('f.followup.used', { level: levelShort(p.kept_level ? asLevel(p.kept_level) : r.level) }))
      },
      onError: failed,
    })

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <Button onClick={start}>
        <MessageCircleQuestion aria-hidden className="size-4" />
        {questions.length === 1 ? t('f.followup.ask1') : t('f.followup.ask', { n: questions.length })}
      </Button>
      <DialogContent title={t('f.followup.title')} description={t('f.followup.description')} className="max-h-[90dvh] w-[min(94vw,36rem)] overflow-y-auto">
        {preview.data ? (
          <div className="space-y-5">
            <Summary preview={preview.data} />
            <div className="flex flex-wrap justify-end gap-2">
              <Button variant="ghost" onClick={() => preview.reset()}>{t('f.followup.back')}</Button>
              <Button onClick={() => setOpen(false)}>{t('f.followup.keep')}</Button>
              <Button variant="primary" onClick={() => use(preview.data)} disabled={apply.isPending || !preview.data.changed}>
                {t('f.followup.use')}
              </Button>
            </div>
          </div>
        ) : (
          <div className="space-y-5">
            {questions.map((q) => {
              const ticked = answers[q.id] ?? []
              return (
                <fieldset key={q.id} data-question={q.id}>
                  <legend className="font-medium">{q.text[lang] || q.text.en}</legend>
                  <p className="mb-2 text-xs text-muted">{q.multi ? t('f.followup.pickMany') : t('f.followup.pickOne')}</p>
                  <div role={q.multi ? 'group' : 'radiogroup'} aria-label={q.text[lang] || q.text.en} className="grid gap-2 sm:grid-cols-2">
                    {q.options.map((o) => {
                      const on = ticked.includes(o.id)
                      return (
                        <button
                          key={o.id}
                          type="button"
                          role={q.multi ? 'checkbox' : 'radio'}
                          aria-checked={on}
                          onClick={() => setAnswers((a) => ({ ...a, [q.id]: toggle(q, a[q.id] ?? [], o.id) }))}
                          className={cn(
                            'flex min-h-12 items-center gap-2 rounded-lg border px-3 py-2 text-left text-base transition-colors',
                            on ? 'border-accent bg-accent/10' : 'hairline hover:border-text/30',
                            o.none && 'text-muted',
                          )}
                        >
                          <span aria-hidden className={cn('grid size-5 shrink-0 place-items-center rounded border', q.multi ? 'rounded' : 'rounded-full', on ? 'border-accent bg-accent text-bg' : 'hairline')}>
                            {on && <Check className="size-3.5" />}
                          </span>
                          {o.label[lang] || o.label.en}
                        </button>
                      )
                    })}
                  </div>
                </fieldset>
              )
            })}
            <div className="flex items-center justify-end gap-3">
              {!answered && <span className="text-xs text-muted">{t('f.followup.noAnswers')}</span>}
              <Button variant="primary" onClick={see} disabled={!answered || preview.isPending}>{t('f.followup.preview')}</Button>
            </div>
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
