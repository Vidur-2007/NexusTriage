/**
 * F26: the complaint as the pipeline read it. One chip per part (red if it raised a flag, struck through
 * if negated), the duration and severity words, the top 3 other departments with the model's
 * probabilities, and "possible, not confirmed" flags (weak hits never raised: ask the patient). Read-only.
 * Owner: L1.
 */
import { ListTree } from 'lucide-react'
import { Link } from 'react-router'
import { referenceHref, useStructure } from '@/api/features/l1-reference'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

export const order = 40

const pct = (p: number) => (p >= 0.995 ? '>99%' : p < 0.005 ? '<1%' : `${Math.round(p * 100)}%`)

export default function ResultStructure({ result }: ResultSlotProps) {
  const t = useT()
  const { data } = useStructure(result.visit_id)
  if (!data || data.symptoms.length === 0) return null
  const others = data.departments.filter((d) => d.department !== result.department)
  return (
    <section aria-label={t('f.reference.structure.title')} className="space-y-2 text-sm">
      <h3 className="flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-muted">
        <ListTree aria-hidden className="size-3.5" /> {t('f.reference.structure.title')}
      </h3>
      <ul className="flex flex-wrap gap-1.5">
        {data.symptoms.map((s) => (
          <li
            key={`${s.span[0]}-${s.span[1]}`}
            data-flag={s.flag ?? undefined}
            title={s.flag ?? (s.negated ? t('f.reference.structure.negated') : undefined)}
            className={cn('rounded-full border px-2.5 py-0.5', s.flag ? 'border-l1/50 bg-l1/10 text-l1' : 'hairline', s.negated && 'text-muted line-through')}
          >
            {s.phrase}
            {s.negated && <span className="sr-only"> ({t('f.reference.structure.negated')})</span>}
          </li>
        ))}
      </ul>
      {(data.duration || data.severity_words.length > 0) && (
        <p className="text-xs text-muted">
          {data.duration && <span>{t('f.reference.structure.duration', { d: data.duration })}</span>}
          {data.duration && data.severity_words.length > 0 && ' · '}
          {data.severity_words.length > 0 && <span>{t('f.reference.structure.severity', { words: data.severity_words.join(', ') })}</span>}
        </p>
      )}
      {others.length > 0 && (
        <p className="text-xs text-muted">
          {t('f.reference.structure.departments')}{' '}
          {others.map((d, i) => (
            <span key={d.department} className="tabular">{i > 0 && ' · '}{d.department} {pct(d.probability)}</span>
          ))}
        </p>
      )}
      {data.possible_flags.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 text-xs">
          <span className="text-muted">{t('f.reference.structure.possible')}</span>
          {data.possible_flags.map((f) => (
            <Link key={f.code} to={referenceHref(f.code)} title={t('f.reference.structure.ask', { phrase: f.phrase })} className="tabular rounded-full border border-dashed hairline px-2 py-0.5 text-muted opacity-80 hover:text-text">
              {f.code}
            </Link>
          ))}
          <span className="text-muted">· {t('f.reference.structure.askShort')}</span>
        </div>
      )}
    </section>
  )
}
