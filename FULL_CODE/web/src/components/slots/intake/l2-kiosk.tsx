/**
 * F16 (L2): "Kiosk drafts (n)" in the console toolbar. Picking one marks it used (so no one else loads it)
 * and fills the form with the patient's answers; vitals stay empty and are ringed for the nurse to measure.
 */
import { MonitorSmartphone } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { setConsent } from '@/api/features/l2-consent'
import { draftToForm, useConsumeDraft, useKioskDrafts, type KioskDraft } from '@/api/features/l2-kiosk'
import { useFeed } from '@/api/feed'
import { useQueryClient } from '@tanstack/react-query'
import type { IntakeSlotProps } from '@/components/slots/IntakeSlots'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useUi } from '@/store/ui'

export const order = 20

export default function L2KioskDrafts({ load }: IntakeSlotProps) {
  const t = useT()
  const role = useUi((s) => s.role)
  const qc = useQueryClient()
  const drafts = useKioskDrafts()
  const consume = useConsumeDraft()
  const [open, setOpen] = useState(false)
  useFeed(() => void qc.invalidateQueries({ queryKey: ['l2', 'kiosk', 'drafts'] }), ['kiosk.*'])

  const list = drafts.data ?? []
  if (list.length === 0 && !open) return null

  const pick = (d: KioskDraft) =>
    consume.mutate(
      { id: d.id, role },
      {
        onSuccess: (used) => {
          const { values, check } = draftToForm(used.draft)
          load(values, { check })
          setConsent(used.consent) // F43: the patient's kiosk answer pre-ticks the console
          setOpen(false)
          toast.success(t('f.kiosk.loaded', { code: used.code }))
        },
        onError: (e) => toast.error(e instanceof ApiError && e.status === 409 ? t('f.kiosk.taken', { code: d.code }) : String(e.message)),
      },
    )
  const urgentCount = list.filter((d) => d.urgent.length > 0).length

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={cn(
          'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs',
          urgentCount ? 'border-l1 text-l1' : 'hairline text-muted hover:border-accent hover:text-text',
        )}
      >
        <MonitorSmartphone aria-hidden className="size-3.5" />
        {t('f.kiosk.drafts', { n: list.length })}
      </button>
      <DialogContent title={t('f.kiosk.draftsTitle')} description={t('f.kiosk.draftsHint')}>
        {list.length === 0 ? (
          <p className="text-sm text-muted">{t('f.kiosk.draftsEmpty')}</p>
        ) : (
          <ul className="max-h-[60vh] space-y-2 overflow-y-auto">
            {list.map((d) => (
              <li key={d.id} className={cn('flex items-start gap-3 rounded-lg border p-3', d.urgent.length ? 'border-l1/60 bg-l1/5' : 'hairline')}>
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-2 text-sm">
                    <span className="tabular font-semibold">{d.code}</span>
                    {d.urgent.length > 0 && <span className="rounded-full bg-l1/20 px-2 text-xs font-medium text-l1">{t('f.kiosk.urgentTag')}</span>}
                    <span className="tabular text-xs text-muted">
                      {d.draft.age_years} {d.draft.sex} · {t('f.kiosk.ago', { min: Math.max(0, Math.round((drafts.dataUpdatedAt - Date.parse(d.created_at)) / 60_000)) })}
                      {d.speaker === 'family' && <> · {t('f.kiosk.byFamily')}</>}
                    </span>
                  </p>
                  <p className="mt-1 text-sm">{d.problem_labels.join(', ')}</p>
                  {d.other_text && <p className="mt-0.5 text-sm text-muted">“{d.other_text}”</p>}
                </div>
                <Button size="sm" variant={d.urgent.length ? 'primary' : 'secondary'} onClick={() => pick(d)} disabled={consume.isPending}>
                  {t('f.kiosk.load')}
                </Button>
              </li>
            ))}
          </ul>
        )}
      </DialogContent>
    </Dialog>
  )
}
