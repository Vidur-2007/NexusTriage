/**
 * F46 on the result card: the allergy field (stored apart, never sent to the models; editable here) and two
 * highlights from the class dictionary: an allergy that matches a current medicine's class, and two
 * medicines of the same class. Always "Check with the doctor"; no interaction database. Owner: L1.
 */
import { Pill } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { useMeds, useSaveAllergies } from '@/api/features/l1-meds'
import type { ResultSlotProps } from '@/components/slots/ResultSlots'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export const order = 8

export default function ResultMeds({ result }: ResultSlotProps) {
  const t = useT()
  const role = useUi((s) => s.role)
  const { data } = useMeds(result.visit_id)
  const save = useSaveAllergies()
  const [editing, setEditing] = useState<string | null>(null)
  if (!data) return null
  const submit = () => {
    if (editing == null) return
    save.mutate({ visitId: result.visit_id, allergies: editing, role }, { onSuccess: () => setEditing(null), onError: () => toast.error(t('f.meds.saveFailed')) })
  }
  return (
    <section aria-label={t('f.meds.title')} data-meds className="space-y-2 rounded-xl border hairline p-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <Pill aria-hidden className="size-4 text-muted" />
        <span className="text-muted">{t('f.meds.allergies')}:</span>
        {editing == null ? (
          <>
            <span data-allergies>{data.allergies || t('f.meds.noneRecorded')}</span>
            <button type="button" className="text-xs text-accent hover:underline" onClick={() => setEditing(data.allergies)}>{t('f.meds.edit')}</button>
          </>
        ) : (
          <form className="flex flex-1 gap-2" onSubmit={(e) => { e.preventDefault(); submit() }}>
            <input aria-label={t('f.meds.allergies')} autoFocus maxLength={300} value={editing} onChange={(e) => setEditing(e.target.value)} className="h-8 flex-1 rounded-lg border hairline bg-surface px-2" />
            <button type="submit" disabled={save.isPending} className="rounded-lg bg-accent px-3 text-xs font-medium text-bg disabled:opacity-60">{t('f.meds.save')}</button>
          </form>
        )}
      </div>
      {data.highlights.map((h) => (
        <p key={h.kind + h.class_id} role="note" data-highlight={h.kind} className="rounded-lg border border-abstain/50 bg-abstain/10 px-3 py-2">
          {h.kind === 'allergy_class'
            ? t('f.meds.allergyMatch', { allergy: data.allergies, items: h.items.join(', '), cls: h.class_label })
            : t('f.meds.sameClass', { cls: h.class_label, items: h.items.join(', ') })}{' '}
          <strong>{t('f.meds.checkDoctor')}</strong>
        </p>
      ))}
    </section>
  )
}
