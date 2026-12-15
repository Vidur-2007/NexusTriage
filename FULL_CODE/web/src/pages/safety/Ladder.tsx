import { Bar, BarChart, CartesianGrid, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { LadderRow } from '@/api/types'

const n = (v: unknown) => (typeof v === 'number' ? v : Number(v))

/** One bar per distinct configuration (repeat runs with an identical score collapse to the latest). */
function ladderSteps(rows: LadderRow[]) {
  const seen = new Map<string, LadderRow>()
  for (const r of rows) {
    if (r.split && r.split !== 'holdout') continue
    seen.set(`${n(r.primary).toFixed(6)}|${n(r.recall).toFixed(6)}|${String(r.manifest_version ?? '')}`, r)
  }
  return [...seen.values()].map((r, i) => {
    const baseline = String(r.run_id).endsWith('baseline') || r.manifest_version === 'baseline'
    return {
      key: r.run_id,
      label: baseline ? 'Official baseline' : `Run ${i + 1}`,
      note: String(r.notes ?? ''),
      primary: n(r.primary),
      recall: n(r.recall),
      baseline,
    }
  })
}

export function Ladder({ rows }: { rows: LadderRow[] }) {
  const data = ladderSteps(rows)
  const base = data.find((d) => d.baseline)?.primary
  if (!data.length) return <p className="text-sm text-muted">No runs yet.</p>
  return (
    <div className="h-72" role="img" aria-label={`Score ladder: ${data.map((d) => `${d.label} ${d.primary.toFixed(3)}`).join(', ')}`}>
      <ResponsiveContainer>
        <BarChart data={data} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
          <CartesianGrid vertical={false} stroke="var(--color-hairline)" />
          <XAxis dataKey="label" tick={{ fill: 'var(--color-muted)', fontSize: 11 }} tickLine={false} axisLine={false} />
          <YAxis domain={[0.3, 'auto']} tick={{ fill: 'var(--color-muted)', fontSize: 11 }} tickLine={false} axisLine={false} tickFormatter={(v: number) => v.toFixed(2)} />
          <Tooltip
            cursor={{ fill: 'rgb(255 255 255 / 0.04)' }}
            contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', borderRadius: 10, fontSize: 12 }}
            formatter={(v) => (typeof v === 'number' ? v.toFixed(4) : String(v))}
            labelFormatter={(_, p) => String(p?.[0]?.payload?.note ?? '')}
          />
          {base != null && <ReferenceLine y={base} stroke="var(--color-muted)" strokeDasharray="4 4" label={{ value: 'baseline', fill: 'var(--color-muted)', fontSize: 11, position: 'insideTopRight' }} />}
          <Bar dataKey="primary" name="Primary score" radius={[6, 6, 0, 0]} isAnimationActive={false}>
            {data.map((d) => <Cell key={d.key} fill={d.baseline ? 'var(--color-muted)' : 'var(--color-accent)'} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
