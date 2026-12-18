/**
 * F10: form-quality chip on the console result card (score and band). Click to expand what cost points;
 * contradictions are amber, and "Show on form" rings the fields in the intake form. It never changes the
 * level. Owner: L1.
 */
import { AlertTriangle, ChevronDown, ClipboardCheck, Info, ScanSearch } from 'lucide-react'
import { useState } from 'react'
import { ringFields, useQuality, type QualityItem } from '@/api/features/l1-quality'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

export const order = 20

const BAND = { good: 'border-l4/50 bg-l4/10 text-l4', check: 'border-l3/60 bg-l3/10 text-l3', poor: 'border-l1/60 bg-l1/10 text-l1' } as const

function Icon({ item }: { item: QualityItem }) {
  if (item.code.startsWith('C.')) return <AlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0 text-l3" />
  if (item.severity === 'alert') return <AlertTriangle aria-hidden className="mt-0.5 size-4 shrink-0 text-l1" />
  if (item.code === 'Q.OOD') return <ScanSearch aria-hidden className="mt-0.5 size-4 shrink-0 text-l3" />
  return <Info aria-hidden className="mt-0.5 size-4 shrink-0 text-muted" />
}

export default function ResultQuality({ result }: ResultSlotProps) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const { data } = useQuality(result.visit_id)
  if (!data) return null
  const fields = [...new Set(data.items.flatMap((i) => i.fields))]
  return (
    <section aria-label={t('f.quality.title')} className="text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <button
          type="button"
          aria-expanded={open}
          onClick={() => setOpen((o) => !o)}
          className={cn('inline-flex items-center gap-1.5 rounded-full border px-3 py-1 font-medium', BAND[data.band])}
        >
          <ClipboardCheck aria-hidden className="size-4" />
          <span className="tabular">{t('f.quality.chip', { score: Math.round(data.score) })}</span>
          <span>· {t(`f.quality.band.${data.band}`)}</span>
          {data.contradictions.length > 0 && <span className="text-l3">· {t('f.quality.contradictions', { n: data.contradictions.length })}</span>}
          {data.items.length > 0 && <ChevronDown aria-hidden className={cn('size-4 transition-transform', open && 'rotate-180')} />}
        </button>
        {data.ood.unusual && <span className="rounded-full border border-l3/60 px-2 py-0.5 text-xs text-l3">{t('f.quality.unusual')}</span>}
      </div>
      {open && data.items.length > 0 && (
        <div className="mt-2 rounded-lg border hairline px-3 py-2">
          <ul className="space-y-1.5">
            {data.items.map((item, i) => (
              <li key={`${item.code}-${i}`} data-code={item.code} className={cn('flex gap-2', item.code.startsWith('C.') && 'text-l3')}>
                <Icon item={item} />
                <span className="flex-1">{item.message}</span>
                {item.penalty > 0 && <span className="tabular text-xs text-muted">−{item.penalty}</span>}
              </li>
            ))}
          </ul>
          <div className="mt-2 flex flex-wrap items-center gap-3 border-t hairline pt-2 text-xs text-muted">
            {fields.length > 0 && (
              <button type="button" onClick={() => ringFields(fields)} className="rounded-lg border hairline px-2 py-1 text-text">
                {t('f.quality.showOnForm')}
              </button>
            )}
            <span>{t('f.quality.neverChanges')}</span>
          </div>
        </div>
      )}
    </section>
  )
}
