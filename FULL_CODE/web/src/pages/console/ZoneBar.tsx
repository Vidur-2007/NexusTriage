/**
 * F27 vital risk visual: green/amber/red bands for one vital at this patient's age (from the rules in
 * config/rules.yaml via /api/reference/vital-bands) with a tick at the reading. Read-only. Owner: L1.
 */
import { BAR_RANGE, zoneOf, type BandVital, type Bands } from '@/api/features/l1-risk'
import { cn } from '@/lib/cn'

const COLOR = { red: 'bg-l1/70', amber: 'bg-l3/70' } as const

export function ZoneBar({ vital, bands, value, className }: { vital: BandVital; bands: Bands; value: number | null; className?: string }) {
  const [lo, hi] = BAR_RANGE[vital]
  const pos = (x: number) => `${(Math.min(Math.max(x, lo), hi) - lo) / (hi - lo) * 100}%`
  const zone = value == null ? null : zoneOf(bands, value)
  const label = value == null ? undefined : zone ? `${zone.zone} zone: ${zone.rule_id} (${zone.primer_ref})` : 'normal for age'
  return (
    <div role={value == null ? undefined : 'img'} aria-label={label} title={label} data-zone={value == null ? undefined : (zone?.zone ?? 'green')} className={cn('relative h-1.5 w-full overflow-hidden rounded-full bg-l4/50', className)}>
      {bands.zones.filter((z) => z.zone === 'amber').concat(bands.zones.filter((z) => z.zone === 'red')).map((z) => (
        <span key={z.rule_id} className={cn('absolute inset-y-0', COLOR[z.zone])} style={{ left: pos(z.low), width: `calc(${pos(z.high)} - ${pos(z.low)})` }} />
      ))}
      {value != null && <span aria-hidden className="absolute inset-y-[-2px] w-0.5 -translate-x-1/2 rounded bg-text" style={{ left: pos(value) }} />}
    </div>
  )
}
