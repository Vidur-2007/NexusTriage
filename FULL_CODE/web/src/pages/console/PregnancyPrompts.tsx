/**
 * F27 pregnancy prompts: with pregnant = Y, a checklist the nurse asks; each tick appends a phrase the
 * lexicon reads ("severe headache" + "blurred vision" together raise RF_ECLAMPSIA_SIGNS; bleeding and
 * reduced movements raise their own flags). "BP ≥ 140/90" rings the BP fields instead. Prompts only.
 * Owner: L1.
 */
import { Baby } from 'lucide-react'
import { PREGNANCY_PROMPTS } from '@/api/features/l1-risk'
import { useT, type MessageKey } from '@/i18n'
import { cn } from '@/lib/cn'

export function PregnancyPrompts({ complaint, onAppend, onCheckBp }: { complaint: string; onAppend: (phrase: string) => void; onCheckBp: () => void }) {
  const t = useT()
  const has = (p: string) => complaint.toLowerCase().includes(p)
  return (
    <div role="group" aria-label={t('f.risk.pregnancy.title')} className="mt-2 rounded-lg border border-violet/40 bg-violet/5 p-2.5">
      <p className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-muted">
        <Baby aria-hidden className="size-3.5" /> {t('f.risk.pregnancy.title')}
      </p>
      <div className="flex flex-wrap gap-1.5">
        {PREGNANCY_PROMPTS.map((p) => {
          const done = p.append != null && has(p.append)
          return (
            <button
              key={p.id}
              type="button"
              aria-pressed={done}
              disabled={done}
              onClick={() => (p.append ? onAppend(p.append) : onCheckBp())}
              className={cn('rounded-full border px-2.5 py-1 text-xs', done ? 'border-accent bg-accent/10 text-text' : 'hairline text-muted hover:border-accent hover:text-text')}
            >
              {done ? '✓ ' : '+ '}
              {t(`f.risk.pregnancy.${p.id}` as MessageKey)}
            </button>
          )
        })}
      </div>
    </div>
  )
}
