/** F37: the pack as the real vitals cleaner sees it, with real raw → used examples. */
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useDataQuality } from '@/api/features/l3-dataquality'
import { useT, type MessageKey } from '@/i18n'
import { useLabels } from '@/i18n/labels'
import { Panel } from '../ops/Panel'

const pct = (v: number) => `${(v * 100).toFixed(1)}%`

export function DataQualityTab() {
  const t = useT()
  const { vital } = useLabels()
  const q = useDataQuality()
  const lang = (k: string) => (t(`f.ops.lang.${k}` as MessageKey) === `f.ops.lang.${k}` ? k : t(`f.ops.lang.${k}` as MessageKey))
  if (q.isPending) return <div className="skeleton h-64" aria-label={t('f.dataquality.loading')} />
  if (q.isError || !q.data) return <p className="text-sm text-l2">{t('f.dataquality.error')}</p>
  const d = q.data
  const axis = { tick: { fontSize: 10, fill: 'var(--color-muted)' }, stroke: 'var(--color-hairline)' }
  return (
    <div className="space-y-4">
      <p className="text-sm" data-dq-summary>{t('f.dataquality.summary', { n: d.visits.toLocaleString(), bp0: d.bp_zero, bp0Share: pct(d.bp_zero_share), junk: d.junk, junkShare: pct(d.junk_share) })}</p>
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel title={t('f.dataquality.fields')} source="pack">
          <table className="tabular w-full text-sm">
            <thead className="text-left text-xs text-muted">
              <tr><th className="py-1 font-medium">{t('f.dataquality.field')}</th><th className="px-2 py-1 font-medium">{t('f.dataquality.missing')}</th><th className="px-2 py-1 font-medium">{t('f.dataquality.implausible')}</th><th className="px-2 py-1 font-medium">{t('f.dataquality.recovered')}</th></tr>
            </thead>
            <tbody>
              {d.fields.map((f) => (
                <tr key={f.field} className="border-t hairline">
                  <td className="py-1">{vital(f.field as 'temp_c')}</td>
                  <td className="px-2 py-1">{pct(f.missing)}</td>
                  <td className="px-2 py-1">{pct(f.implausible)}</td>
                  <td className="px-2 py-1">{pct(f.recovered)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-muted">{t('f.dataquality.fieldsHint')}</p>
          <p className="mt-3 text-xs font-medium uppercase tracking-wider text-muted">{t('f.dataquality.languages')}</p>
          <p className="mt-1 text-sm">{Object.entries(d.languages).map(([k, v]) => `${lang(k)} ${pct(v)}`).join(' · ')}</p>
        </Panel>
        <Panel title={t('f.dataquality.byDay')} source="pack">
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={d.by_day.map((x) => ({ ...x, day: x.date.slice(5) }))} margin={{ top: 4, right: 4, bottom: 0, left: -18 }}>
                <XAxis dataKey="day" {...axis} interval={4} />
                <YAxis {...axis} allowDecimals={false} />
                <Tooltip cursor={{ fill: 'var(--color-track)' }} contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', fontSize: 12 }} />
                <Bar dataKey="recovered" stackId="a" name={t('f.dataquality.recovered')} fill="var(--color-accent)" isAnimationActive={false} />
                <Bar dataKey="implausible" stackId="a" name={t('f.dataquality.implausible')} fill="var(--color-l2)" isAnimationActive={false} />
                <Bar dataKey="bp_zero" stackId="a" name={t('f.dataquality.bpZero')} fill="var(--color-violet)" isAnimationActive={false} />
                <Bar dataKey="junk" stackId="a" name={t('f.dataquality.junk')} fill="var(--color-l4)" isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
          <p className="mt-2 text-xs text-muted">{t('f.dataquality.byDayHint')}</p>
        </Panel>
      </div>
      <Panel title={t('f.dataquality.fixes')} source="pack">
        <div className="grid gap-4 lg:grid-cols-2">
          {d.fixes.map((k) => (
            <section key={k.kind} aria-label={t(`f.dataquality.kind.${k.kind}` as MessageKey)} data-kind={k.kind}>
              <h3 className="mb-1 text-sm font-medium">{t(`f.dataquality.kind.${k.kind}` as MessageKey)} <span className="tabular text-xs text-muted">· {k.count.toLocaleString()}</span></h3>
              <table className="tabular w-full text-xs">
                <thead className="text-left text-muted">
                  <tr><th className="py-0.5 font-medium">{t('f.dataquality.visit')}</th><th className="px-2 py-0.5 font-medium">{t('f.dataquality.raw')}</th><th className="px-2 py-0.5 font-medium">{t('f.dataquality.used')}</th><th className="px-2 py-0.5 font-medium">{t('f.dataquality.note')}</th></tr>
                </thead>
                <tbody>
                  {k.examples.map((e, i) => (
                    <tr key={`${e.visit_id}-${e.field}-${i}`} className="border-t hairline">
                      <td className="py-0.5">{e.visit_id}{k.examples.length > 5 ? ` ${vital(e.field as 'temp_c')}` : ''}</td>
                      <td className="px-2 py-0.5">{e.raw}</td>
                      <td className="px-2 py-0.5">{e.used === 'not used' ? t('f.dataquality.notUsed') : e.used === 'no complaint words used' ? t('f.dataquality.noWords') : e.used}</td>
                      <td className="px-2 py-0.5 text-muted">{e.note}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          ))}
        </div>
        <p className="mt-3 text-xs text-muted">{t('f.dataquality.fixesHint')}</p>
      </Panel>
    </div>
  )
}
