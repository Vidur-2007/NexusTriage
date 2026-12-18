/**
 * F9 overload banner (L3), rendered once by the overlay slot host. Lists departments that are busy or
 * overloaded in the last hour of queue time, with a suggestion line. Capacities are team-chosen, so every
 * line says "simulated". Nothing here acts: staff decide.
 */
import { AlertTriangle, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { useOpsLive, useOverloadT, type DepartmentLoad } from '@/api/features/l3-overload'
import { SimulatedTag } from '@/components/SimulatedTag'
import { cn } from '@/lib/cn'

export const order = 30
const SHOWN = 2

const signature = (alerts: DepartmentLoad[]) => alerts.map((d) => `${d.department}:${d.status}`).join('|')

export default function OverloadBanner() {
  const { t, dept, suggestion } = useOverloadT()
  const live = useOpsLive()
  const [hidden, setHidden] = useState<string | null>(null)
  const alerts = (live.data?.departments ?? []).filter((d) => d.status !== 'ok')
  const sig = signature(alerts)
  if (!alerts.length || hidden === sig) return null
  const worst = alerts[0]!.status

  return (
    <section
      role="status"
      aria-label={t('f.overload.banner.label')}
      className={cn(
        'fixed bottom-20 right-4 z-40 flex w-[min(28rem,calc(100vw-2rem))] items-start gap-3 rounded-[14px] border bg-surface/95 p-3 text-sm shadow-xl backdrop-blur-md lg:bottom-4',
        worst === 'overloaded' ? 'border-l1/50' : 'border-l3/50',
      )}
    >
      <AlertTriangle aria-hidden className={cn('mt-0.5 size-4 shrink-0', worst === 'overloaded' ? 'text-l1' : 'text-l3')} />
      <div className="min-w-0 flex-1 space-y-1">
        {alerts.slice(0, SHOWN).map((d) => (
          <div key={d.department} data-status={d.status}>
            <p>
              <strong className="font-medium">
                {t(d.status === 'overloaded' ? 'f.overload.overloaded' : 'f.overload.busy', { department: dept(d.department), n: d.in_window, capacity: d.capacity })}
              </strong>{' '}
              <SimulatedTag tooltip={t('f.overload.simulated.hint')} className="align-middle" />
            </p>
            {suggestion(d) && <p className="text-muted">{suggestion(d)}</p>}
          </div>
        ))}
        <p className="text-xs text-muted">
          {t('f.overload.manual')}
          {alerts.length > SHOWN && (
            <> · <Link to="/ops" className="underline underline-offset-2">{t('f.overload.more', { n: alerts.length - SHOWN })}</Link></>
          )}
        </p>
      </div>
      <button type="button" onClick={() => setHidden(sig)} aria-label={t('f.overload.dismiss')} title={t('f.overload.dismiss')} className="rounded p-1 text-muted hover:text-text">
        <X aria-hidden className="size-4" />
      </button>
    </section>
  )
}
