/**
 * F28 visit history on the result card after a re-check: "Worse since 10:12: SpO2 96 → 91", a sparkline
 * per vital over the visit's triages, and a one-click escalate (the existing queue action, audited).
 * Owner: L1.
 */
import { ArrowUp, TrendingDown } from 'lucide-react'
import { toast } from 'sonner'
import { useVisitHistory, type BandVital, type HistoryEntry } from '@/api/features/l1-risk'
import { useQueueAction } from '@/api/hooks'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { Button } from '@/components/ui/button'
import { useT } from '@/i18n'
import { useLabels } from '@/i18n/labels'
import { useUi } from '@/store/ui'

export const order = 12

const TREND: BandVital[] = ['spo2_pct', 'pulse_bpm', 'bp_systolic', 'temp_c']
const hhmm = (iso: string) => iso.slice(11, 16)

function Sparkline({ values }: { values: number[] }) {
  const lo = Math.min(...values), hi = Math.max(...values)
  const y = (v: number) => (hi === lo ? 8 : 14 - ((v - lo) / (hi - lo)) * 12)
  const pts = values.map((v, i) => `${(i / (values.length - 1)) * 60},${y(v)}`).join(' ')
  return (
    <svg aria-hidden viewBox="-2 0 64 16" className="h-4 w-16 overflow-visible">
      <polyline points={pts} fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
      <circle cx={60} cy={y(values.at(-1)!)} r="2" fill="currentColor" />
    </svg>
  )
}

export default function ResultDeterioration({ result }: ResultSlotProps) {
  const t = useT()
  const { vital } = useLabels()
  const role = useUi((s) => s.role)
  const { data } = useVisitHistory(result.visit_id, result.latency_ms)
  const escalate = useQueueAction()
  if (!data || data.entries.length < 2) return null
  const series = (n: BandVital) => data.entries.map((e: HistoryEntry) => e.vitals[n]).filter((v): v is number => v != null)
  const worse = data.findings.map((f) => f.message).join(', ')
  const run = () =>
    escalate.mutate(
      { visitId: result.visit_id, body: { action: 'escalate', reason: `deterioration since ${hhmm(data.since ?? '')}: ${worse}`, role } },
      { onSuccess: (item) => toast.success(t('f.risk.escalated', { level: String(item.level) })), onError: () => toast.error(t('f.risk.escalateFailed')) },
    )
  return (
    <section aria-label={t('f.risk.history')} className="space-y-2 text-sm">
      {data.findings.length > 0 && (
        <div role="alert" className="flex flex-wrap items-center gap-2 rounded-lg border border-l2/60 bg-l2/10 px-3 py-2 text-l2">
          <TrendingDown aria-hidden className="size-4" />
          <span className="flex-1 font-medium">{t('f.risk.worseSince', { time: hhmm(data.since ?? ''), what: worse })}</span>
          <Button size="sm" variant="danger" onClick={run} disabled={escalate.isPending || result.level === 1}>
            <ArrowUp aria-hidden className="size-3.5" /> {t('f.risk.escalate')}
          </Button>
        </div>
      )}
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
        {TREND.map((n) => {
          const v = series(n)
          if (v.length < 2) return null
          return (
            <li key={n} data-trend={n} className="inline-flex items-center gap-1.5">
              {vital(n)} <Sparkline values={v} /> <span className="tabular text-text">{v.map((x) => x.toString()).join(' → ')}</span>
            </li>
          )
        })}
        <li className="tabular">{t('f.risk.triages', { n: data.entries.length, first: hhmm(data.entries[0]!.at) })}</li>
      </ul>
    </section>
  )
}
