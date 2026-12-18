/** F18 sign-in form: name, role, PIN. The PIN is sent once over the API and never stored in the browser. */
import { LogIn } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'
import { ApiError } from '@/api/client'
import { useAuthMe, useLogin, type AuthRole } from '@/api/features/l2-auth'
import { useT } from '@/i18n'
import { cn } from '@/lib/cn'

const ROLES: AuthRole[] = ['nurse', 'doctor', 'admin']
const field = 'h-12 w-full rounded-xl border hairline bg-surface px-3 text-base focus:border-accent focus:outline-none'

export function LoginForm() {
  const t = useT()
  const me = useAuthMe()
  const login = useLogin()
  const navigate = useNavigate()
  const [params] = useSearchParams()
  const [name, setName] = useState('')
  const [role, setRole] = useState<AuthRole>('nurse')
  const [pin, setPin] = useState('')
  const next = params.get('next')
  const target = next && next.startsWith('/') && !next.startsWith('//') ? next : '/console'

  const submit = (e: React.FormEvent) => {
    e.preventDefault()
    login.mutate({ name: name.trim(), role, pin }, { onSuccess: () => navigate(target, { replace: true }), onSettled: () => setPin('') })
  }
  const err = login.error
  const message = !err
    ? ''
    : err instanceof ApiError
      ? err.status === 429 ? t('f.auth.locked') : err.status === 409 ? t('f.auth.off') : t('f.auth.wrong')
      : t('f.auth.noServer')

  return (
    <div className="grid min-h-dvh place-items-center bg-bg p-6 text-text">
      <form onSubmit={submit} className="w-full max-w-sm space-y-5 rounded-2xl border hairline bg-surface/60 p-6" aria-label={t('f.auth.title')}>
        <div>
          <p className="font-display text-xl font-semibold tracking-tight">Nexus<span className="text-accent">.</span> <span className="text-sm font-normal text-muted">Triage</span></p>
          <h1 className="mt-3 font-display text-3xl font-semibold">{t('f.auth.title')}</h1>
          <p className="mt-1 text-sm text-muted">{t('f.auth.subtitle')}</p>
        </div>
        {params.get('expired') && <p role="status" className="rounded-lg bg-l3/15 p-3 text-sm text-l3">{t('f.auth.expired')}</p>}
        {me.data && !me.data.enabled && (
          <p role="status" className="rounded-lg bg-accent/10 p-3 text-sm">
            {t('f.auth.off')} <Link to="/console" className="underline">{t('f.auth.backToApp')}</Link>
          </p>
        )}
        <div>
          <label htmlFor="login-name" className="mb-1 block text-xs font-medium text-muted">{t('f.auth.name')}</label>
          <input id="login-name" autoComplete="username" required maxLength={60} value={name} onChange={(e) => setName(e.target.value)} className={field} />
        </div>
        <div>
          <span className="mb-1 block text-xs font-medium text-muted">{t('f.auth.role')}</span>
          <div role="radiogroup" aria-label={t('f.auth.role')} className="grid grid-cols-3 gap-2">
            {ROLES.map((r) => (
              <button key={r} type="button" role="radio" aria-checked={role === r} onClick={() => setRole(r)} className={cn('h-11 rounded-xl border text-sm', role === r ? 'border-accent bg-accent text-bg' : 'hairline text-muted hover:text-text')}>
                {t(`f.auth.${r}`)}
              </button>
            ))}
          </div>
          {role === 'admin' && <p className="mt-1 text-xs text-muted">{t('f.auth.adminNote')}</p>}
        </div>
        <div>
          <label htmlFor="login-pin" className="mb-1 block text-xs font-medium text-muted">{t('f.auth.pin')}</label>
          <input id="login-pin" type="password" inputMode="numeric" autoComplete="current-password" required maxLength={32} value={pin} onChange={(e) => setPin(e.target.value)} className={cn(field, 'tabular tracking-[0.3em]')} />
        </div>
        {message && <p role="alert" className="text-sm text-l1">{message}</p>}
        <button type="submit" disabled={login.isPending || !name.trim() || !pin} className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-accent font-medium text-bg disabled:opacity-50">
          <LogIn aria-hidden className="size-4" /> {t('f.auth.submit')}
        </button>
        <p className="text-xs text-muted">{t('f.auth.restartNote')}</p>
      </form>
    </div>
  )
}
