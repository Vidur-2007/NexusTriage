/** F32: the doctor's "Refer" dialog. The note starts from the handover summary (or the stored triage). */
import { deptName } from '@/api/features/l2-departments'
import { useUi } from '@/store/ui'
import { Send } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { fetchPrefill, prefillBody, useBoard, useCreateReferral, type Prefill } from '@/api/features/l2-referrals'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

const field = 'w-full rounded-lg border hairline bg-surface p-2 text-sm focus:border-accent focus:outline-none'

export function ReferDialog({ visitId, role = 'doctor' }: { visitId: string; role?: string }) {
  const t = useT()
  const lang = useUi((s) => s.lang)
  const board = useBoard()
  const create = useCreateReferral()
  const [open, setOpen] = useState(false)
  const [dept, setDept] = useState('')
  const [urgency, setUrgency] = useState('routine')
  const [reason, setReason] = useState('')
  const [body, setBody] = useState('')
  const [source, setSource] = useState<Prefill['source'] | null>(null)

  const onOpen = (o: boolean) => {
    setOpen(o)
    if (!o) return
    setDept('')
    setUrgency('routine')
    setReason('')
    setBody('')
    setSource(null)
    void fetchPrefill(visitId)
      .then((p) => {
        setBody(prefillBody(p.note))
        setSource(p.source)
      })
      .catch(() => setSource('triage'))
  }
  const send = () =>
    create.mutate(
      { visit_id: visitId, to_department: dept, urgency, reason: reason.trim(), note: [body.trim(), `Reason for referral: ${reason.trim()}`].filter(Boolean).join('\n'), role },
      {
        onSuccess: (r) => {
          toast.success(t('f.referrals.sentToast', { dept: deptName(lang, r.to_department) }))
          setOpen(false)
        },
        onError: (e) => toast.error(e instanceof ApiError ? String(e.detail) : t('f.referrals.failed')),
      },
    )

  return (
    <Dialog open={open} onOpenChange={onOpen}>
      <Button variant="ghost" onClick={() => onOpen(true)}>
        <Send aria-hidden className="size-4" /> {t('f.referrals.refer')}
      </Button>
      <DialogContent title={t('f.referrals.referTitle')} description={t('f.referrals.referDescription')}>
        <form onSubmit={(e) => { e.preventDefault(); if (dept && reason.trim()) send() }} className="space-y-3">
          <div>
            <label htmlFor="refer-dept" className="block text-xs font-medium text-muted">{t('f.referrals.department')}</label>
            <select id="refer-dept" required value={dept} onChange={(e) => setDept(e.target.value)} className={cn(field, 'mt-1 h-10')}>
              <option value="" disabled>–</option>
              {(board.data?.departments ?? []).map((d) => <option key={d} value={d}>{deptName(lang, d)}</option>)}
            </select>
          </div>
          <div role="radiogroup" aria-label={t('f.referrals.urgency')} className="flex gap-2">
            {(board.data?.urgencies ?? ['routine', 'urgent', 'immediate']).map((u) => (
              <button key={u} type="button" role="radio" aria-checked={urgency === u} onClick={() => setUrgency(u)} className={cn('flex-1 rounded-lg border px-2 py-1.5 text-sm', urgency === u ? 'border-accent bg-accent/15' : 'hairline text-muted')}>
                {t(`f.referrals.urgency.${u}`)}
              </button>
            ))}
          </div>
          <div>
            <label htmlFor="refer-reason" className="block text-xs font-medium text-muted">{t('f.referrals.reason')}</label>
            <input id="refer-reason" required maxLength={300} value={reason} onChange={(e) => setReason(e.target.value)} className={cn(field, 'mt-1 h-10')} />
          </div>
          <div>
            <label htmlFor="refer-note" className="block text-xs font-medium text-muted">{source === 'handover' ? t('f.referrals.noteFromHandover') : t('f.referrals.noteFromTriage')}</label>
            <textarea id="refer-note" rows={6} maxLength={1800} value={body} onChange={(e) => setBody(e.target.value)} className={cn(field, 'mt-1 font-mono text-xs leading-relaxed')} />
          </div>
          <div className="flex justify-end">
            <Button type="submit" variant="primary" disabled={!dept || !reason.trim() || create.isPending}>{t('f.referrals.send')}</Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}
