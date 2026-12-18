/** F44 "Download FHIR JSON": the visit as a FHIR R4 Bundle file. Export file only, no exchange with any server. Owner: L1. */
import { FileJson } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { downloadFhir } from '@/api/features/l1-meds'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export const order = 90

export default function ResultFhir({ result }: ResultSlotProps) {
  const t = useT()
  const role = useUi((s) => s.role)
  const [busy, setBusy] = useState(false)
  const download = () => {
    setBusy(true)
    downloadFhir(result.visit_id, role)
      .catch(() => toast.error(t('f.interop.failed')))
      .finally(() => setBusy(false))
  }
  return (
    <div className="no-print flex flex-wrap items-center gap-2 text-xs text-muted">
      <button type="button" disabled={busy} onClick={download} className="inline-flex items-center gap-1 rounded-lg border hairline px-2.5 py-1 font-medium text-text hover:bg-surface disabled:opacity-60">
        <FileJson aria-hidden className="size-3.5" /> {t('f.interop.download')}
      </button>
      <span>{t('f.interop.fileOnly')}</span>
    </div>
  )
}
