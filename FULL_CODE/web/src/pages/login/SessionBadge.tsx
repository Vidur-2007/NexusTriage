/** F18: the signed-in name and role in the top bar (instead of the role switch when sign-in is on). */
import { LogOut, UserRound } from 'lucide-react'
import { useNavigate } from 'react-router'
import { useLogout, useStoredSession } from '@/api/features/l2-auth'
import { useT } from '@/i18n'

export function SessionBadge() {
  const t = useT()
  const session = useStoredSession()
  const logout = useLogout()
  const navigate = useNavigate()
  if (!session) return null
  const role = t(`f.auth.${session.role}`)
  return (
    <div className="flex items-center gap-1.5 rounded-full border hairline py-0.5 pl-3 pr-0.5 text-xs" title={t('f.auth.signedInAs', { name: session.name, role })}>
      <UserRound aria-hidden className="size-3.5 text-accent" />
      <span className="max-w-32 truncate font-medium">{session.name}</span>
      <span className="rounded-full bg-accent/15 px-2 py-1 text-accent">{role}</span>
      <button type="button" aria-label={t('f.auth.signOut')} title={t('f.auth.signOut')} onClick={() => logout.mutate(undefined, { onSettled: () => navigate('/login', { replace: true }) })} className="grid size-7 place-items-center rounded-full text-muted hover:text-text">
        <LogOut aria-hidden className="size-3.5" />
      </button>
    </div>
  )
}
