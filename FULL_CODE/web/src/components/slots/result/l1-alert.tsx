/** F1: the alert's state on the console result card (open with countdown, escalated, acknowledged). Owner: L1. */
import { BellRing } from 'lucide-react'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { fmtCountdown, useAckAlert, useAlerts } from '@/api/features/l1-alerts'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { useUi } from '@/store/ui'

export const order = 10

export default function ResultAlert({ result }: ResultSlotProps) {
  const t = useT()
  const role = useUi((s) => s.role)
  const ack = useAckAlert()
  const { data } = useAlerts('all', result.visit_id)
  const alert = data?.alerts[0]
  if (!alert) return null
  const by = alert.acked_role === 'simulated' || alert.acked_role === 'nurse' || alert.acked_role === 'doctor' ? alert.acked_role : 'nurse'
  const live = alert.status === 'open' || alert.status === 'escalated'
  return (
    <div className={cn('flex flex-wrap items-center gap-2 rounded-lg border px-3 py-2 text-sm', alert.status === 'escalated' ? 'border-l1/60 bg-l1/10 text-l1' : 'hairline')}>
      <BellRing aria-hidden className="size-4" />
      {alert.status === 'open' && <span className="tabular">{t('f.alerts.open', { time: fmtCountdown(alert.remaining_s ?? 0) })}</span>}
      {alert.status === 'escalated' && <span>{t('f.alerts.escalatedTo', { to: alert.escalate_to })} · {t('f.alerts.notAcked')}</span>}
      {alert.status === 'acked' && (
        <span className="tabular">{t('f.alerts.acked', { s: Math.round(alert.ack_s ?? 0), role: t(`f.alerts.role.${by}`) })}</span>
      )}
      {alert.status === 'closed' && <span className="text-muted">{t('f.alerts.closed')}</span>}
      {alert.simulated && <SimulatedTag tooltip={t('f.alerts.simulatedAck')} />}
      {live && (
        <button type="button" disabled={ack.isPending} onClick={() => ack.mutate({ id: alert.id, role })} className="ml-auto rounded-lg bg-accent px-3 py-1 text-sm font-medium text-bg disabled:opacity-60">
          {t('f.alerts.ack')}
        </button>
      )}
    </div>
  )
}
