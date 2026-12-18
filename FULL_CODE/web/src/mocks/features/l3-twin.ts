/** MSW handlers for F35. A made-up formula in the server's shape; not the simulator, not pack data. */
import { delay, http, HttpResponse } from 'msw'
import type { Candidate, OptimiseResponse, SavedScenario, Scenario, TwinConfig, TwinResult } from '@/api/features/l3-twin'

const r1 = (v: number) => Math.round(v * 10) / 10

export function mockTwin(s: Scenario): TwinResult {
  const load = (s.arrival_multiplier * s.consult_multiplier * 2) / Math.max(1, s.doctors + s.roster.length * 0.5)
  const allP90 = r1(76 * load ** 2 + (s.break_window ? 15 : 0) + Math.max(0, s.open_shift_min))
  const nurseP90 = s.nurses === 1 ? 117 : s.nurses === 2 ? 1.2 : 0
  const em = s.policy === 'fcfs' ? allP90 / 2 : r1(0.2 + (s.surge ? 3 : 0))
  const docs = s.doctors
  return {
    scenario: s,
    result: { policy: s.policy, n_patients: Math.round(907 * s.arrival_multiplier) + (s.surge?.n ?? 0), emergency_wait_median_min: em, emergency_wait_p90_min: r1(em * 2 + 0.6), all_wait_p90_min: allP90, wait_by_level_median_min: { '1': em, '2': em, '4': r1(allP90 / 3) }, timeline_sample: [] },
    level5_median: null,
    doctor_hours: r1(docs * 6.5),
    utilisation: Array.from({ length: docs }, (_, i) => ({ doctor: i + 1, patients: Math.round(907 / docs), busy_min: 370, on_duty_min: 390, utilisation: r1(0.95 - i * 0.01) })),
    stages: { nurse_median: nurseP90 / 2, nurse_p90: nurseP90, doctor_median: r1(allP90 / 2), doctor_p90: allP90, bottleneck: nurseP90 > allP90 ? 'nurse desk' : 'doctors' },
    queue: Array.from({ length: 27 }, (_, i) => ({ t: `${String(8 + Math.floor(i / 4)).padStart(2, '0')}:${String((i % 4) * 15).padStart(2, '0')}`, waiting_doctor: Math.round(150 * load * Math.sin((Math.PI * i) / 26)), waiting_nurse: s.nurses === 1 ? Math.round(80 * Math.sin((Math.PI * i) / 26)) : 0, doctors_on_duty: docs })),
    synthetic_patients: Math.max(0, Math.round(907 * (s.arrival_multiplier - 1))) + (s.surge?.n ?? 0),
    surge_wait_median: s.surge ? (s.policy === 'fcfs' ? 36.2 : 3.1) : null,
    surge_wait_p90: s.surge ? (s.policy === 'fcfs' ? 42.8 : 4.4) : null,
    last_consult_end: '14:30',
    simulated: true,
  }
}

export const mockTwinConfig = (): TwinConfig => ({ default_date: '2026-08-25', opd_start: '08:00', opd_close: '14:00', nurse_minutes: 0.5, emergency_p90_max: 15, all_p90_max: 60, brief_doctors: 2 })

const cand = (doctors: number, extra: number, all: number, hours: number, limit: number): Candidate => {
  const roster = extra ? [{ start: '09:00', end: '12:00', doctors: doctors + extra }] : []
  return { label: extra ? `${doctors} all day, ${doctors + extra} 09:00-12:00` : `${doctors} all day`, doctors, roster, doctor_hours: hours, emergency_p90: 1, all_p90: all, meets: all <= limit }
}

export function mockOptimise(limit: number): OptimiseResponse {
  const candidates = [cand(1, 0, 411, 12.8, limit), cand(1, 2, 59, 13, limit), cand(2, 0, 76.5, 13, limit), cand(2, 1, 13.2, 14, limit), cand(3, 0, 8, 18.5, limit)]
  const ok = candidates.filter((c) => c.meets).sort((a, b) => a.doctor_hours - b.doctor_hours)
  return { emergency_p90_max: 15, all_p90_max: limit, best: ok[0] ?? null, brief: candidates[2]!, candidates, simulated: true }
}

let saved: SavedScenario[] = []
let nextId = 1

export const handlers = [
  http.get('*/api/twin/config', () => HttpResponse.json(mockTwinConfig())),
  http.post('*/api/twin/run', async ({ request }) => {
    await delay(150)
    return HttpResponse.json(mockTwin((await request.json()) as Scenario))
  }),
  http.get('*/api/twin/scenarios', () => HttpResponse.json([...saved].reverse())),
  http.post('*/api/twin/scenarios', async ({ request }) => {
    const { scenario } = (await request.json()) as { scenario: Scenario }
    const r = mockTwin(scenario)
    const item: SavedScenario = {
      id: nextId++, created_at: new Date().toISOString(), scenario, simulated: true,
      summary: { n_patients: r.result.n_patients, emergency_median: r.result.emergency_wait_median_min, emergency_p90: r.result.emergency_wait_p90_min, all_p90: r.result.all_wait_p90_min, level5_median: null, doctor_hours: r.doctor_hours, last_consult_end: r.last_consult_end, bottleneck: r.stages.bottleneck, synthetic_patients: r.synthetic_patients, surge_wait_median: r.surge_wait_median },
    }
    saved = [...saved, item]
    return HttpResponse.json(item)
  }),
  http.post('*/api/twin/scenarios/:id/delete', ({ params }) => {
    const item = saved.find((s) => s.id === Number(params.id))
    saved = saved.filter((s) => s.id !== Number(params.id))
    return item ? HttpResponse.json(item) : HttpResponse.json({ detail: 'no such scenario' }, { status: 404 })
  }),
  http.post('*/api/twin/optimise', async ({ request }) => {
    await delay(300)
    const { all_p90_max } = (await request.json()) as { all_p90_max: number }
    return HttpResponse.json(mockOptimise(all_p90_max))
  }),
]
