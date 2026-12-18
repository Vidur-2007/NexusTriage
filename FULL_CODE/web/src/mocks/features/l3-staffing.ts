/** MSW handlers for F7 (picked up by the scaffold's mocks glob). Rough, made-up shape of a busy day. */
import { delay, http, HttpResponse } from 'msw'
import type { StaffingResponse, StaffingRow } from '@/api/features/l3-staffing'

const api = (path: string) => `*/api${path}`

function row(doctors: number, policy: 'fcfs' | 'nexus'): StaffingRow {
  const load = 2 / doctors
  return {
    doctors,
    policy,
    emergency_median: policy === 'fcfs' ? 38 : +(0.25 * load).toFixed(2),
    emergency_p90: policy === 'fcfs' ? 63 : +(0.9 * load).toFixed(2),
    all_p90: policy === 'fcfs' ? 63 : +(doctors === 1 ? 410 : doctors === 2 ? 76 : 3 / (doctors - 1.5)).toFixed(2),
    level5_median: policy === 'fcfs' ? 30 : +(doctors === 1 ? 300 : 60 / doctors ** 2).toFixed(2),
    utilisation: +Math.min(0.999, 0.98 * load).toFixed(3),
    simulated: doctors !== 2,
  }
}

export const handlers = [
  http.get(api('/simulation/staffing'), async ({ request }) => {
    const date = new URL(request.url).searchParams.get('date') ?? '2026-08-25'
    await delay(150)
    const body: StaffingResponse = {
      date,
      brief_doctors: 2,
      rows: [1, 2, 3, 4, 5].map((d) => row(d, 'nexus')),
      reference: row(2, 'fcfs'),
      source: 'Mock data.',
    }
    return HttpResponse.json(body)
  }),
]
