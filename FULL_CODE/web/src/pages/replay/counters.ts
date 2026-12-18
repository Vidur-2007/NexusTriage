/** Pure maths for the side-by-side replay (F23): who is waiting, who is with a doctor, live counters at time t. */
import type { ReplayRow } from '@/api/features/l3-replay'

/** Waiting-room lanes, most urgent first ("nurse now" sits between Level 1 and Level 2). */
export const LANES = ['1', 'ABSTAIN', '2', '3', '4', '5'] as const
export type Lane = (typeof LANES)[number]
export const EMERGENCY_LEVELS = new Set(['1', '2'])
/** Primer target for Level 1–2: seen within 15 minutes. */
export const EMERGENCY_TARGET_MIN = 15

export interface Counters {
  arrived: number
  /** Started a consult by t (with a doctor now or done). */
  seen: number
  emergenciesWaiting: number
  /** Longest wait so far of a Level 1–2 patient still waiting; null when none waits. */
  longestEmergencyWait: number | null
  /**
   * Share of Level 1–2 patients seen within 15 min, among those whose outcome is known at t: seen already,
   * or still waiting past 15 min. Null before any is known.
   */
  emergencyWithinTarget: number | null
  /** Median wait of Level 5 patients seen so far; null before the first. */
  level5Median: number | null
}

export function median(values: number[]): number | null {
  if (values.length === 0) return null
  const s = [...values].sort((a, b) => a - b)
  const m = s.length >> 1
  return s.length % 2 ? s[m]! : (s[m - 1]! + s[m]!) / 2
}

export function counters(rows: readonly ReplayRow[], t: number): Counters {
  let arrived = 0
  let seen = 0
  let emergenciesWaiting = 0
  let longest = 0
  let known = 0
  let within = 0
  const level5: number[] = []
  for (const r of rows) {
    if (r.arrival_min > t) continue
    arrived += 1
    const em = EMERGENCY_LEVELS.has(r.level)
    if (r.start_min <= t) {
      seen += 1
      const wait = r.start_min - r.arrival_min
      if (em) {
        known += 1
        if (wait <= EMERGENCY_TARGET_MIN) within += 1
      }
      if (r.level === '5') level5.push(wait)
    } else if (em) {
      emergenciesWaiting += 1
      const wait = t - r.arrival_min
      longest = Math.max(longest, wait)
      if (wait > EMERGENCY_TARGET_MIN) known += 1
    }
  }
  return {
    arrived,
    seen,
    emergenciesWaiting,
    longestEmergencyWait: emergenciesWaiting ? longest : null,
    emergencyWithinTarget: known ? within / known : null,
    level5Median: median(level5),
  }
}

/** Patients waiting at t, by lane (in arrival order). Unknown levels go to Level 3, as in the simulator. */
export function waitingByLane(rows: readonly ReplayRow[], t: number): Record<Lane, ReplayRow[]> {
  const out = Object.fromEntries(LANES.map((l) => [l, [] as ReplayRow[]])) as Record<Lane, ReplayRow[]>
  for (const r of rows) {
    if (r.arrival_min <= t && r.start_min > t) out[(LANES as readonly string[]).includes(r.level) ? (r.level as Lane) : '3'].push(r)
  }
  return out
}

/**
 * Which doctor (0..doctors-1) sees each patient. The timeline has no doctor id; doctors are identical, so
 * giving each consult, in start order, the free doctor who has been free longest reproduces a valid schedule.
 */
export function assignDoctors(rows: readonly ReplayRow[], doctors: number): Map<string, number> {
  const freeAt = Array.from({ length: Math.max(1, doctors) }, () => -Infinity)
  const out = new Map<string, number>()
  for (const r of [...rows].sort((a, b) => a.start_min - b.start_min || a.arrival_min - b.arrival_min)) {
    let pick = 0
    for (let d = 1; d < freeAt.length; d++) if (freeAt[d]! < freeAt[pick]!) pick = d
    out.set(r.visit_id, pick)
    freeAt[pick] = r.end_min
  }
  return out
}

/** Patients with a doctor at t, indexed by doctor. */
export function inConsult(rows: readonly ReplayRow[], slots: Map<string, number>, doctors: number, t: number): Array<ReplayRow | null> {
  const out: Array<ReplayRow | null> = Array.from({ length: doctors }, () => null)
  for (const r of rows) {
    if (r.start_min <= t && t < r.end_min) {
      const d = slots.get(r.visit_id)
      if (d !== undefined && d < doctors) out[d] = r
    }
  }
  return out
}

/** Last consult end: the scrubber runs 08:00 → close. */
export const dayEnd = (rows: readonly ReplayRow[]) => rows.reduce((m, r) => Math.max(m, r.end_min), 60)

/** Minutes from opd_start → "HH:MM" (opd_start is 08:00). */
export const clockOf = (min: number) => {
  const m = Math.max(0, Math.floor(min))
  return `${String(8 + Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
}
