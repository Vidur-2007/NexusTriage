import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Curve } from '@/api/lab'

/** Small multiples of one curve each (EBM shape functions, partial dependence). */
export function Curves({ curves, yLabel, percent }: { curves: Curve[]; yLabel: string; percent?: boolean }) {
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {curves.map((c) => {
        const data = c.x.map((x, i) => ({ x, y: c.y[i] ?? 0 }))
        return (
          <figure key={c.feature} className="rounded-xl border hairline p-3">
            <figcaption className="mb-1 text-sm">{c.feature}</figcaption>
            <div className="h-32" role="img" aria-label={`${yLabel} by ${c.feature}`}>
              <ResponsiveContainer>
                <LineChart data={data} margin={{ top: 4, right: 8, left: -20, bottom: 0 }}>
                  <CartesianGrid stroke="var(--color-hairline)" vertical={false} />
                  <XAxis dataKey="x" type="number" domain={['dataMin', 'dataMax']} tick={{ fill: 'var(--color-muted)', fontSize: 10 }} tickLine={false} axisLine={false} />
                  <YAxis tick={{ fill: 'var(--color-muted)', fontSize: 10 }} tickLine={false} axisLine={false} tickFormatter={(v: number) => (percent ? `${Math.round(v * 100)}%` : v.toFixed(1))} />
                  <Tooltip contentStyle={{ background: 'var(--color-surface)', border: '1px solid var(--color-hairline)', borderRadius: 8, fontSize: 11 }} formatter={(v) => (typeof v === 'number' ? (percent ? `${(v * 100).toFixed(1)}%` : v.toFixed(2)) : String(v))} />
                  <Line type="monotone" dataKey="y" name={yLabel} stroke="var(--color-accent)" strokeWidth={2} dot={false} isAnimationActive={false} />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </figure>
        )
      })}
    </div>
  )
}
