/** F15 "Staff vs AI" tab: what staff did with the suggestions (real clicks only) next to the holdout matrix. */
import { Link } from 'react-router'
import { useDisagreement } from '@/api/features/l3-monitor'
import { useMetrics } from '@/api/hooks'
import { LEVELS, type LevelKey } from '@/design/levels'
import { useT } from '@/i18n'
import { Confusion } from '@/pages/safety/Confusion'

const ORDER = ['1', '2', '3', '4', '5', 'ABSTAIN'] as const
const short = (l: string) => (l === 'ABSTAIN' ? 'Nurse' : `L${l}`)

function Matrix({ matrix }: { matrix: Record<string, Record<string, number>> }) {
  const t = useT()
  return (
    <table className="tabular w-full table-fixed border-separate border-spacing-1 text-sm">
      <caption className="sr-only">{t('f.monitor.staff.matrixCaption')}</caption>
      <thead>
        <tr>
          <th scope="col" className="w-24 text-left text-xs font-normal text-muted">{t('f.monitor.staff.axes')}</th>
          {ORDER.map((c) => <th key={c} scope="col" className="text-xs font-medium" style={{ color: LEVELS[c as LevelKey].color }}>{short(c)}</th>)}
        </tr>
      </thead>
      <tbody>
        {ORDER.map((r) => {
          const row = matrix[r] ?? {}
          const total = Object.values(row).reduce((a, b) => a + b, 0) || 1
          return (
            <tr key={r}>
              <th scope="row" className="text-left text-xs font-medium" style={{ color: LEVELS[r as LevelKey].color }}>{short(r)}</th>
              {ORDER.map((c) => {
                const n = row[c] ?? 0
                return (
                  <td key={c} className="h-9 rounded-md text-center" style={{ background: n ? `color-mix(in oklab, var(--color-${r === c ? 'l4' : 'l2'}) ${Math.round(15 + (60 * n) / total)}%, transparent)` : undefined }}>
                    {n || ''}
                  </td>
                )
              })}
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}

export function StaffTab() {
  const t = useT()
  const d = useDisagreement()
  const metrics = useMetrics()
  const data = d.data
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <section aria-label={t('f.monitor.staff.live')} className="space-y-4 rounded-[14px] border hairline bg-surface/60 p-4">
        <div className="flex items-baseline justify-between gap-3">
          <h2 className="font-display text-lg font-semibold">{t('f.monitor.staff.live')}</h2>
          <span className="text-xs text-muted">{t('f.monitor.staff.real')}</span>
        </div>
        {d.isError ? <p className="text-sm text-l2">{t('f.monitor.error')}</p> : !data ? <div className="skeleton h-48" /> : data.visits === 0 ? (
          <p className="text-sm text-muted">{t('f.monitor.staff.none')}</p>
        ) : (
          <>
            <p className="text-sm">
              <strong className="tabular font-display text-2xl">{Math.round((data.agreement_rate ?? 0) * 100)}%</strong>{' '}
              {t('f.monitor.staff.agreement', { agreed: data.agreed, visits: data.visits, accepted: data.accepted })}
            </p>
            <Matrix matrix={data.matrix} />
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <h3 className="mb-1 text-xs font-medium uppercase tracking-wider text-muted">{t('f.monitor.staff.byRole')}</h3>
                <ul className="space-y-1 text-sm">{data.by_role.map((r) => <li key={r.role} className="tabular flex justify-between"><span>{r.role}</span><span>{r.agreed}/{r.visits}</span></li>)}</ul>
              </div>
              <div>
                <h3 className="mb-1 text-xs font-medium uppercase tracking-wider text-muted">{t('f.monitor.staff.reasons')}</h3>
                {data.top_reasons.length ? <ul className="space-y-1 text-sm">{data.top_reasons.map((r) => <li key={r.text} className="flex justify-between gap-2"><span className="truncate">{r.text}</span><span className="tabular text-muted">{r.count}</span></li>)}</ul> : <p className="text-sm text-muted">—</p>}
              </div>
            </div>
            {data.disagreements.length > 0 && (
              <div>
                <h3 className="mb-1 text-xs font-medium uppercase tracking-wider text-muted">{t('f.monitor.staff.list')}</h3>
                <ul className="divide-y divide-[var(--color-track-strong)] text-sm">
                  {data.disagreements.slice(0, 20).map((x) => (
                    <li key={x.visit_id} className="flex flex-wrap items-center gap-x-3 py-1.5">
                      <Link to={`/emergencies?visit=${encodeURIComponent(x.visit_id)}`} className="tabular underline underline-offset-2">{x.visit_id}</Link>
                      <span className="tabular">{short(x.suggested)} → {short(x.final)}</span>
                      <span className={x.direction === 'up' ? 'text-l2' : 'text-l4'}>{t(`f.monitor.staff.${x.direction}`)}</span>
                      <span className="text-muted">{x.role}</span>
                      {x.reason && <span className="w-full truncate text-xs text-muted">“{x.reason}”</span>}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </section>
      <section aria-label={t('f.monitor.staff.holdout')} className="space-y-3 rounded-[14px] border hairline bg-surface/60 p-4">
        <h2 className="font-display text-lg font-semibold">{t('f.monitor.staff.holdout')}</h2>
        <p className="text-xs text-muted">{t('f.monitor.staff.holdoutHint')}</p>
        {metrics.data?.score ? <Confusion matrix={metrics.data.score.confusion_true_by_pred} /> : metrics.isPending ? <div className="skeleton h-48" /> : <p className="text-sm text-muted">{t('f.monitor.staff.noHoldout')}</p>}
      </section>
    </div>
  )
}
