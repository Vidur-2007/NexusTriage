/** One scenario's simulated outcome: headline waits, the bottleneck, queue length over time, doctor utilisation. */
import { Area, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { TwinResult } from '@/api/features/l3-twin'
import { useT } from '@/i18n'
import { fmtMin } from './format'


function Stat({ label, value, unit, data }: { label: string; value: string; unit?: string; data?: string }) {
  return (
    <div className="rounded-xl border hairline bg-surface/60 p-3" data-stat={data}>
      <p className="text-xs text-muted">{label}</p>
      <p className="tabular mt-1 font-display text-xl font-semibold">{value}{unit && <span className="ml-1 text-xs font-normal text-muted">{unit}</span>}</p>
    </div>
  )
}

export function Results({ r }: { r: TwinResult }) {
  const t = useT()
  const s = r.result
  const axis = { tick: { fontSize: 11, fill: 'var(--color-muted)' }, stroke: 'var(--color-hairline)' }
  const nurse = r.scenario.nurses > 0
  return (
    <div className="space-y-4">
      <div className="grid gap-2 sm:grid-cols-3 xl:grid-cols-6">
        <Stat label={t('f.twin.k.emMedian')} value={fmtMin(s.emergency_wait_median_min)} unit={t('f.twin.min')} data="em-median" />
        <Stat label={t('f.twin.k.emP90')} value={fmtMin(s.emergency_wait_p90_min)} unit={t('f.twin.min')} data="em-p90" />
        <Stat label={t('f.twin.k.allP90')} value={fmtMin(s.all_wait_p90_min)} unit={t('f.twin.min')} data="all-p90" />
        <Stat label={t('f.twin.k.l5')} value={fmtMin(r.level5_median)} unit={r.level5_median == null ? undefined : t('f.twin.min')} />
        <Stat label={t('f.twin.k.doctorHours')} value={r.doctor_hours.toFixed(1)} unit={t('f.twin.h')} data="doctor-hours" />
        <Stat label={t('f.twin.k.lastEnd')} value={r.last_consult_end} />
      </div>
      <p className="text-sm" data-bottleneck={r.stages.bottleneck}>
        {nurse
          ? t(r.stages.bottleneck === 'nurse desk' ? 'f.twin.bottleneck.nurse' : 'f.twin.bottleneck.doctors', { nurse: fmtMin(r.stages.nurse_p90), doctor: fmtMin(r.stages.doctor_p90) })
          : t('f.twin.bottleneck.none', { doctor: fmtMin(r.stages.doctor_p90) })}
        {' '}
        {t('f.twin.patients', { n: s.n_patients })}
        {r.synthetic_patients > 0 && ` ${t('f.twin.synthetic', { n: r.synthetic_patients })}`}
      </p>
      {r.surge_wait_median != null && (
        <p className="rounded-lg border border-l2/40 bg-l2/10 px-3 py-2 text-sm" data-surge>
          {t('f.twin.surgeResult', { n: r.scenario.surge?.n ?? 0, at: r.scenario.surge?.at ?? '', median: fmtMin(r.surge_wait_median), p90: fmtMin(r.surge_wait_p90) })}
        </p>
      )}
      <figure>
        <figcaption className="mb-1 text-xs font-medium uppercase tracking-wider text-muted">{t('f.twin.queueTitle')}</figcaption>
        <div className="h-52">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={r.queue} margin={{ top: 4, right: 8, bottom: 0, left: -12 }}>
              <XAxis dataKey="t" {...axis} interval="preserveStartEnd" />
              <YAxis yAxisId="q" {...axis} allowDecimals={false} />
              <YAxis yAxisId="d" orientation="right" {...axis} allowDecimals={false} width={24} />
              <Tooltip contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', fontSize: 12 }} />
              <Area yAxisId="d" type="stepAfter" dataKey="doctors_on_duty" name={t('f.twin.onDuty')} fill="var(--color-track)" stroke="var(--color-track-strong)" isAnimationActive={false} />
              <Line yAxisId="q" dataKey="waiting_doctor" name={t('f.twin.waitingDoctor')} stroke="var(--color-accent)" dot={false} strokeWidth={2} isAnimationActive={false} />
              {nurse && <Line yAxisId="q" dataKey="waiting_nurse" name={t('f.twin.waitingNurse')} stroke="var(--color-violet)" dot={false} strokeWidth={2} isAnimationActive={false} />}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
        <p className="mt-1 text-xs text-muted">{t('f.twin.queueLegend')}</p>
      </figure>
      <div>
        <p className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">{t('f.twin.utilTitle')}</p>
        <ul className="space-y-1.5">
          {r.utilisation.map((u) => (
            <li key={u.doctor} className="grid grid-cols-[6rem_1fr_11rem] items-center gap-2 text-sm">
              <span>{t('f.twin.doctorN', { n: u.doctor })}</span>
              <span className="h-2 rounded-full bg-track"><span className="block h-full rounded-full bg-accent" style={{ width: `${Math.min(100, u.utilisation * 100)}%` }} /></span>
              <span className="tabular text-xs text-muted">{t('f.twin.util', { pct: Math.round(u.utilisation * 100), n: u.patients })}</span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
