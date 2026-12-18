/** Shared helpers for the L2 mocks: read the core mock queue through its own handlers, assign tokens. */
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
