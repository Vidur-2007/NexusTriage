/** Shared helpers for the L2 mocks: read the core mock queue through its own handlers, assign tokens. */
import type { NowCalling } from '@/api/features/l2-tokens'
import type { QueueItem } from '@/api/types'

export async function mockQueue(requestUrl: string): Promise<QueueItem[]> {
  const res = await fetch(new URL('/api/queue', requestUrl))
  return (await res.json()) as QueueItem[]
}

const tokens = new Map<string, number>()
export function tokenOf(visitId: string): number {
  let n = tokens.get(visitId)
  if (n === undefined) {
    n = tokens.size + 1
    tokens.set(visitId, n)
  }
  return n
}

/** Mock consult time per patient (pack median 0.7, mean 0.83 min) shared by 2 doctors. */
export const MOCK_MIN_PER_PATIENT = 0.42

/** Calls made through the mock call-next (the display's "now calling" and the doctor view read them). */
export const calls = new Map<string, NowCalling & { visit_id: string }>()

export interface MockConsult {
  visit_id: string
  room: string
  token: number
  called_wall: string
  seen_wall: string | null
  minutes: number | null
}
/** Mock consult timings, call -> seen on the wall clock, newest last. */
export const consults: MockConsult[] = []

export function closeConsult(visitId: string): void {
  const c = consults.findLast((x) => x.visit_id === visitId && x.seen_wall === null)
  if (!c) return
  const now = new Date()
  c.seen_wall = now.toISOString()
  c.minutes = Math.round(((now.getTime() - Date.parse(c.called_wall)) / 60_000) * 100) / 100
}
