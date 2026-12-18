/** Big on-screen number pad for the age (touch screens; no keyboard needed). */
import { Delete } from 'lucide-react'

export function NumberPad({ value, onChange, max, clearLabel, padLabel, backLabel }: { value: string; onChange: (v: string) => void; max: number; clearLabel: string; padLabel: string; backLabel: string }) {
  const press = (d: string) => {
    const next = value === '0' ? d : value + d
    if (next.length <= String(max).length) onChange(next)
  }
  const key = 'h-20 rounded-2xl border hairline bg-surface text-4xl font-semibold tabular active:bg-accent active:text-bg'
  return (
    <div className="grid w-full max-w-md grid-cols-3 gap-3" role="group" aria-label={padLabel}>
      {['1', '2', '3', '4', '5', '6', '7', '8', '9'].map((d) => (
        <button key={d} type="button" className={key} onClick={() => press(d)}>{d}</button>
      ))}
      <button type="button" className={key + ' text-xl'} onClick={() => onChange('')}>{clearLabel}</button>
      <button type="button" className={key} onClick={() => press('0')}>0</button>
      <button type="button" className={key} aria-label={backLabel} onClick={() => onChange(value.slice(0, -1))}>
        <Delete aria-hidden className="mx-auto size-8" />
      </button>
    </div>
  )
}
