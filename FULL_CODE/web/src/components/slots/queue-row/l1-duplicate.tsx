/**
 * F22: "Possible duplicate of OPD-…" on both queue rows of an open suspicion, with the two decisions.
 * "Same patient" keeps the more urgent visit and marks the other seen; "Different" closes it. Both are
 * audited. Labelled as a heuristic: the pack has no patient identity. Owner: L1.
 */
import { Copy } from 'lucide-react'
import { toast } from 'sonner'
import { ApiError } from '@/api/client'
import { duplicateFor, useDecideDuplicate, useOpenDuplicates, type DuplicateDecision } from '@/api/features/l1-duplicates'
import type { QueueRowSlotProps } from '@/components/slots/QueueRowSlots'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export const order = 15

export default function QueueRowDuplicate({ item }: QueueRowSlotProps) {
  const t = useT()
  const role = useUi((s) => s.role)
  const { data } = useOpenDuplicates()
  const decide = useDecideDuplicate()
  const found = duplicateFor(item.visit_id, data)
  if (!found) return null
  const { dup, other } = found
  const hint = `${t('f.duplicates.heuristic')} ${dup.reasons.join(' · ')}`
  const run = (decision: DuplicateDecision) =>
    decide.mutate(
      { id: dup.id, decision, role },
      {
        onSuccess: (d) => toast.success(decision === 'same_patient' ? t('f.duplicates.merged', { kept: d.kept ?? '' }) : t('f.duplicates.kept')),
        onError: (e) => toast.error(e instanceof ApiError ? String(e.detail) : t('f.duplicates.failed')),
      },
    )
  return (
    <span data-duplicate={dup.id} className="inline-flex flex-wrap items-center gap-1.5 rounded-full border border-l3/60 bg-l3/10 py-0.5 pl-2 pr-1 text-l3">
      <Copy aria-hidden className="size-3.5" />
      <span title={hint}>
        {t('f.duplicates.badge', { id: other })}
        <span className="sr-only">. {hint}</span>
      </span>
      <button type="button" onClick={() => run('same_patient')} disabled={decide.isPending} className="rounded-full border border-l3/60 px-2 py-0.5 text-text hover:bg-l3/20">
        {t('f.duplicates.same')}
      </button>
      <button type="button" onClick={() => run('different')} disabled={decide.isPending} className="rounded-full border hairline px-2 py-0.5 text-muted hover:text-text">
        {t('f.duplicates.different')}
      </button>
    </span>
  )
}
