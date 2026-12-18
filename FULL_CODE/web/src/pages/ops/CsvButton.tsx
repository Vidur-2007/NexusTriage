import { Download } from 'lucide-react'
import { useT } from '@/i18n'
import { downloadCsv, type CsvRow } from './csv'

/** Downloads the panel's table as CSV (F45). */
export function CsvButton({ name, rows }: { name: string; rows: CsvRow[] }) {
  const t = useT()
  return (
    <button
      type="button"
      disabled={!rows.length}
      onClick={() => downloadCsv(name, rows)}
      title={t('f.opsextra.csv.hint')}
      aria-label={t('f.opsextra.csv.label', { name })}
      className="inline-flex h-6 items-center gap-1 rounded-full border hairline px-2 text-[11px] text-muted hover:border-accent hover:text-text disabled:opacity-40"
    >
      <Download aria-hidden className="size-3" /> CSV
    </button>
  )
}
