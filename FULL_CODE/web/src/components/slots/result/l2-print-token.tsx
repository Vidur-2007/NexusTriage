/** F50 (L2): "Print token" after triage: opens the 58 mm slip (/status/<token>?print=1) in a small window. */
import { Printer } from 'lucide-react'
import { useTokenFor } from '@/api/features/l2-tokens'
import type { TriageResult } from '@/api/types'
import { useT } from '@/i18n'

export const order = 46

export default function L2PrintToken({ result }: { result: TriageResult }) {
  const t = useT()
  const token = useTokenFor(result.visit_id)
  if (!token) return null
  const open = () => window.open(`/status/${token.token}?print=1`, 'nexus-token', 'width=320,height=600')
  return (
    <button type="button" onClick={open} className="inline-flex items-center gap-1.5 rounded-full border hairline px-3 py-1 text-xs hover:bg-track" data-testid="l2-print-token">
      <Printer aria-hidden className="size-3.5" /> {t('f.status.printToken', { token: token.token })}
    </button>
  )
}
