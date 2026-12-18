import type { Source } from '@/api/features/l3-ops'
import { cn } from '@/lib/cn'
import { CsvButton } from './CsvButton'
import type { CsvRow } from './csv'
import { useT } from '@/i18n'

const SOURCE_CLS: Record<Source, string> = {
  pack: 'border hairline text-muted',
  pipeline: 'bg-accent/12 text-accent',
  simulation: 'bg-abstain/15 text-abstain',
  queue: 'bg-l4/12 text-l4',
}

/** Says where a number comes from; the tooltip explains it. Simulation reads as simulated everywhere. */
export function SourceChip({ source }: { source: Source }) {
  const t = useT()
  return (
    <span data-source={source} title={t(`f.ops.src.hint.${source}`)} className={cn('shrink-0 whitespace-nowrap rounded-full px-2 py-0.5 text-[11px] font-medium', SOURCE_CLS[source])}>
      {t(`f.ops.src.${source}`)}
    </span>
  )
}

/** A dashboard panel; with `csv` it offers its table as a CSV download (F45). */
export function Panel({ title, source, children, className, tags, csv }: { title: string; source: Source; children: React.ReactNode; className?: string; tags?: React.ReactNode; csv?: { name: string; rows: CsvRow[] } }) {
  return (
    <section aria-label={title} className={cn('rounded-[14px] border hairline bg-surface/60 p-5', className)}>
      <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-xs font-medium uppercase tracking-wider text-muted">{title}</h2>
        <span className="flex items-center gap-1.5">{tags}{csv && <CsvButton name={csv.name} rows={csv.rows} />}<SourceChip source={source} /></span>
      </div>
      {children}
    </section>
  )
}
