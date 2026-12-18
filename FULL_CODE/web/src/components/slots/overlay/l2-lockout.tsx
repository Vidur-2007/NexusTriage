/** F43 (L2): admin banner while a role is locked after 5 wrong PINs (live via auth.lockout). */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ShieldAlert } from 'lucide-react'
import { get } from '@/api/client'
import { useStoredSession } from '@/api/features/l2-auth'
import { useFeed } from '@/api/feed'
import { useT } from '@/i18n'

export const order = 2

interface Lockout {
  role: 'nurse' | 'doctor' | 'admin'
  locked_until: string
}

export default function L2LockoutBanner() {
  const t = useT()
  const session = useStoredSession()
  const qc = useQueryClient()
  const admin = session?.role === 'admin'
  const locks = useQuery({ queryKey: ['l2', 'auth', 'lockouts'], queryFn: () => get<Lockout[]>('/auth/lockouts'), enabled: admin, refetchInterval: 15_000 })
  useFeed(() => void qc.invalidateQueries({ queryKey: ['l2', 'auth', 'lockouts'] }), ['auth.*'])
  if (!admin || !locks.data?.length) return null
  return (
    <div role="alert" className="fixed inset-x-0 top-14 z-50 space-y-1 p-2">
      {locks.data.map((l) => (
        <p key={l.role} data-testid="l2-lockout" className="mx-auto flex max-w-3xl items-center gap-2 rounded-xl bg-l2 px-4 py-2 text-sm font-medium text-bg shadow-lg">
          <ShieldAlert aria-hidden className="size-4 shrink-0" />
          {t('f.auth.lockoutBanner', { role: t(`f.auth.${l.role}`), time: l.locked_until.slice(11, 16) })}
        </p>
      ))}
    </div>
  )
}
