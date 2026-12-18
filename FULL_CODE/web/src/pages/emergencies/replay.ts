import type { TimelineEvent } from '@/api/features/l1-emergency'

/** The journey replay runs at 10x queue time; one gap is capped so a long wait does not stall a demo. */
export const SPEED = 10
export const MAX_STEP_MS = 3000
export const MIN_STEP_MS = 250

/** Milliseconds to wait before showing step `i` during a replay. */
export function stepDelay(events: TimelineEvent[], i: number): number {
  if (i === 0) return 0
  const gapMin = events[i]!.minutes_from_arrival - events[i - 1]!.minutes_from_arrival
  return Math.min(Math.max((gapMin * 60_000) / SPEED, MIN_STEP_MS), MAX_STEP_MS)
}
