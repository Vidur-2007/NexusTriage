import { WifiOff } from 'lucide-react'
import { useHealth } from '@/api/hooks'
import { useT } from '@/i18n'
import { useOnline } from '@/lib/useOnline'

/**
 * Shown when the triage server cannot be reached. The shell (and any page already loaded) keeps working;
 * new triage needs the API, and nothing is ever answered from a cache.
 */
export function OfflineBanner() {
  const t = useT()
  const online = useOnline()
  const health = useHealth()
  // The adapter can be off while the API on localhost still answers: only the API's reachability counts,
  // and the adapter state only while that is not yet known.
  if (!health.isError && (online || health.isSuccess)) return null
  return (
    <div role="status" className="no-print flex items-center gap-2 border-b border-abstain/40 bg-abstain/10 px-4 py-2 text-sm">
      <WifiOff aria-hidden className="size-4 shrink-0 text-abstain" />
      <span>{t('offline.banner')}</span>
    </div>
  )
}
