import { useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { BRIEF_DOCTORS, DOCTOR_COUNTS, useSimulationAt, useStaffing, type StaffingResponse } from '@/api/features/l3-staffing'
import { RaceBars } from '@/components/RaceBars'
import { LEVELS, type LevelKey } from '@/design/levels'
import { cn } from '@/lib/cn'
import { Timeline } from './Timeline'

const KEYS: LevelKey[] = ['1', '2', 'ABSTAIN', '3', '4', '5']

const axis = { fill: 'var(--color-muted)', fontSize: 10 }

/** Doctors 1–5 for the what-if; 2 is the brief. */
function DoctorPicker({ value, onChange }: { value: number; onChange: (n: number) => void }) {
  return (
    <div role="radiogroup" aria-label="Doctors" className="inline-grid grid-flow-col gap-1 rounded-lg border hairline bg-surface p-1">
      {DOCTOR_COUNTS.map((n) => (
        <button
          key={n}
          type="button"
          role="radio"
          aria-checked={value === n}
          onClick={() => onChange(n)}
          className={cn('tabular min-w-9 rounded-md px-2 py-1 text-sm transition-colors', value === n ? 'bg-accent font-medium text-bg' : 'text-muted hover:text-text')}
        >
          {n}
        </button>
      ))}
    </div>
  )
}

/** Emergency p90 and all-patient p90 by doctor count (Nexus), FCFS at 2 doctors as the dashed reference. */
function StaffingChart({ data, doctors }: { data: StaffingResponse; doctors: number }) {
  const rows = data.rows.map((r) => ({ doctors: r.doctors, emergency: r.emergency_p90, all: r.all_p90, utilisation: r.utilisation }))
  return (
    <figure>
      <div className="h-44" role="img" aria-label={`Wait p90 by doctors: ${data.rows.map((r) => `${r.doctors} doctors, emergency ${r.emergency_p90.toFixed(0)} min, all ${r.all_p90.toFixed(0)} min`).join('; ')}`}>
        <ResponsiveContainer>
          <LineChart data={rows} margin={{ top: 6, right: 12, left: -16, bottom: 0 }}>
            <CartesianGrid stroke="var(--color-hairline)" vertical={false} />
            <XAxis dataKey="doctors" type="number" domain={[1, 5]} ticks={[...DOCTOR_COUNTS]} tick={axis} tickLine={false} axisLine={false} />
            <YAxis tick={axis} tickLine={false} axisLine={false} unit=" m" />
            <Tooltip
              contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', borderRadius: 8, fontSize: 11 }}
              labelFormatter={(d) => `${String(d)} doctors${Number(d) === BRIEF_DOCTORS ? ' (brief)' : ' (simulated)'}`}
              formatter={(v, name) => [typeof v === 'number' ? `${v.toFixed(1)} min` : String(v), name]}
            />
            <Legend wrapperStyle={{ fontSize: 11 }} iconType="plainline" />
            <ReferenceLine x={doctors} stroke="var(--color-muted)" strokeDasharray="2 3" />
            <ReferenceLine y={data.reference.emergency_p90} stroke="var(--color-muted)" strokeDasharray="4 4" label={{ value: 'FCFS emergency p90 (2 doctors)', position: 'insideTopRight', fill: 'var(--color-muted)', fontSize: 10 }} />
            <Line type="monotone" dataKey="all" name="All patients p90" stroke="var(--color-l3)" strokeWidth={2} dot={{ r: 2.5 }} isAnimationActive={false} />
            <Line type="monotone" dataKey="emergency" name="Emergency p90" stroke="var(--color-accent)" strokeWidth={2} dot={{ r: 2.5 }} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <figcaption className="tabular mt-1 text-xs text-muted">
        Doctors busy: {data.rows.map((r) => `${r.doctors} → ${Math.round(r.utilisation * 100)}%`).join(' · ')}
      </figcaption>
    </figure>
  )
}

/** FCFS vs Nexus for one day (Part C's simulator), including the honest cost to Level 5, at 1–5 doctors (F7). */
export function SimPanel({ date }: { date: string }) {
  const [doctors, setDoctors] = useState(BRIEF_DOCTORS)
  const { data, isPending, isError, error } = useSimulationAt(date, doctors)
  const staffing = useStaffing(date)
  const whatIf = doctors !== BRIEF_DOCTORS
  if (isPending) return <div className="space-y-3"><div className="skeleton h-24" /><div className="skeleton h-40" /></div>
  if (isError || !data) return <p className="text-sm text-l2">Simulation unavailable{error instanceof Error ? `: ${error.message}` : ''}.</p>
  const { fcfs, nexus } = data
  const saved = fcfs.emergency_wait_median_min - nexus.emergency_wait_median_min
  return (
    <div className="space-y-6">
      <div className="space-y-3">
        <div className="flex flex-wrap items-center gap-3">
          <h3 className="text-xs font-medium uppercase tracking-wider text-muted">Doctors</h3>
          <DoctorPicker value={doctors} onChange={setDoctors} />
          {/* TODO(scaffold): use <SimulatedTag> once components/SimulatedTag.tsx is on main. */}
          <p className="text-xs text-muted" data-simulated={whatIf || undefined}>
            2 doctors is the brief; other counts are what-if <span className={cn('rounded-full px-1.5 py-0.5', whatIf ? 'bg-abstain/15 text-abstain' : 'border hairline')}>simulated</span>
          </p>
        </div>
        {staffing.data ? <StaffingChart data={staffing.data} doctors={doctors} /> : staffing.isError ? null : <div className="skeleton h-44" />}
      </div>
      <div>
        <h3 className="text-xs font-medium uppercase tracking-wider text-muted">Emergency wait, median</h3>
        <p className="mt-1 text-sm">{saved > 0 ? <>Nexus sees emergencies <strong className="tabular text-l4">{saved.toFixed(saved < 1 ? 1 : 0)} min sooner</strong> ({nexus.n_patients} patients, {doctors} doctor{doctors === 1 ? '' : 's'}{whatIf ? ', simulated' : ''}).</> : 'No difference on this day.'}</p>
        <div className="mt-3"><RaceBars rows={[{ label: 'First come, first served', value: fcfs.emergency_wait_median_min, color: 'var(--color-muted)' }, { label: 'Nexus', value: nexus.emergency_wait_median_min, color: 'var(--color-accent)' }]} /></div>
        <p className="tabular mt-2 text-xs text-muted">p90: FCFS {fcfs.emergency_wait_p90_min.toFixed(0)} min · Nexus {nexus.emergency_wait_p90_min.toFixed(0)} min · all patients p90: {fcfs.all_wait_p90_min.toFixed(0)} → {nexus.all_wait_p90_min.toFixed(0)} min</p>
      </div>
      <div>
        <h3 className="mb-2 text-xs font-medium uppercase tracking-wider text-muted">Median wait by level</h3>
        <table className="tabular w-full text-sm">
          <thead className="text-xs text-muted"><tr><th className="py-1 text-left font-medium">Level</th><th className="text-right font-medium">FCFS</th><th className="text-right font-medium">Nexus</th><th className="text-right font-medium">Change</th></tr></thead>
          <tbody>
            {KEYS.filter((k) => k in fcfs.wait_by_level_median_min || k in nexus.wait_by_level_median_min).map((k) => {
              const a = fcfs.wait_by_level_median_min[k] ?? 0
              const b = nexus.wait_by_level_median_min[k] ?? 0
              const d = b - a
              return (
                <tr key={k} className="border-t hairline">
                  <td className="py-1.5" style={{ color: LEVELS[k].color }}>{k === 'ABSTAIN' ? 'Nurse now' : `Level ${k}`}</td>
                  <td className="text-right">{a.toFixed(0)}</td>
                  <td className="text-right">{b.toFixed(0)}</td>
                  <td className={cn('text-right', d > 0 ? 'text-l2' : 'text-l4')}>{d > 0 ? '+' : ''}{d.toFixed(0)} min</td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <p className="mt-2 text-xs text-muted">The honest cost: Level 5 patients wait longer so emergencies don't. Orange = waits more than under FCFS.</p>
      </div>
      <Timeline fcfs={fcfs} nexus={nexus} />
    </div>
  )
}
