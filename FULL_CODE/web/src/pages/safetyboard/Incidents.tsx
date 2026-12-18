/** Incident and near-miss reporting (anonymous option), review status and a daily trend. */
import { useState } from 'react'
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useIncidents, useReportIncident, useReviewIncident, type IncidentList } from '@/api/features/l3-safetyboard'
import { useT, type MessageKey } from '@/i18n'
import { useUi } from '@/store/ui'
import { cn } from '@/lib/cn'

const input = 'h-9 rounded-lg border hairline bg-surface px-2 text-sm'
const SEV_CLS: Record<string, string> = { none: 'text-muted', low: 'text-l4', moderate: 'text-l3', severe: 'text-l1' }

export function IncidentForm({ lists }: { lists: Pick<IncidentList, 'types' | 'severities'> }) {
  const t = useT()
  const role = useUi((s) => s.role)
  const report = useReportIncident()
  const [type, setType] = useState(lists.types[0] ?? 'near_miss')
  const [severity, setSeverity] = useState(lists.severities[1] ?? 'low')
  const [description, setDescription] = useState('')
  const [visit, setVisit] = useState('')
  const [anonymous, setAnonymous] = useState(false)
  return (
    <form
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault()
        report.mutate(
          { type, severity, description: description.trim(), visit_id: visit.trim() || null, anonymous, role: role === 'doctor' ? 'doctor' : 'nurse' },
          { onSuccess: () => { setDescription(''); setVisit('') } },
        )
      }}
    >
      <div className="flex flex-wrap gap-2">
        <label className="text-xs text-muted">{t('f.safetyboard.type')}
          <select value={type} onChange={(e) => setType(e.target.value)} className={cn(input, 'ml-2')}>
            {lists.types.map((x) => <option key={x} value={x}>{t(`f.safetyboard.type.${x}` as MessageKey)}</option>)}
          </select>
        </label>
        <label className="text-xs text-muted">{t('f.safetyboard.severity')}
          <select value={severity} onChange={(e) => setSeverity(e.target.value)} className={cn(input, 'ml-2')}>
            {lists.severities.map((x) => <option key={x} value={x}>{t(`f.safetyboard.sev.${x}` as MessageKey)}</option>)}
          </select>
        </label>
        <input value={visit} onChange={(e) => setVisit(e.target.value)} maxLength={64} placeholder={t('f.safetyboard.visitPh')} aria-label={t('f.safetyboard.visit')} className={cn(input, 'w-44')} />
      </div>
      <textarea value={description} onChange={(e) => setDescription(e.target.value)} minLength={5} maxLength={2000} rows={3} required placeholder={t('f.safetyboard.descPh')} aria-label={t('f.safetyboard.desc')} className="w-full rounded-lg border hairline bg-surface p-2 text-sm" />
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-1.5 text-sm"><input type="checkbox" checked={anonymous} onChange={(e) => setAnonymous(e.target.checked)} /> {t('f.safetyboard.anonymous')}</label>
        <button type="submit" disabled={report.isPending || description.trim().length < 5} className="h-9 rounded-lg bg-accent px-4 text-sm font-medium text-bg disabled:opacity-50">{t('f.safetyboard.report')}</button>
        {report.isSuccess && <span role="status" className="text-xs text-muted">{t('f.safetyboard.reported')}</span>}
        {report.isError && <span role="alert" className="text-xs text-l2">{t('f.safetyboard.reportError')}</span>}
      </div>
      <p className="text-xs text-muted">{t('f.safetyboard.anonHint')}</p>
    </form>
  )
}

export function IncidentList() {
  const t = useT()
  const list = useIncidents()
  const review = useReviewIncident()
  const d = list.data
  if (!d) return list.isError ? <p className="text-sm text-l2">{t('f.safetyboard.error')}</p> : <div className="skeleton h-32" />
  const axis = { tick: { fontSize: 10, fill: 'var(--color-muted)' }, stroke: 'var(--color-hairline)' }
  return (
    <div className="space-y-4">
      <IncidentForm lists={d} />
      {d.items.length === 0 ? (
        <p className="text-sm text-muted">{t('f.safetyboard.noIncidents')}</p>
      ) : (
        <>
          <div className="h-32">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={d.trend.map((x) => ({ day: x.date.slice(5), ...x.by_severity }))} margin={{ top: 4, right: 4, bottom: 0, left: -24 }}>
                <XAxis dataKey="day" {...axis} />
                <YAxis {...axis} allowDecimals={false} />
                <Tooltip cursor={{ fill: 'var(--color-track)' }} contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', fontSize: 12 }} />
                {d.severities.map((s, i) => <Bar key={s} dataKey={s} stackId="a" name={t(`f.safetyboard.sev.${s}` as MessageKey)} fill={['var(--color-track-strong)', 'var(--color-l4)', 'var(--color-l3)', 'var(--color-l1)'][i] ?? 'var(--color-accent)'} isAnimationActive={false} />)}
              </BarChart>
            </ResponsiveContainer>
          </div>
          <ul className="divide-y hairline rounded-lg border hairline">
            {d.items.map((i) => (
              <li key={i.id} className="space-y-1 px-3 py-2 text-sm" data-incident={i.id}>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium">{t(`f.safetyboard.type.${i.type}` as MessageKey)}</span>
                  <span className={cn('text-xs', SEV_CLS[i.severity])}>{t(`f.safetyboard.sev.${i.severity}` as MessageKey)}</span>
                  {i.visit_id && <a href={`/emergencies?visit=${encodeURIComponent(i.visit_id)}`} className="tabular text-xs text-accent hover:underline">{i.visit_id}</a>}
                  <span className="text-xs text-muted">{i.created_at.slice(0, 16).replace('T', ' ')} · {i.reporter === 'anonymous' ? t('f.safetyboard.anonymousBy') : t(`role.${i.reporter}` as MessageKey)}</span>
                  <select aria-label={t('f.safetyboard.status')} value={i.status} onChange={(e) => review.mutate({ id: i.id, status: e.target.value, note: '' })} className="ml-auto h-7 rounded-md border hairline bg-surface px-1 text-xs">
                    {d.statuses.map((s) => <option key={s} value={s}>{t(`f.safetyboard.st.${s}` as MessageKey)}</option>)}
                  </select>
                </div>
                <p className="whitespace-pre-wrap text-muted">{i.description}</p>
              </li>
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
