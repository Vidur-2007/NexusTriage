import { ArrowUp, Check, PenLine, RefreshCcw, Siren } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { useQueueAction } from '@/api/hooks'
import type { LevelOrAbstain, QueueAction, QueueItem, VitalName } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { escalated, LEVELS, urgency, type LevelKey } from '@/design/levels'
import { cn } from '@/lib/cn'
import { translate } from '@/i18n'
import { useLabels } from '@/i18n/labels'
import { VITAL_LABELS } from '@/lib/vitals'
import { useUi } from '@/store/ui'

interface Props {
  visitId: string
  level: LevelOrAbstain
  doubtful: VitalName[]
  onChanged: (item: QueueItem, action: QueueAction) => void
  onRemeasure: (vitals: VitalName[]) => void
  /** Rendered last in the row (the console adds the print-slip button). */
  trailing?: React.ReactNode
}

const OPTIONS: LevelOrAbstain[] = [1, 2, 3, 4, 5, 'ABSTAIN']

function errorText(e: unknown): string {
  const lang = useUi.getState().lang
  if (e instanceof ApiError) return e.status === 403 ? translate(lang, 'action.notAllowed', { detail: String(e.detail) }) : String(e.detail)
  return translate(lang, 'action.noServer')
}

/** Accept / Escalate / Re-measure / Override; every action is written to the audit log by the server. */
export function Actions({ visitId, level, doubtful, onChanged, onRemeasure, trailing }: Props) {
  const { t, levelShort } = useLabels()
  const role = useUi((s) => s.role)
  const mutation = useQueueAction()
  const [open, setOpen] = useState(false)
  const [target, setTarget] = useState<LevelOrAbstain>(level)
  const [reason, setReason] = useState('')

  const run = (action: QueueAction, extra: { new_level?: LevelOrAbstain; reason?: string } = {}, message?: string) =>
    mutation.mutate(
      { visitId, body: { action, new_level: extra.new_level ?? null, reason: extra.reason ?? '', role } },
      {
        onSuccess: (item) => {
          onChanged(item, action)
          toast.success(message ?? t('action.recorded', { action }), { description: t('action.audit', { id: visitId }) })
          setOpen(false)
        },
        onError: (e) => toast.error(errorText(e)),
      },
    )

  const deescalation = urgency(target) > urgency(level)
  const blocked = deescalation && role !== 'doctor'
  const up = escalated(level)

  return (
    <div className="flex flex-wrap gap-2" aria-label={t('action.label')}>
      <Button variant="primary" onClick={() => run('accept', {}, t('action.accepted'))} disabled={mutation.isPending}>
        <Check aria-hidden className="size-4" /> {t('action.accept')}
      </Button>
      <Button onClick={() => run('escalate', { reason: 'nurse escalated' }, t('action.escalatedTo', { level: levelShort(up) }))} disabled={mutation.isPending || level === 1}>
        <ArrowUp aria-hidden className="size-4" /> {t('action.escalate')}
      </Button>
      {level !== 1 && level !== 2 && (
        <Button variant="ghost" onClick={() => run('escalate', { new_level: 1, reason: 'nurse escalated to Level 1' }, t('action.escalatedTo', { level: levelShort(1) }))} disabled={mutation.isPending}>
          <Siren aria-hidden className="size-4" /> {t('action.toL1')}
        </Button>
      )}
      <Button
        onClick={() => {
          onRemeasure(doubtful)
          run('remeasure', { reason: doubtful.length ? `re-measure ${doubtful.map((d) => VITAL_LABELS[d].label).join(', ')}` : 're-measure vitals' }, t('action.remeasureAsked'))
        }}
        disabled={mutation.isPending}
      >
        <RefreshCcw aria-hidden className="size-4" /> {t('action.remeasure')}
      </Button>
      <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (o) { setTarget(level); setReason('') } }}>
        <Button variant="ghost" onClick={() => setOpen(true)} disabled={mutation.isPending}>
          <PenLine aria-hidden className="size-4" /> {t('action.override')}
        </Button>
        <DialogContent title={t('override.title')} description={t('override.description')}>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (!blocked && reason.trim()) run('override', { new_level: target, reason: reason.trim() }, t('action.overriddenTo', { level: levelShort(target) }))
            }}
            className="space-y-4"
          >
            <div role="radiogroup" aria-label={t('override.newLevel')} className="grid grid-cols-3 gap-2">
              {OPTIONS.map((o) => (
                <button
                  key={o}
                  type="button"
                  role="radio"
                  aria-checked={target === o}
                  onClick={() => setTarget(o)}
                  className={cn('rounded-lg border p-2 text-sm transition-colors', target === o ? 'border-accent bg-accent/10' : 'hairline hover:border-text/30')}
                  style={{ color: LEVELS[String(o) as LevelKey].color }}
                >
                  {o === 'ABSTAIN' ? t('override.nurseNow') : t('level.n', { n: o })}
                </button>
              ))}
            </div>
            <div>
              <label htmlFor="override-reason" className="mb-1 block text-xs font-medium text-muted">{t('override.reason')}</label>
              <textarea id="override-reason" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} className="w-full rounded-lg border hairline bg-surface p-2 text-sm focus:border-accent focus:outline-none" />
            </div>
            {blocked && <p className="text-sm text-l2">{t('override.doctorOnly')}</p>}
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-2 text-sm text-muted">
                <LevelBadge level={level} size="sm" /> → <LevelBadge level={target} size="sm" />
              </span>
              <Button type="submit" variant="primary" disabled={blocked || !reason.trim() || target === level || mutation.isPending}>{t('override.save')}</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
      {trailing}
    </div>
  )
}
