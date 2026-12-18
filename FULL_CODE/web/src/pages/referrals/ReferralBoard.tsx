/**
 * F32 referral board: today's referrals grouped by receiving department (13 from departments.csv), a
 * department filter, live via `referrals.updated`. Receiving departments are simulated in a demo.
 */
import { deptName } from '@/api/features/l2-departments'
import { useUi } from '@/store/ui'
import { useQueryClient } from '@tanstack/react-query'
import { Send } from 'lucide-react'
import { useSearchParams } from 'react-router'
import { referralKeys, useBoard, useReferrals } from '@/api/features/l2-referrals'
import { useFeed } from '@/api/feed'
import { SimulatedTag } from '@/components/SimulatedTag'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'
import { ReferralCard } from './ReferralCard'

export function ReferralBoard() {
  const t = useT()
  const lang = useUi((s) => s.lang)
  const qc = useQueryClient()
  const board = useBoard()
  const referrals = useReferrals()
  const [params, setParams] = useSearchParams()
  const filter = params.get('department') ?? ''
  useFeed(() => void qc.invalidateQueries({ queryKey: referralKeys.list }), ['referrals.*'])
  const all = referrals.data ?? []
  const depts = (board.data?.departments ?? []).filter((d) => !filter || d === filter)
  const count = (d: string) => all.filter((r) => r.to_department === d && (r.status === 'sent' || r.status === 'acknowledged')).length
  const shown = depts.filter((d) => filter || all.some((r) => r.to_department === d))

  return (
    <div className="mx-auto max-w-[1440px]">
      <header className="mb-2 flex flex-wrap items-center gap-3">
        <h1 className="mr-auto flex items-center gap-2 font-display text-3xl font-semibold tracking-tight"><Send aria-hidden className="size-7 text-accent" />{t('f.referrals.title')}</h1>
        {board.data?.simulated && <SimulatedTag tooltip={t('f.referrals.simulatedHint')} />}
      </header>
      <p className="mb-4 text-sm text-muted">{t('f.referrals.subtitle')}</p>
      <div role="radiogroup" aria-label={t('f.referrals.department')} className="mb-6 flex flex-wrap gap-1.5">
        <button role="radio" aria-checked={!filter} onClick={() => setParams({}, { replace: true })} className={cn('rounded-full border hairline px-3 py-1 text-xs', !filter ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
          {t('f.referrals.allDepartments')}
        </button>
        {(board.data?.departments ?? []).map((d) => (
          <button key={d} role="radio" aria-checked={filter === d} onClick={() => setParams({ department: d }, { replace: true })} className={cn('tabular rounded-full border hairline px-3 py-1 text-xs', filter === d ? 'bg-accent text-bg' : 'text-muted hover:text-text')}>
            {deptName(lang, d)}{count(d) > 0 && ` (${count(d)})`}
          </button>
        ))}
      </div>
      {referrals.isPending ? <div className="skeleton h-40" /> : shown.length === 0 ? (
        <p className="py-10 text-center text-muted">{t('f.referrals.empty')}</p>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {shown.map((d) => (
            <section key={d} aria-label={deptName(lang, d)} className="rounded-[14px] border hairline bg-surface/40 p-4">
              <h2 className="mb-3 font-display text-lg font-semibold">{deptName(lang, d)}</h2>
              <ul className="space-y-2">
                {all.filter((r) => r.to_department === d).map((r) => (
                  <ReferralCard key={r.id} referral={r} checklist={board.data?.checklist ?? []} ackWarnMin={board.data?.ack_warn_min ?? 15} />
                ))}
              </ul>
            </section>
          ))}
        </div>
      )}
    </div>
  )
}
