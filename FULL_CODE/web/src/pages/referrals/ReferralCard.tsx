/**
 * One referral on the board. sent: Acknowledge / Reject. acknowledged: the transfer checklist (every item
 * required before "Patient sent", also enforced by the server) / Reject. A referral still "sent" after
 * ack_warn_min is highlighted.
 */
import { deptName } from '@/api/features/l2-departments'
import { useState } from 'react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { useReferralStatus, type Referral, type ReferralStatus } from '@/api/features/l2-referrals'
import { Button } from '@/components/ui/button'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useUi } from '@/store/ui'

const URGENCY: Record<string, string> = { immediate: 'bg-l1/20 text-l1', urgent: 'bg-l2/20 text-l2', routine: 'bg-track text-muted' }

export function ReferralCard({ referral: r, checklist, ackWarnMin }: { referral: Referral; checklist: string[]; ackWarnMin: number }) {
  const t = useT()
  const role = useUi((s) => s.role)
  const lang = useUi((s) => s.lang)
  const change = useReferralStatus()
  const [ticks, setTicks] = useState<Record<string, boolean>>({})
  const [rejecting, setRejecting] = useState(false)
  const [reason, setReason] = useState('')
  const [open, setOpen] = useState(false)
  const allTicked = checklist.every((k) => ticks[k])

  const move = (status: ReferralStatus, extra: { reason?: string; checklist?: Record<string, boolean> } = {}) =>
    change.mutate(
      { id: r.id, status, role, ...extra },
      { onError: (e) => toast.error(e instanceof ApiError ? String(e.detail) : t('f.referrals.failed')) },
    )

  return (
    <li data-testid="l2-referral" data-status={r.status} className={cn('space-y-2 rounded-xl border p-3 text-sm', r.ack_overdue ? 'border-l1/70 bg-l1/5' : 'hairline bg-surface/60')}>
      <div className="flex flex-wrap items-center gap-2">
        {r.token !== null && <span className="tabular rounded-md bg-track px-1.5 font-semibold">{t('f.referrals.token', { token: r.token })}</span>}
        <span className={cn('rounded-full px-2 text-xs', URGENCY[r.urgency] ?? URGENCY.routine)}>{t(`f.referrals.urgency.${r.urgency}`)}</span>
        <span className="text-xs text-muted">{t('f.referrals.from', { dept: r.from_department ? deptName(lang, r.from_department) : '–' })}</span>
        <span className="tabular ml-auto text-xs text-muted">{t('f.referrals.age', { min: Math.round(r.age_min) })}</span>
      </div>
      <p className="font-medium">{r.reason}</p>
      {r.ack_overdue && <p role="status" className="text-xs font-semibold text-l1">{t('f.referrals.ackOverdue', { min: ackWarnMin })}</p>}
      <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="text-xs text-accent underline">{t('f.referrals.note')}</button>
      {open && <pre className="whitespace-pre-wrap rounded-lg bg-bg/60 p-2 font-sans text-xs leading-relaxed">{r.note}</pre>}

      {r.status === 'acknowledged' && (
        <fieldset className="space-y-1 rounded-lg border hairline p-2">
          <legend className="px-1 text-xs font-semibold">{t('f.referrals.checklistTitle')}</legend>
          {checklist.map((k) => (
            <label key={k} className="flex items-center gap-2 text-xs">
              <input type="checkbox" checked={!!ticks[k]} onChange={(e) => setTicks({ ...ticks, [k]: e.target.checked })} />
              {t(`f.referrals.check.${k}`)}
            </label>
          ))}
          {!allTicked && <p className="text-[11px] text-muted">{t('f.referrals.checklistHint')}</p>}
        </fieldset>
      )}

      {rejecting ? (
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); if (reason.trim()) move('rejected', { reason: reason.trim() }) }}>
          <input aria-label={t('f.referrals.rejectReason')} placeholder={t('f.referrals.rejectReason')} value={reason} onChange={(e) => setReason(e.target.value)} className="h-8 min-w-0 flex-1 rounded-lg border hairline bg-surface px-2 text-xs" />
          <Button size="sm" type="submit" disabled={!reason.trim() || change.isPending}>{t('f.referrals.reject')}</Button>
        </form>
      ) : (
        (r.status === 'sent' || r.status === 'acknowledged') && (
          <div className="flex flex-wrap gap-2">
            {r.status === 'sent' && <Button size="sm" variant="primary" onClick={() => move('acknowledged')} disabled={change.isPending}>{t('f.referrals.acknowledge')}</Button>}
            {r.status === 'acknowledged' && (
              <Button size="sm" variant="primary" onClick={() => move('completed', { checklist: ticks })} disabled={!allTicked || change.isPending}>{t('f.referrals.patientSent')}</Button>
            )}
            <Button size="sm" variant="ghost" onClick={() => setRejecting(true)}>{t('f.referrals.reject')}</Button>
          </div>
        )
      )}
      {(r.status === 'completed' || r.status === 'rejected') && (
        <p className="text-xs text-muted">
          {t(`f.referrals.status.${r.status}`)}
          {r.history.at(-1)?.reason ? `: ${r.history.at(-1)?.reason}` : ''} · {r.history.at(-1)?.at.slice(11, 16)}
        </p>
      )}
    </li>
  )
}
