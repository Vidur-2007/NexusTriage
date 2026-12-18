/** The existing queue override (action "override", role doctor, reason required) for the patient in the room. */
import { PenLine } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { useQueueAction } from '@/api/hooks'
import type { LevelOrAbstain } from '@/api/types'
import { LevelBadge } from '@/components/LevelBadge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { LEVELS, type LevelKey } from '@/design/levels'
import { useLabels } from '@/i18n/labels'
import { cn } from '@/lib/cn'

const OPTIONS: LevelOrAbstain[] = [1, 2, 3, 4, 5, 'ABSTAIN']

export function DoctorOverride({ visitId, level, onDone }: { visitId: string; level: LevelOrAbstain; onDone: () => void }) {
  const { t, levelShort } = useLabels()
  const mutation = useQueueAction()
  const qc = useQueryClient()
  const [open, setOpen] = useState(false)
  const [target, setTarget] = useState<LevelOrAbstain>(level)
  const [reason, setReason] = useState('')

  const save = () =>
    mutation.mutate(
      // The doctor's own screen acts as the doctor; with sign-in on (F18) the server takes the role from the session.
      { visitId, body: { action: 'override', new_level: target, reason: reason.trim(), role: 'doctor' } },
      {
        onSuccess: () => {
          toast.success(t('action.overriddenTo', { level: levelShort(target) }), { description: t('action.audit', { id: visitId }) })
          setOpen(false)
          void qc.invalidateQueries({ queryKey: ['l2', 'handover', visitId] })
          onDone()
        },
        onError: (e) => toast.error(e instanceof ApiError ? String(e.detail) : t('action.noServer')),
      },
    )

  return (
    <Dialog open={open} onOpenChange={(o) => { setOpen(o); if (o) { setTarget(level); setReason('') } }}>
      <Button variant="ghost" onClick={() => setOpen(true)} disabled={mutation.isPending}>
        <PenLine aria-hidden className="size-4" /> {t('f.doctor.override')}
      </Button>
      <DialogContent title={t('override.title')} description={t('override.description')}>
        <form onSubmit={(e) => { e.preventDefault(); if (reason.trim() && target !== level) save() }} className="space-y-4">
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
            <label htmlFor="doctor-override-reason" className="mb-1 block text-xs font-medium text-muted">{t('override.reason')}</label>
            <textarea id="doctor-override-reason" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} className="w-full rounded-lg border hairline bg-surface p-2 text-sm focus:border-accent focus:outline-none" />
          </div>
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-2 text-sm text-muted">
              <LevelBadge level={level} size="sm" /> → <LevelBadge level={target} size="sm" />
            </span>
            <Button type="submit" variant="primary" disabled={!reason.trim() || target === level || mutation.isPending}>{t('override.save')}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
