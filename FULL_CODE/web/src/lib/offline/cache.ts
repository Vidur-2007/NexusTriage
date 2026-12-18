/**
 * F29: while the server answers, keep GET /api/rules, GET /api/config and the machine form of the vital
 * rules (GET /api/reference/offline-rules: /api/rules has the rules in words only) in IndexedDB, so the
 * console can still run the rule check with no server. Owner: L1 (01-LAPTOP-1-SPEC.md F29).
 */
import { get } from '@/api/client'
import { cacheGet, cachePut } from './store'
import type { OfflineRules } from './rules'

export const CACHED = { rules: '/rules', config: '/config', offlineRules: '/reference/offline-rules' } as const
export interface Cached<T> { saved_at: string; data: T }

/** Fetch and store every cached endpoint; returns how many were refreshed. Never throws. */
export async function refreshOfflineCache(): Promise<number> {
  const results = await Promise.allSettled(
    Object.values(CACHED).map(async (path) => {
      const data = await get<unknown>(path)
      await cachePut(path, { saved_at: new Date().toISOString(), data } satisfies Cached<unknown>)
    }),
  )
  return results.filter((r) => r.status === 'fulfilled').length
}

/** The cached machine rules, or null when the console has never reached the server. */
export async function cachedRules(): Promise<Cached<OfflineRules> | null> {
  try {
    return (await cacheGet<Cached<OfflineRules>>(CACHED.offlineRules)) ?? null
  } catch {
    return null
  }
}
