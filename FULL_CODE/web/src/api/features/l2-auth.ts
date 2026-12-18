/** F18 sign-in (L2): hooks for /api/auth. Sign-in is off unless the server says `enabled`. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useSyncExternalStore } from 'react'
import { useUi } from '@/store/ui'
import { get, post } from '../client'
import { getSession, setSession, subscribeSession, type StoredSession } from './l2-auth-token'

export type AuthRole = StoredSession['role']

export interface MeResponse {
  enabled: boolean
  signed_in: boolean
  name: string
  role: AuthRole | null
  expires_at: string | null
  idle_timeout_min: number
  warn_before_min: number
}

export interface LoginResponse {
  token: string
  name: string
  role: AuthRole
  expires_at: string
}

export const authKey = ['l2', 'auth', 'me'] as const

/** Polls slowly; the session overlay re-checks after activity. */
export const useAuthMe = () =>
  useQuery({ queryKey: authKey, queryFn: () => get<MeResponse>('/auth/me'), refetchInterval: 30_000, staleTime: 10_000, retry: false })

export const useStoredSession = () => useSyncExternalStore(subscribeSession, getSession, () => null)

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: { name: string; role: AuthRole; pin: string }) => post<LoginResponse>('/auth/login', body),
    onSuccess: (s) => {
      setSession(s)
      // The queue buttons send the UI role; keep it in step with who signed in (admin cannot act anyway).
      if (s.role !== 'admin') useUi.getState().setRole(s.role)
      qc.clear()
    },
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => post<{ signed_out: boolean }>('/auth/logout'),
    onSettled: () => {
      setSession(null)
      qc.clear()
    },
  })
}

/** Activity ping: refreshes the idle timer and the stored expiry. */
export async function ping(): Promise<MeResponse> {
  const me = await post<MeResponse>('/auth/ping')
  const s = getSession()
  if (s && me.signed_in && me.expires_at) setSession({ ...s, expires_at: me.expires_at })
  return me
}

/** Minutes left (may be negative), from an ISO time and a clock reading. */
export function minutesLeft(expiresAt: string | null | undefined, now: number): number | null {
  return expiresAt ? (Date.parse(expiresAt) - now) / 60_000 : null
}
