/** MSW handler for F9 (picked up by the scaffold's mocks glob). Made-up counts; capacities match config/features/overload.yaml. */
import { delay, http, HttpResponse } from 'msw'
import type { DepartmentLoad, LiveLoad, LoadStatus } from '@/api/features/l3-overload'

const CAPACITY: Record<string, number> = {
  'General Medicine': 85, 'General Surgery': 24, Paediatrics: 20, Orthopaedics: 18, 'Emergency/Casualty': 15,
  'Obstetrics & Gynaecology': 14, 'Pulmonology/Chest & TB': 10, Ophthalmology: 10, Dermatology: 9, Dental: 8, ENT: 8, Psychiatry: 5, Cardiology: 4,
}
const SEEN: Record<string, number> = { 'General Medicine': 91, Paediatrics: 17, 'General Surgery': 12, Orthopaedics: 9, 'Emergency/Casualty': 6, Dermatology: 5 }
const RANK: Record<LoadStatus, number> = { ok: 0, busy: 1, overloaded: 2 }

const status = (load: number): LoadStatus => (load >= 1 ? 'overloaded' : load >= 0.8 ? 'busy' : 'ok')

export function mockLive(seen: Record<string, number> = SEEN): LiveLoad {
  const departments: DepartmentLoad[] = Object.entries(CAPACITY).map(([department, capacity]) => {
    const n = seen[department] ?? 0
    const load = +(n / capacity).toFixed(3)
    const s = status(load)
    const key = s === 'ok' ? null : department === 'Emergency/Casualty' ? department : 'default'
    return {
      department, in_window: n, capacity, load, status: s, waiting: Math.round(n * 0.3), overdue: s === 'overloaded' ? 4 : 0,
      oldest_wait_min: n ? Math.round(10 + load * 40) : null,
      suggestion: key === 'default' ? `consider opening another ${department} desk or moving a doctor from a quieter department` : key ? 'consider calling the on-call doctor to casualty' : null,
      suggestion_key: key,
    }
  })
  departments.sort((a, b) => RANK[b.status] - RANK[a.status] || b.load - a.load || a.department.localeCompare(b.department))
  return { now: '2026-08-25T10:42:00', window_min: 60, capacity_simulated: true, departments }
}

export const handlers = [
  http.get('*/api/ops/live', async () => {
    await delay(150)
    return HttpResponse.json(mockLive())
  }),
]
