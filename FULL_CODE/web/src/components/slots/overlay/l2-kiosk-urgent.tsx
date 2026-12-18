/**
 * F16 (L2): red banner on staff screens while a kiosk draft with an urgent problem is open
 * ("Kiosk K-3: Chest pain. The patient was sent to the nurse desk."). Live via kiosk.urgent; it stays until
 * a nurse loads the draft or dismisses the banner on this screen.
 */
import { useQueryClient } from '@tanstack/react-query'
import { Siren, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { useKioskDrafts } from '@/api/features/l2-kiosk'
import { useFeed } from '@/api/feed'
import { useT } from '@/i18n'

export const order = 5

export default function L2KioskUrgent() {
  const t = useT()
  const qc = useQueryClient()
  const drafts = useKioskDrafts()
  const [dismissed, setDismissed] = useState<Set<number>>(() => new Set())
  useFeed(() => void qc.invalidateQueries({ queryKey: ['l2', 'kiosk', 'drafts'] }), ['kiosk.*'])

  const urgent = (drafts.data ?? []).filter((d) => d.urgent.length > 0 && !dismissed.has(d.id))
  if (urgent.length === 0) return null
  return (
    <div role="alert" className="fixed inset-x-0 top-0 z-50 space-y-1 p-2">
      {urgent.map((d) => (
        <div key={d.id} data-testid="l2-kiosk-urgent" className="mx-auto flex max-w-4xl items-center gap-3 rounded-xl bg-l1 px-4 py-2.5 text-sm font-medium text-white shadow-lg">
          <Siren aria-hidden className="size-5 shrink-0 animate-pulse" />
          <span className="flex-1">{t('f.kiosk.banner', { code: d.code, problems: d.problem_labels.join(', ') })}</span>
          <Link to="/console" className="rounded-md border border-white/70 px-2 py-0.5 text-xs hover:bg-white/15">{t('f.kiosk.bannerLoad')}</Link>
          <button type="button" aria-label={t('f.kiosk.bannerDismiss')} onClick={() => setDismissed(new Set(dismissed).add(d.id))} className="rounded-md p-1 hover:bg-white/15">
            <X aria-hidden className="size-4" />
          </button>
        </div>
      ))}
    </div>
  )
}
