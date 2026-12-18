/** F2: collapsible "Handover" block on the console result card, with Copy (clipboard). Owner: L1. */
import { Check, ChevronDown, ClipboardCopy, NotebookText } from 'lucide-react'
import { useState } from 'react'
import { useHandover } from '@/api/features/l1-handover'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

export const order = 30

export default function ResultHandover({ result }: ResultSlotProps) {
  const t = useT()
  const [open, setOpen] = useState(false)
  const [copied, setCopied] = useState<'ok' | 'failed' | null>(null)
  const { data } = useHandover(result.visit_id)
  if (!data) return null // not queued (or the server has no record of it): nothing to hand over
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(data.text)
      setCopied('ok')
    } catch {
      setCopied('failed')
    }
    setTimeout(() => setCopied(null), 2000)
  }
  return (
    <section className="rounded-lg border hairline text-sm" aria-label={t('f.handover.title')}>
      <div className="flex items-center gap-2 px-3 py-2">
        <button type="button" aria-expanded={open} onClick={() => setOpen((o) => !o)} className="flex flex-1 items-center gap-2 text-left font-medium">
          <NotebookText aria-hidden className="size-4" />
          {t('f.handover.title')}
          <ChevronDown aria-hidden className={cn('size-4 transition-transform', open && 'rotate-180')} />
        </button>
        <button type="button" onClick={() => void copy()} className="flex items-center gap-1 rounded-lg border hairline px-2 py-1 text-xs">
          {copied === 'ok' ? <Check aria-hidden className="size-3.5" /> : <ClipboardCopy aria-hidden className="size-3.5" />}
          {copied === 'ok' ? t('f.handover.copied') : copied === 'failed' ? t('f.handover.copyFailed') : t('f.handover.copy')}
        </button>
      </div>
      {open && (
        <ol className="space-y-1 border-t hairline px-3 py-2 font-mono text-[13px] leading-snug">
          {data.lines.map((line, i) => <li key={i}>{line}</li>)}
        </ol>
      )}
    </section>
  )
}
