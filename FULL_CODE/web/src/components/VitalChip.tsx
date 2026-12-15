import { AlertOctagon, CheckCircle2, CircleDashed, Wand2 } from 'lucide-react'
import type { VitalReading, VitalState } from '@/api/types'
import { cn } from '@/lib/cn'

const STATES: Record<VitalState, { label: string; icon: typeof CheckCircle2; cls: string }> = {
  ok: { label: 'ok', icon: CheckCircle2, cls: 'text-l4 bg-l4/12' },
  recovered: { label: 'recovered', icon: Wand2, cls: 'text-accent bg-accent/12' },
  implausible: { label: 'implausible', icon: AlertOctagon, cls: 'text-l1 bg-l1/12' },
  missing: { label: 'missing', icon: CircleDashed, cls: 'text-muted bg-white/5' },
}

/** Cleaning state of one vital, e.g. "recovered · 102.7 read as °F → 39.3 °C". */
export function VitalChip({ reading, className }: { reading: Pick<VitalReading, 'state' | 'note'>; className?: string }) {
  const s = STATES[reading.state]
  const Icon = s.icon
  return (
    <span data-state={reading.state} className={cn('inline-flex max-w-full items-center gap-1.5 rounded-full px-2 py-0.5 text-[11px] font-medium', s.cls, className)}>
      <Icon aria-hidden className="size-3 shrink-0" />
      <span>{s.label}</span>
      {reading.note && <span className="truncate font-normal opacity-90">· {reading.note}</span>}
    </span>
  )
}
