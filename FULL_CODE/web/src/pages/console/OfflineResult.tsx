/**
 * F29: what the console shows when /api/triage cannot be reached. Only the hard vital thresholds cached
 * from the server ran (lib/offline/rules.ts): a floor, never a triage. The form waits in the outbox and is
 * triaged in full on reconnect. Owner: L1 (01-LAPTOP-1-SPEC.md F29).
 */
import { CloudOff, Inbox } from 'lucide-react'
import { LEVELS, type LevelKey } from '@/design/levels'
import { useT } from '@/i18n'
import { useOutboxCount } from '@/lib/offline/outbox'
import type { OfflineHit } from '@/lib/offline/rules'

export interface OfflineOutcome { level: number | null; hits: OfflineHit[]; cachedAt: string | null }

export function OfflineResult({ outcome }: { outcome: OfflineOutcome }) {
  const t = useT()
  const waiting = useOutboxCount()
  const { level, hits } = outcome
  const color = level != null ? LEVELS[String(level) as LevelKey].color : undefined
  return (
    <div role="alert" data-offline-result className="space-y-4 rounded-[14px] border-2 border-abstain/60 bg-abstain/5 p-5">
      <p className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wide text-abstain">
        <CloudOff aria-hidden className="size-4" /> {t('f.offline.title')}
      </p>
      {level == null ? (
        <p className="text-lg">{t('f.offline.noRules')}</p>
      ) : level < 5 ? (
        <p className="text-2xl font-semibold" style={{ color }}>{t('f.offline.atLeast', { n: level })}</p>
      ) : (
        <p className="text-lg">{t('f.offline.noneFired')}</p>
      )}
      {hits.length > 0 && (
        <ul className="space-y-1 text-sm">
          {hits.map((h) => (
            <li key={h.rule_id + h.reason} className="flex gap-2">
              <span className="tabular rounded bg-surface px-1.5 font-mono text-xs leading-5">{h.rule_id}</span>
              <span>{h.reason}</span>
            </li>
          ))}
        </ul>
      )}
      <p className="text-sm text-muted">{t('f.offline.fullLater')}</p>
      <p className="flex items-center gap-2 text-sm">
        <Inbox aria-hidden className="size-4" /> {t('f.offline.inOutbox', { n: waiting })}
      </p>
      {outcome.cachedAt && <p className="text-xs text-muted">{t('f.offline.cachedAt', { time: new Date(outcome.cachedAt).toLocaleString() })}</p>}
    </div>
  )
}
