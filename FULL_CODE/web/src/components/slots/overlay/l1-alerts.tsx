/**
 * F1 emergency alert overlay (on every in-app page). Open alerts stack top right with a countdown to
 * escalation (queue clock) and "Acknowledge" (sent as the current role). Escalated alerts become a
 * full-width red bar until acknowledged. A short Web Audio beep for a new critical alert, with mute.
 * Owner: L1 (docs/specs/features/01-LAPTOP-1-SPEC.md F1).
 */
import { useQueryClient } from '@tanstack/react-query'
import { BellOff, BellRing, Siren } from 'lucide-react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { useState } from 'react'
import { toast } from 'sonner'
import { ApiError, USE_MOCKS } from '@/api/client'
import { useFeed, type FeedEvent } from '@/api/feed'
import { alertKeys, beep, fmtCountdown, useAckAlert, useAlerts, type AlertView } from '@/api/features/l1-alerts'
import { FlagPill } from '@/components/FlagPill'
import { levelMeta } from '@/design/levels'
import { useT } from '@/i18n'
import { useUi } from '@/store/ui'

export const order = 10

const MUTE_KEY = 'nexus.alerts.muted'
const MAX_CARDS = 4

function AckButton({ alert, className }: { alert: AlertView; className?: string }) {
  const t = useT()
  const role = useUi((s) => s.role)
  const ack = useAckAlert()
  return (
    <button
      type="button"
      disabled={ack.isPending}
      onClick={() =>
        ack.mutate(
          { id: alert.id, role },
          { onError: (e) => toast.error(t('f.alerts.ackFailed', { detail: e instanceof ApiError ? String(e.detail) : e.message })) },
        )
      }
      className={className ?? 'rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-bg hover:opacity-90 disabled:opacity-60'}
    >
      {t('f.alerts.ack')}
    </button>
  )
}

function Card({ alert }: { alert: AlertView }) {
  const t = useT()
  const meta = levelMeta(alert.level)
  return (
    <div role="alert" className="rounded-xl border hairline bg-surface/95 p-3 shadow-lg backdrop-blur-md" style={{ borderLeft: `4px solid ${meta.color}` }}>
      <div className="flex items-center gap-2">
        <span className="tabular rounded px-1.5 py-0.5 text-xs font-semibold text-bg" style={{ background: meta.color }}>{meta.short}</span>
        <span className="tabular text-sm font-medium">{alert.visit_id}</span>
        <span className="ml-auto text-xs text-muted">{t(`f.alerts.severity.${alert.severity}`)}</span>
      </div>
      {alert.red_flags.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-1">{alert.red_flags.slice(0, 3).map((f) => <FlagPill key={f} code={f} />)}</div>
      )}
      <div className="mt-2 flex items-center gap-2">
        <span className="tabular text-sm" aria-live="off">
          {t('f.alerts.escalatesIn', { time: fmtCountdown(alert.remaining_s ?? 0) })}
        </span>
        <AckButton alert={alert} className="ml-auto rounded-lg bg-accent px-3 py-1.5 text-sm font-medium text-bg hover:opacity-90 disabled:opacity-60" />
      </div>
      <p className="mt-1 text-[10px] text-muted">{t('f.alerts.timing')}</p>
    </div>
  )
}

export default function AlertOverlay() {
  const t = useT()
  const qc = useQueryClient()
  const reduced = useReducedMotion() ?? false
  const [muted, setMuted] = useState(() => localStorage.getItem(MUTE_KEY) === '1')
  const alerts = useAlerts('open')

  useFeed(
    (event: FeedEvent) => {
      void qc.invalidateQueries({ queryKey: alertKeys.all })
      const alert = event.alert as AlertView | undefined
      if (event.type === 'alerts.raised' && alert?.severity === 'critical' && localStorage.getItem(MUTE_KEY) !== '1') beep()
    },
    // The mock API raises alerts from its queue, so it also listens to queue upserts.
    USE_MOCKS ? ['alerts.*', 'upsert'] : ['alerts.*'],
  )

  const list = alerts.data?.alerts ?? []
  const escalated = list.filter((a) => a.status === 'escalated')
  const open = list.filter((a) => a.status === 'open')
  if (list.length === 0) return null

  const toggleMute = () => {
    localStorage.setItem(MUTE_KEY, muted ? '0' : '1')
    setMuted(!muted)
  }
  const anim = reduced ? {} : { initial: { opacity: 0, x: 24 }, animate: { opacity: 1, x: 0 }, exit: { opacity: 0, x: 24 } }

  return (
    <>
      {escalated.length > 0 && (
        <div role="alert" className="fixed inset-x-0 top-0 z-50 space-y-px">
          {escalated.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center gap-3 bg-l1 px-4 py-2 text-sm text-white shadow-lg">
              <Siren aria-hidden className={reduced ? 'size-4' : 'size-4 animate-pulse'} />
              <strong className="tabular">{a.visit_id}</strong>
              <span>{levelMeta(a.level).short}</span>
              <span>{t('f.alerts.escalatedTo', { to: a.escalate_to })} · {t('f.alerts.notAcked')}</span>
              <AckButton alert={a} className="ml-auto rounded-lg bg-white px-3 py-1 text-sm font-semibold text-l1 hover:opacity-90 disabled:opacity-60" />
            </div>
          ))}
        </div>
      )}
      <aside aria-label={t('f.alerts.title')} className="fixed right-4 top-16 z-40 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2">
        <div className="flex justify-end">
          <button type="button" onClick={toggleMute} aria-pressed={muted} aria-label={t(muted ? 'f.alerts.unmute' : 'f.alerts.mute')} title={t(muted ? 'f.alerts.unmute' : 'f.alerts.mute')} className="grid size-8 place-items-center rounded-full border hairline bg-surface/90 text-muted hover:text-text">
            {muted ? <BellOff aria-hidden className="size-4" /> : <BellRing aria-hidden className="size-4" />}
          </button>
        </div>
        <AnimatePresence initial={false}>
          {open.slice(0, MAX_CARDS).map((a) => (
            <motion.div key={a.id} layout={!reduced} {...anim}>
              <Card alert={a} />
            </motion.div>
          ))}
        </AnimatePresence>
        {open.length > MAX_CARDS && <p className="tabular text-right text-xs text-muted">{t('f.alerts.more', { n: open.length - MAX_CARDS })}</p>}
      </aside>
    </>
  )
}
