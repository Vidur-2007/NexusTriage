/** F9 live department load on /ops: real queue counts against team-chosen (simulated) capacities. */
import { useOpsLive, useOverloadT, type LoadStatus } from '@/api/features/l3-overload'
import { SimulatedTag } from '@/components/SimulatedTag'
import { cn } from '@/lib/cn'
import { Panel } from './Panel'

const STATUS_CLS: Record<LoadStatus, string> = {
  ok: 'border hairline text-muted',
  busy: 'bg-l3/15 text-l3',
  overloaded: 'bg-l1/12 text-l1',
}
const BAR: Record<LoadStatus, string> = { ok: 'var(--color-l4)', busy: 'var(--color-l3)', overloaded: 'var(--color-l1)' }

export function LivePanel() {
  const { t, dept, suggestion } = useOverloadT()
  const live = useOpsLive()
  const d = live.data
  const tag = (
    <span className="flex items-center gap-1.5 text-[11px] text-muted">
      {t('f.overload.capacityTag')} <SimulatedTag tooltip={t('f.overload.simulated.hint')} />
    </span>
  )

  return (
    <Panel title={t('f.overload.panel')} source="queue" tags={tag} csv={{ name: 'live-departments', rows: (d?.departments ?? []).map((r) => ({ ...r })) }}>
      {live.isError ? (
        <p className="text-sm text-l2">{t('f.overload.error')}</p>
      ) : !d ? (
        <div className="skeleton h-40" />
      ) : (
        <>
          <p className="mb-3 text-xs text-muted">
            {t('f.overload.panel.hint', { window: d.window_min })} · <span className="tabular">{t('f.overload.asOf', { time: d.now.slice(11, 16) })}</span>
          </p>
          {d.departments.every((r) => r.in_window === 0 && r.waiting === 0) && <p className="mb-3 text-sm text-muted">{t('f.overload.empty')}</p>}
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="text-left text-xs text-muted">
                <tr>
                  <th className="py-1.5 pr-3 font-medium">{t('f.overload.col.department')}</th>
                  <th className="py-1.5 pr-3 font-medium">{t('f.overload.col.window', { window: d.window_min })}</th>
                  <th className="w-40 py-1.5 pr-3 font-medium">{t('f.overload.col.load')}</th>
                  <th className="py-1.5 pr-3 font-medium">{t('f.overload.col.status')}</th>
                  <th className="py-1.5 pr-3 text-right font-medium">{t('f.overload.col.waiting')}</th>
                  <th className="py-1.5 pr-3 text-right font-medium">{t('f.overload.col.overdue')}</th>
                  <th className="py-1.5 text-right font-medium">{t('f.overload.col.oldest')}</th>
                </tr>
              </thead>
              <tbody>
                {d.departments.map((r) => (
                  <tr key={r.department} data-status={r.status} className="border-t hairline align-top">
                    <td className="py-2 pr-3">
                      {dept(r.department)}
                      {r.status !== 'ok' && suggestion(r) && <p className="mt-0.5 text-xs text-muted">{suggestion(r)}</p>}
                    </td>
                    <td className="tabular py-2 pr-3">{r.in_window} / {r.capacity}</td>
                    <td className="py-2 pr-3">
                      <div className="h-2 rounded-full bg-text/8" role="meter" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(r.load * 100)} aria-label={dept(r.department)}>
                        <div className="h-2 rounded-full" style={{ width: `${Math.min(100, r.load * 100)}%`, background: BAR[r.status] }} />
                      </div>
                      <span className="tabular text-[11px] text-muted">{Math.round(r.load * 100)}%</span>
                    </td>
                    <td className="py-2 pr-3"><span className={cn('whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium', STATUS_CLS[r.status])}>{t(`f.overload.status.${r.status}`)}</span></td>
                    <td className="tabular py-2 pr-3 text-right">{r.waiting}</td>
                    <td className={cn('tabular py-2 pr-3 text-right', r.overdue > 0 && 'font-medium text-l2')}>{r.overdue}</td>
                    <td className="tabular py-2 text-right">{r.oldest_wait_min == null ? '—' : t('f.overload.minutes', { n: Math.round(r.oldest_wait_min) })}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </Panel>
  )
}
