import type { ReplayRow } from '@/api/features/l3-replay'
import { assignDoctors, counters, dayEnd, inConsult, median, waitingByLane } from './counters'

const row = (visit_id: string, level: string, arrival_min: number, start_min: number, end_min: number): ReplayRow => ({ visit_id, level, arrival_min, start_min, end_min })

// Two doctors. A (L1) seen at once; B (L2) waits 20; C (L5) waits 30; D (L2) arrives at 40 and waits.
const DAY = [
  row('A', '1', 0, 0, 10),
  row('B', '2', 5, 25, 35),
  row('C', '5', 2, 32, 40),
  row('D', '2', 40, 70, 80),
  row('E', '4', 3, 10, 25),
]

describe('replay counters', () => {
  it('counts arrived, seen and emergencies waiting at a moment', () => {
    const c = counters(DAY, 12)
    expect(c).toMatchObject({ arrived: 4, seen: 2, emergenciesWaiting: 1, longestEmergencyWait: 7 })
    expect(c.emergencyWithinTarget).toBe(1) // A seen at 0 min; B waiting 7 min is not known yet
    expect(c.level5Median).toBeNull()
  })

  it('counts an emergency still waiting past 15 min as a miss before it is seen', () => {
    const c = counters(DAY, 21)
    expect(c.longestEmergencyWait).toBe(16)
    expect(c.emergencyWithinTarget).toBe(0.5) // A within, B over 15 and still waiting
  })

  it('reports the Level 5 median once a Level 5 patient is seen', () => {
    const c = counters(DAY, 60)
    expect(c).toMatchObject({ arrived: 5, seen: 4, emergenciesWaiting: 1, longestEmergencyWait: 20, level5Median: 30 })
    expect(c.emergencyWithinTarget).toBeCloseTo(1 / 3) // A within; B (20) and D (waiting 20) missed
  })

  it('puts waiting patients in lanes and doctors on consults', () => {
    const lanes = waitingByLane(DAY, 12)
    expect(lanes['2'].map((r) => r.visit_id)).toEqual(['B'])
    expect(lanes['5'].map((r) => r.visit_id)).toEqual(['C'])
    expect(lanes['1']).toEqual([])
    const slots = assignDoctors(DAY, 2)
    const now = inConsult(DAY, slots, 2, 12)
    expect(now.map((r) => r?.visit_id ?? null).sort()).toEqual(['E', null].sort())
    expect(new Set(inConsult(DAY, slots, 2, 33).map((r) => r?.visit_id))).toEqual(new Set(['B', 'C']))
  })

  it('never double-books a doctor', () => {
    const slots = assignDoctors(DAY, 2)
    for (let t = 0; t < 90; t += 0.5) {
      const busy = DAY.filter((r) => r.start_min <= t && t < r.end_min)
      expect(new Set(busy.map((r) => slots.get(r.visit_id))).size).toBe(busy.length)
    }
    expect(dayEnd(DAY)).toBe(80)
    expect(median([3, 1, 2, 10])).toBe(2.5)
  })
})
