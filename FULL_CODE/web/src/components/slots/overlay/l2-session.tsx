/**
 * F18 (L2): with sign-in on, sends a signed-out tab to /login, pings the server on user activity (at most
 * once a minute, so polling pages don't keep a session alive forever), and warns "Session ends in 2 min"
 * with a Stay signed in button. When the session has ended, it clears the token and goes to /login.
 */
import { Clock } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { minutesLeft, ping, useAuthMe, useStoredSession } from '@/api/features/l2-auth'
import { setSession } from '@/api/features/l2-auth-token'
import { useT } from '@/i18n'

export const order = 1
const PING_EVERY_MS = 60_000

export default function L2Session() {
  const t = useT()
  const me = useAuthMe()
  const session = useStoredSession()
  const navigate = useNavigate()
  const location = useLocation()
  const [now, setNow] = useState(() => Date.now())
  const lastPing = useRef(0)
  const enabled = !!me.data?.enabled

  // Leave for /login when sign-in is on and this tab is not signed in (or the server ended the session).
  const signedOut = enabled && (!session || me.data?.signed_in === false)
  const redirected = useRef(false)
  useEffect(() => {
    if (!signedOut) {
      redirected.current = false
      return
    }
    if (redirected.current) return // clearing the token re-runs this; redirect once
    redirected.current = true
    const expired = !!session
    const next = encodeURIComponent(location.pathname + location.search)
    navigate(`/login?next=${next}${expired ? '&expired=1' : ''}`, { replace: true })
    setSession(null)
  }, [signedOut, session, location.pathname, location.search, navigate])

  useEffect(() => {
    if (!enabled || !session) return
    const tick = window.setInterval(() => setNow(Date.now()), 15_000)
    const active = () => {
      const at = Date.now()
      if (at - lastPing.current < PING_EVERY_MS) return
      lastPing.current = at
      void ping().then(() => setNow(Date.now())).catch(() => void me.refetch())
    }
    const events = ['pointerdown', 'keydown'] as const
    for (const e of events) window.addEventListener(e, active, { passive: true })
    return () => {
      window.clearInterval(tick)
      for (const e of events) window.removeEventListener(e, active)
    }
  }, [enabled, session, me])

  const left = minutesLeft(session?.expires_at, now)
  useEffect(() => {
    if (enabled && left !== null && left <= 0) void me.refetch()
  }, [enabled, left, me])

  if (!enabled || !session || left === null || left > (me.data?.warn_before_min ?? 2) || left <= 0) return null
  return (
    <div role="alert" data-testid="l2-session-warning" className="fixed bottom-4 right-4 z-50 flex items-center gap-3 rounded-xl border border-l3/60 bg-surface px-4 py-3 text-sm shadow-lg">
      <Clock aria-hidden className="size-4 text-l3" />
      <span>{t('f.auth.warn', { min: Math.max(1, Math.ceil(left)) })}</span>
      <button type="button" onClick={() => { lastPing.current = Date.now(); void ping().then(() => setNow(Date.now())) }} className="rounded-lg bg-accent px-3 py-1.5 text-xs font-medium text-bg">
        {t('f.auth.stay')}
      </button>
    </div>
  )
}
